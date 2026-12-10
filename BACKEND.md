# Бэкенд бронирования гостиниц

## Слои приложения

```mermaid
flowchart LR
    Client[Гость, администратор, менеджер] --> Web["web<br/>FastAPI, handlers, schemas, mappers"]
    Web --> Services["services<br/>правила, переходы статусов, транзакции"]
    Worker["worker<br/>PgQueuer, отдельный процесс"] --> Services
    Services --> Repos["repositories<br/>SQL через asyncpg и мапперы строк"]
    Repos --> DB[(PostgreSQL 16)]
```

`web/handlers/` принимает HTTP-запросы и передаёт данные в `services/`. Репозитории выполняют параметризованный SQL и преобразуют полученные строки через `repositories/mappers.py` в dataclass-модели из `domain.py`. Веб-мапперы собирают из этих моделей ответы по HTTP-контрактам из `web/schemas.py`. `worker.py` использует тот же сервисный слой.

Сервисы передают одно соединение всем запросам внутри транзакции. При создании номера `TaskGroup` выполняет две независимые проверки наличия гостиницы и типа номера. Пул предоставляет отдельное соединение каждому запросу. Сервис вставляет номер после обеих проверок.

## Маршруты

Прикладные маршруты имеют префикс `/api/v1`. FastAPI публикует OpenAPI и Swagger UI в `/docs`. На локальном учебном стенде действия ролей выбираются через интерфейс и идентификаторы гостиницы, гостя и брони.

| Метод и путь                                                                                                | Назначение                                                                                      |
| --------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `GET /health`                                                                                                       | Проверить подключение к БД.                                                        |
| `GET`, `POST /hotels` · `PUT /hotels/{hotel_id}`                                                               | Читать и вести каталог гостиниц.                                               |
| `GET`, `POST /room-types` · `PUT /room-types/{type_id}`                                                        | Читать и вести типы номеров.                                                       |
| `GET`, `POST /hotels/{hotel_id}/rooms` · `PUT /hotels/{hotel_id}/rooms/{room_id}`                              | Читать и вести номера гостиницы.                                               |
| `GET`, `POST /rooms/{room_id}/rates`                                                                              | Посмотреть историю тарифа или добавить версию цены.           |
| `GET /rooms/{room_id}/rate`                                                                                      | Получить тариф номера на указанную дату.                      |
| `GET /rooms/available`                                                                                              | Подобрать номера по городу, датам и числу гостей.                 |
| `POST /guests`                                                                                                      | Зарегистрировать гостя.                                                              |
| `POST /bookings`                                                                                                    | Проверить заявку, поставить её в очередь и вернуть `200 OK`. |
| `GET /guests/{guest_id}/bookings` · `GET /hotels/{hotel_id}/bookings`                                            | Список броней гостя или гостиницы.                                           |
| `GET /bookings/{booking_id}` · `GET /bookings/{booking_id}/history`                                              | Прочитать бронь, её номера, сумму и историю статусов.          |
| `PATCH /bookings/{booking_id}/decision`                                                                             | Подтвердить или отклонить заявку.                                            |
| `POST /bookings/{booking_id}/cancel` · `POST /bookings/{booking_id}/rooms/{room_id}/cancel`                      | Отменить бронь или незаселённый номер.                                   |
| `POST /bookings/{booking_id}/rooms/{room_id}/check-in` · `POST /bookings/{booking_id}/rooms/{room_id}/check-out` | Зафиксировать заселение или выезд.                                          |
| `GET /hotels/{hotel_id}/housekeeping-tasks` · `PATCH /housekeeping-tasks/{task_id}`                              | Получить список уборок или начать и завершить уборку.        |

## Очередь оформления брони

В PostgreSQL есть две записи с разным назначением. Например, для заявки №42 библиотека может создать задачу №891.

| Таблица | Что хранит в этом примере |
| --- | --- |
| `local_queue_booking_request` | `id=42`, число попыток, итоговый статус, `booking_id` или причина ошибки. |
| `pgqueuer` | `id=891`, `entrypoint=create_booking`, JSON с `request_id=42` и параметрами бронирования, время следующего запуска. |

`payload.request_id` связывает записи. Воркер по нему находит строку результата, а `entrypoint` выбирает обработчик. Первая вставка нужна, чтобы получить `request_id`. Вторая вставка внутри `enqueue` выполняется через тот же `asyncpg.Connection`, поэтому обе строки фиксируются одним `COMMIT`. [Постановка задач в PgQueuer](https://github.com/janbjorge/pgqueuer/blob/main/docs/getting-started/core-concepts.md)

### Приём заявки

```mermaid
sequenceDiagram
    participant G as Гость
    participant A as FastAPI / submit_booking
    participant R as PostgreSQL / local_queue_booking_request
    participant Q as PostgreSQL / pgqueuer
    G->>A: POST /api/v1/bookings
    Note over A,Q: Одна транзакция на одном соединении PostgreSQL
    A->>R: После проверки гостя, тарифа и доступности INSERT DEFAULT VALUES RETURNING id
    R-->>A: request_id = 42
    A->>Q: enqueue → INSERT задачи create_booking с request_id = 42 и параметрами
    alt Транзакция завершилась успешно
        A->>Q: COMMIT обеих записей
        A-->>G: 200 OK, {"status":"ok"}
    else Ошибка до фиксации
        A->>Q: ROLLBACK всей транзакции
        A-->>G: Ответ с ошибкой
    end
```

### Обработка воркером

`queue.run()` получает задачи через выделенное соединение, открытое в `_run_queue`. Декоратор `@queue.entrypoint('create_booking')` регистрирует функцию для этого типа задач. Для выполнения транзакции бронирования обработчик берёт другое соединение из пула.

```mermaid
sequenceDiagram
    participant Q as PgQueuer / pgqueuer
    participant W as worker.py / create_booking
    participant R as PostgreSQL / local_queue_booking_request
    participant B as PostgreSQL / номера и брони
    Q->>W: Передать задачу с entrypoint=create_booking
    W->>R: BEGIN и SELECT по request_id FOR UPDATE
    alt Заявка уже обработана или отсутствует
        W-->>Q: Завершить обработчик
    else Заявка pending
        W->>B: SAVEPOINT, блокировка номеров и повторная проверка
        alt Номера доступны
            W->>B: INSERT брони pending, позиций и истории
            W->>R: UPDATE status=done и booking_id
            W-->>Q: COMMIT и завершение обработчика
        else Номер занят или другое правило брони нарушено
            W->>B: ROLLBACK TO SAVEPOINT
            W->>R: UPDATE status=rejected и причина, COMMIT
            W-->>Q: Завершить обработчик
        else Временная ошибка при создании брони
            W->>B: ROLLBACK TO SAVEPOINT
            alt Остались попытки
                W->>R: Увеличить attempts, сохранить ошибку, COMMIT
                W-->>Q: RetryRequested
                Q->>Q: Отложить повторную обработку задачи
            else Достигнут лимит попыток
                W->>R: Увеличить attempts, UPDATE status=failed, COMMIT
                W-->>Q: Завершить обработчик
            end
        end
    end
```

Ответ `200 OK` подтверждает постановку заявки в очередь. Номер удерживается после коммита брони. Две заявки на одни даты могут пройти предварительную проверку, поэтому воркер повторно проверяет доступность после блокировки номеров. Если задача придёт ещё раз после сохранения брони, воркер увидит `done` и завершит обработку без второй брони.

При ошибках создания брони с сохранённым счётчиком первая повторная попытка откладывается на 5 секунд, вторая на 10. После третьей ошибки сервис сохраняет результат `failed` и завершает обработчик. Если даже запись результата сорвётся из-за ошибки соединения или PostgreSQL, воркер просит повтор через 2 секунды. [Повторные попытки PgQueuer](https://github.com/janbjorge/pgqueuer/blob/main/docs/guides/retry.md)

Подтверждение, отмена, заселение, выезд и изменение уборки выполняются в HTTP-транзакциях. Там, где операция меняет доступность, сервис блокирует строки номеров. Первая запись заселения и последний выезд согласованно меняют статус брони и её историю. Выезд создаёт запись об уборке в той же транзакции.
