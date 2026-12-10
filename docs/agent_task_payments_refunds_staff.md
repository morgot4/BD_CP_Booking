# Задание для агента: персонал, оплата, возвраты и доработка схемы

Ты дорабатываешь учебный проект «Бронирование гостиниц»: PostgreSQL 16, Python 3.12, FastAPI, asyncpg, PgQueuer. Нужно:

1. Добавить три таблицы: `staff_members`, `payments`, `refunds`.
2. Закрыть найденные недочёты существующих таблиц.
3. Довести всё до рабочего состояния: SQL, слои кода, ручки, демоданные, функциональные тесты, README и ERD.

Сначала прочитай `README.md`, `sql/schema.sql`, `sql/demo_data.sql`, `src/hotel_booking/` и `tests_functional/`. Задание опирается на текущий код. Если найдёшь противоречие с кодом, следуй духу задания и опиши решение в итоговом отчёте.

После доработки в схеме будет 13 предметных таблиц. PgQueuer создаёт служебные таблицы очереди при инициализации.

## 1. Правила работы

- Работай в отдельной ветке, например `feature/payments-staff`. Коммить по этапам из раздела 9. **Не пушь в `main`** без явной команды пользователя.
- Новых зависимостей не добавляй. PgQueuer и очередь бронирования не трогай.
- Миграций нет: проект создаёт пустую БД из `sql/schema.sql`. Правь `CREATE TABLE` прямо в этом файле.
- Существующие тесты не удаляй. Обновляй их только под новые обязательные поля, например `staff_id` в теле запроса.
- Перед каждым коммитом должны проходить:
  ```bash
  TEST_DATABASE_URL=... uv run --locked pytest
  uv run --locked ruff check .
  uv run --locked ruff format --check .
  uv run --locked mypy
  ```
  Тестовый PostgreSQL 16 поднимай через Docker, как описано в README.

## 2. Соглашения проекта (соблюдать)

- **Слои.**
  - `web/handlers` — ручки FastAPI.
  - `services` — транзакции и бизнес-правила.
  - `repositories` — SQL через asyncpg и преобразование строк в dataclass.
  - `domain.py` — модели и ошибки.
  - SQL отчётов лежит в `repositories/queries/*.sql` и читается через `importlib.resources`, как в `repositories/reports.py`.
- **Модели в `domain.py`.** `@dataclass(frozen=True, slots=True)` и docstring на английском у класса и у каждого поля. Перечисления — `StrEnum`.
- **Схемы API в `web/schemas.py`.** Наследники `ApiModel`, docstring на русском у каждого поля. Для сумм заведи тип по образцу `NightlyRate`: `Decimal`, `gt=0`, `max_digits=10`, `decimal_places=2`, `allow_inf_nan=False`.
- **Ошибки.** `NotFound` → 404, `Conflict` → 409, `InvalidRequest` → 422, тело `{"code", "detail"}`. Код ошибки — `snake_case`, сообщение — на русском. «Не найдено» — через `require_found`.
- **Стиль.** Функции принимают аргументы только по имени (`*`). Строки в одинарных кавычках, длина строки до 120 символов.
- **Блокировки.** Любая операция с существующей бронью сначала блокирует строку брони (`bookings.lock_booking_status`, `FOR UPDATE`), затем строки номеров по возрастанию `id` (`catalog_repo.lock_rooms`). Новые операции соблюдают тот же порядок: **бронь → номера → платежи/возвраты**.
- **Тесты.** Каждый тест получает свежую БД со схемой и демоданными (фикстуры `database`, `api`, `worker`). Проверяй HTTP-статус, `code` ошибки и итоговое состояние, при необходимости через `database.fetch(...)`. Используй `pytest.param(..., id=...)`.
- **Покрытие.** Правило README: на каждую прикладную ручку не меньше двух сценариев.

## 3. Итоговая схема: что меняется в `sql/schema.sql`

В начало файла, внутрь `BEGIN`:

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TYPE staff_role AS ENUM ('administrator', 'housekeeper', 'manager');
CREATE TYPE payment_method AS ENUM ('card', 'cash');
CREATE TYPE payment_status AS ENUM ('pending', 'succeeded', 'failed');
CREATE TYPE refund_status AS ENUM ('pending', 'completed');
CREATE TYPE refund_reason AS ENUM ('room_cancelled', 'booking_cancelled', 'overpayment');
```

`btree_gist` — доверенное (trusted) расширение. Владелец БД с правом `CREATEDB` создаёт его без суперпользователя. Упомяни это в README.

### 3.1. Новые таблицы

`staff_members` ставь сразу после `hotels`: на неё ссылаются таблицы ниже.

```sql
CREATE TABLE staff_members (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hotel_id BIGINT NOT NULL REFERENCES hotels (id),
    full_name TEXT NOT NULL,
    role staff_role NOT NULL,
    hired_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    dismissed_at TIMESTAMPTZ,
    CHECK (dismissed_at >= hired_at)
);
```

- Сотрудник работает в одной гостинице.
- Активный сотрудник — тот, у кого `dismissed_at IS NULL`. Уволенный не может выполнять действия.
- Строки не удаляются: на сотрудника ссылается история.

`payments` и `refunds` ставь после `booking_rooms`.

```sql
CREATE TABLE payments (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    booking_id BIGINT NOT NULL REFERENCES bookings (id),
    amount NUMERIC(10, 2) NOT NULL CHECK (amount > 0 AND amount <> 'NaN'::numeric),
    method payment_method NOT NULL,
    status payment_status NOT NULL DEFAULT 'pending',
    provider_ref TEXT UNIQUE,
    accepted_by BIGINT REFERENCES staff_members (id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    completed_at TIMESTAMPTZ,
    UNIQUE (booking_id, id),
    CHECK ((method = 'card') = (provider_ref IS NOT NULL)),
    CHECK ((method = 'cash') = (accepted_by IS NOT NULL)),
    CHECK (method = 'card' OR status = 'succeeded'),
    CHECK ((status = 'pending') = (completed_at IS NULL)),
    CHECK (completed_at >= created_at)
);
```

- **Карта.** Платёж приходит от платёжного провайдера (эмулируем ручкой результата). `provider_ref` — идентификатор у провайдера и одновременно ключ идемпотентности. Платёж создаётся в статусе `pending`, затем переходит в `succeeded` или `failed`.
- **Наличные.** Принимает сотрудник на стойке (`accepted_by`). Платёж сразу получает статус `succeeded`.
- **`UNIQUE (booking_id, id)`** нужен для составного внешнего ключа из `refunds`. Это тот же приём, что `bookings (hotel_id, id)` у `booking_rooms`.

```sql
CREATE TABLE refunds (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    booking_id BIGINT NOT NULL,
    payment_id BIGINT NOT NULL,
    room_id BIGINT,
    amount NUMERIC(10, 2) NOT NULL CHECK (amount > 0 AND amount <> 'NaN'::numeric),
    reason refund_reason NOT NULL,
    status refund_status NOT NULL DEFAULT 'pending',
    provider_ref TEXT UNIQUE,
    processed_by BIGINT REFERENCES staff_members (id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    completed_at TIMESTAMPTZ,
    FOREIGN KEY (booking_id, payment_id) REFERENCES payments (booking_id, id),
    FOREIGN KEY (booking_id, room_id) REFERENCES booking_rooms (booking_id, room_id),
    CHECK ((reason = 'room_cancelled') = (room_id IS NOT NULL)),
    CHECK ((status = 'completed') = (completed_at IS NOT NULL)),
    CHECK ((status = 'completed') = (processed_by IS NOT NULL)),
    CHECK (status = 'completed' OR provider_ref IS NULL),
    CHECK (completed_at >= created_at)
);
```

- Возврат всегда привязан к платежу: деньги возвращаются тем же способом.
- Составной ключ `(booking_id, payment_id)` гарантирует, что платёж из той же брони.
- `room_id` заполнен, только если возврат вызван отменой конкретного номера. Тогда ключ `(booking_id, room_id)` проверяет, что номер входит в эту бронь. При `room_id IS NULL` ключ не проверяется: это `MATCH SIMPLE`, так и задумано.

### 3.2. Изменения существующих таблиц

| Таблица | Изменение | Какой недочёт закрывает |
| --- | --- | --- |
| `rooms` | `decommissioned_on DATE` — первый день, с которого номер не продаётся. `NULL` — номер в фонде | Номер нельзя было вывести из фонда, не теряя историю |
| `guests` | `phone TEXT CHECK (phone ~ '^\+[1-9][0-9]{9,14}$')`, необязательное поле | У гостя не было контакта, кроме email |
| `bookings` | `guest_count INTEGER NOT NULL CHECK (guest_count > 0)` | Число гостей проверялось при оформлении, но не сохранялось |
| `booking_rooms` | `CONSTRAINT booking_rooms_no_overlap EXCLUDE USING gist (room_id WITH =, daterange(check_in, check_out) WITH &&) WHERE (cancelled_at IS NULL)` | Непересечение дат держало только приложение. Прямой `INSERT` мимо приложения создавал двойную бронь |
| `booking_status_history` | `changed_by BIGINT REFERENCES staff_members (id)`. `NULL` — действие гостя или системы (воркера) | В истории не было, кто сменил статус |
| `room_stays` | `checked_in_by BIGINT NOT NULL REFERENCES staff_members (id)`, `checked_out_by BIGINT REFERENCES staff_members (id)`, `CHECK ((checked_out_at IS NULL) = (checked_out_by IS NULL))` | Неизвестно, кто заселил и кто оформил выезд |
| `housekeeping_tasks` | `assigned_to BIGINT REFERENCES staff_members (id)` и три проверки, см. ниже | Нет исполнителя; на уровне БД статус мог расходиться со временем |

Проверки для `housekeeping_tasks` добавь к существующим:

```sql
CHECK ((status = 'pending') = (started_at IS NULL)),
CHECK ((status = 'done') = (completed_at IS NOT NULL)),
CHECK ((status = 'pending') = (assigned_to IS NULL))
```

`daterange(check_in, check_out)` по умолчанию полуоткрытый, `[)`. Заезд в день выезда по предыдущей брони остаётся разрешён, как и сейчас. Блокировку и повторную проверку в приложении **оставь**: ограничение — второй рубеж, а понятный код ошибки даёт приложение.

### 3.3. Индексы (добавить)

```sql
CREATE INDEX staff_members_hotel_idx ON staff_members (hotel_id, role, id);
CREATE INDEX payments_booking_idx ON payments (booking_id, id);
CREATE INDEX payments_succeeded_idx ON payments (completed_at) WHERE status = 'succeeded';
CREATE INDEX refunds_booking_idx ON refunds (booking_id, id);
CREATE INDEX refunds_payment_idx ON refunds (payment_id);
CREATE INDEX refunds_pending_idx ON refunds (created_at, id) WHERE status = 'pending';
```

### 3.4. Инварианты, которые держит приложение

Эти правила охватывают несколько строк, поэтому через `CHECK` их не выразить. Проверка идёт под блокировкой строки брони. В README так и напиши.

- `оплачено − возвращено ≤ стоимость брони` после каждой операции. Излишек сразу превращается в возврат, см. 5.3.
- Сумма возвратов по платежу не больше суммы платежа.
- Сотрудник работает в гостинице брони, активен и имеет нужную роль, см. 4.

## 4. Персонал и права

Аутентификации в проекте нет и не добавляем. Кто выполняет действие, клиент передаёт полем `staff_id` в теле запроса. Это учебное допущение — укажи его в README.

| Действие | Ручка | Роли |
| --- | --- | --- |
| Подтвердить или отклонить заявку | `PATCH /bookings/{id}/decision` | `administrator`, `manager` |
| Отменить бронь или номер от имени гостя | `POST /bookings/{id}/cancel`, `POST /bookings/{id}/rooms/{room_id}/cancel` | `staff_id` необязателен. Без него действует сам гость (`changed_by = NULL`); с ним — `administrator`, `manager` |
| Заселить, оформить выезд | `POST .../check-in`, `POST .../check-out` | `administrator`, `manager` |
| Начать или завершить уборку | `PATCH /housekeeping-tasks/{id}` | `housekeeper`, `manager` |
| Принять наличные | `POST /bookings/{id}/payments` с `method = cash` | `administrator`, `manager` |
| Провести возврат | `POST /refunds/{id}/complete` | `administrator`, `manager` |

Общая функция в сервисе, например `services/staff.py::require_staff(connection, staff_id, hotel_id, roles)`:

- читает сотрудника с `FOR SHARE`, чтобы параллельное увольнение дождалось конца операции;
- нет сотрудника — 404 `not_found`, сообщение «Сотрудник не найден»;
- `dismissed_at IS NOT NULL` — 409 `staff_inactive`;
- другая гостиница — 409 `staff_wrong_hotel`;
- роль не из списка — 409 `staff_role_forbidden`.

Новые ручки персонала, тег `staff`:

| Ручка | Поведение |
| --- | --- |
| `GET /hotels/{hotel_id}/staff?active=true` | Сотрудники гостиницы по `id`. Параметр `active` необязателен; `true` — только неуволенные. Неизвестная гостиница — 404 |
| `POST /hotels/{hotel_id}/staff` | Тело `{full_name, role}`, ответ 201 с карточкой |
| `POST /staff/{staff_id}/dismiss` | Ставит `dismissed_at = statement_timestamp()`. Повтор возвращает ту же карточку без изменений |

Изменения существующих ручек:

- `BookingDecisionRequest`: добавить обязательный `staff_id`.
- `check-in` и `check-out`: тело `{staff_id}`. Сейчас тела нет.
- `HousekeepingRequest`: добавить обязательный `staff_id`.
  - Переход в `in_progress` записывает `assigned_to = staff_id`.
  - Переход в `done` разрешён только тому, кто начал уборку, иначе 409 `cleaning_assigned_to_other`.
- Отмена брони и отмена номера: необязательное тело `{staff_id}`.
- `services.bookings.change_status` и `repositories.bookings.append_history` получают параметр `changed_by: int | None` и передают его во все переходы, включая `reconcile_status`. Создание брони воркером пишет `changed_by = NULL`.
- Ответы:
  - история — поле `changed_by`;
  - проживание — `checked_in_by`, `checked_out_by`;
  - уборка — `assigned_to`;
  - сводка брони — `guest_count`;
  - гость — `phone`.

## 5. Оплата и возвраты

### 5.1. Баланс брони

Новый запрос `repositories/queries/booking_balance.sql`:

- `total_amount` — стоимость неотменённых позиций. Та же формула, что в `BOOKING_SUMMARY_SQL`: `sum(agreed_nightly_rate * (check_out - check_in))`.
- `paid_amount` — сумма платежей `succeeded`.
- `pending_amount` — сумма платежей `pending`.
- `refunded_amount` — сумма всех возвратов, `pending` и `completed`. Обещанный возврат уже не принадлежит гостинице.
- `balance_due = total_amount − paid_amount + refunded_amount`.

Ручка `GET /bookings/{booking_id}/balance` возвращает эти поля. Неизвестная бронь — 404.

### 5.2. Платёж

`POST /bookings/{booking_id}/payments`. Тело: `{amount, method, provider_ref?, staff_id?}`. Ответ — 201.

Порядок в одной транзакции:

1. Заблокировать бронь. Бронь `cancelled` — 409 `payment_not_allowed`. Статусы `pending`, `confirmed`, `checked_in`, `checked_out` разрешены: предоплата возможна до решения администратора.
2. Проверить поля по способу оплаты, ошибка — 422 через `InvalidRequest`:
   - карта без `provider_ref` — `provider_ref_required`;
   - наличные без `staff_id` — `staff_required`;
   - наличные с `provider_ref` — `invalid_payment`.
3. Наличные: `require_staff(..., roles={administrator, manager})`.
4. Идемпотентность карты: если платёж с таким `provider_ref` уже есть, вернуть его, если совпадают бронь, сумма и способ. Иначе — 409 `provider_ref_conflict`. Если параллельная вставка поймала `UniqueViolationError` по `provider_ref`, это тоже 409 `provider_ref_conflict`.
5. Защита от переплаты: `amount ≤ balance_due − pending_amount`, иначе 409 `overpayment` с сообщением «Сумма превышает остаток к оплате». Ожидающие карточные платежи резервируют сумму: два одновременных карточных платежа не дадут переплаты.
6. Вставить платёж.
   - Карта: `status = pending`.
   - Наличные: `status = succeeded`, `accepted_by = staff_id`, `completed_at = statement_timestamp()`.

`POST /payments/{payment_id}/result` с телом `{status: succeeded | failed}` эмулирует ответ провайдера:

- блокирует бронь платежа, затем перечитывает платёж с `FOR UPDATE`;
- `pending` → новый статус, `completed_at = statement_timestamp()`;
- тот же конечный статус повторно — 200 с текущей записью;
- другой конечный статус — 409 `payment_already_processed`;
- после `succeeded` вызывает `settle_overpayment(reason = 'overpayment')`. Деньги могли прийти уже после отмены брони — тогда сразу создаётся возврат.

`GET /bookings/{booking_id}/payments` — платежи брони по `id`. У каждого платежа вложенный список `refunds`.

### 5.3. Возвраты: `settle_overpayment`

Сервисная функция вызывается в той же транзакции, под уже взятой блокировкой брони:

- `decide_booking` с решением `cancelled` — `reason = booking_cancelled`;
- `cancel_booking` — `booking_cancelled`;
- `cancel_room` — `room_cancelled` и `room_id`, даже если это был последний номер и бронь стала `cancelled`;
- результат платежа `succeeded` — `overpayment`.

Алгоритм:

1. `excess = paid_amount − refunded_amount − total_amount` по балансу из 5.1. Если `excess ≤ 0`, ничего не делать.
2. Перебирать платежи `succeeded` от последнего к первому (`id DESC`). У каждого остаток к возврату = `amount − сумма его возвратов`. Создавать возврат `pending` на `min(остаток, excess)` и уменьшать `excess`, пока он не станет 0.

   Сортировать по `completed_at` нельзя: демоданные датированы 2030 годом, а новые платежи в тестах получают текущее время.

Ручки:

- `GET /hotels/{hotel_id}/refunds?status=pending` — очередь возвратов для администратора, по `created_at, id`. Параметр `status` необязателен.
- `POST /refunds/{refund_id}/complete` с телом `{staff_id, provider_ref?}`:
  - блокирует бронь, затем возврат;
  - проверяет сотрудника: `administrator` или `manager` гостиницы брони;
  - для карточного платежа `provider_ref` обязателен, иначе 422 `provider_ref_required`; для наличного — запрещён, иначе 422 `invalid_refund`;
  - `pending` → `completed`, заполняет `processed_by`, `completed_at`, `provider_ref`;
  - повтор по уже проведённому возврату — 200 с текущей записью.

Вне рамок: штрафы за позднюю отмену и правило «выезд только без долга». Баланс виден, политику решает гостиница. Одна строка об этом в README.

## 6. Вывод номера из фонда

`POST /hotels/{hotel_id}/rooms/{room_id}/decommission`, тело `{decommissioned_on: date | null}`. `null` возвращает номер в продажу.

- Блокирует номер через `lock_rooms`.
- Номер чужой гостиницы — 404, как в существующих ручках каталога.
- Если есть неотменённая позиция с `check_out > decommissioned_on` — 409 `room_has_bookings`.

**Правило продажи:** номер доступен на период `[check_in, check_out)`, если `decommissioned_on IS NULL OR check_out <= decommissioned_on`. Правило применяется:

- в поиске `list_available_rooms`;
- при оформлении в `quote_available_rooms` — 409 `room_decommissioned`. Передай `decommissioned_on` через `RoomQuote`.

Отчёт загрузки `occupancy_by_day.sql` считает номерной фонд **по каждому дню**, а не одним числом: `count(*) FILTER (WHERE decommissioned_on IS NULL OR decommissioned_on > stay_date)`. На демоданных результат не меняется, существующие тесты должны пройти.

## 7. Отчёты

Новые ручки в роутере отчётов, префикс `/hotels/{hotel_id}/reports`. Период — `date_from` включительно, `date_to` — первый день после периода. Даты — по UTC, как в `booking_status_changes_by_day.sql`. SQL держи в `repositories/queries/`.

| Ручка | Что возвращает |
| --- | --- |
| `GET .../reports/payments` (`payments_by_day.sql`) | Календарь через `generate_series`, включая дни с нулями. Для каждого дня: `paid_amount` (платежи `succeeded` по дате `completed_at`), `refunded_amount` (возвраты `completed` по дате `completed_at`), `net_amount = paid − refunded` |
| `GET .../reports/staff-activity` (`staff_activity.sql`) | Все сотрудники гостиницы по `id`, включая уволенных и тех, у кого действий нет. Для каждого: `status_changes` (записи истории с `changed_by`), `check_ins`, `check_outs` (по `room_stays`), `cleanings_completed` (по `completed_at` с `assigned_to`), `cash_payments`, `refunds_completed` |

## 8. Демоданные (`sql/demo_data.sql`)

- Добавь `staff_members` в `LOCK TABLE` и в проверку пустой БД.
- Значения ниже подобраны так, чтобы README и существующие отчёты загрузки и стоимости не изменились.

**`guests.phone`:** Анна `+79001234501`, Иван `+79001234502`, у Марии телефона нет.

**`bookings.guest_count`:** 1 → 2, 2 → 3, 3 → 1, 4 → 2.

**`staff_members`:** `hired_at` не задавай, пусть берётся по умолчанию.
- 1 — гостиница 1, «Ольга Смирнова», `administrator`.
- 2 — гостиница 1, «Пётр Котов», `housekeeper`.
- 3 — гостиница 1, «Елена Жукова», `manager`.
- 4 — гостиница 1, «Нина Морозова», `housekeeper`, `dismissed_at = statement_timestamp()`. Так `CHECK (dismissed_at >= hired_at)` выполняется при любой дате запуска.
- 5 — гостиница 2, «Сергей Лебедев», `administrator`.

**`booking_status_history.changed_by`:**
- `1` у переходов брони 1: `pending → confirmed`, `confirmed → checked_in`, `checked_in → checked_out`;
- `1` у перехода брони 2 `pending → confirmed`;
- остальные — `NULL`: создание броней и отмена брони 3 самим гостем.

**`room_stays` 1:** `checked_in_by = 1`, `checked_out_by = 1`.

**`housekeeping_tasks` 1:** `assigned_to = 2`.

**`payments`:**

| id | бронь | сумма | способ | статус | provider_ref | accepted_by | created_at | completed_at |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 10500.00 | card | succeeded | `demo-pay-0001` | — | 2030-07-12 09:05+00 | 2030-07-12 09:06+00 |
| 2 | 2 | 5000.00 | cash | succeeded | — | 1 | 2030-07-14 11:30+00 | 2030-07-14 11:30+00 |
| 3 | 3 | 3500.00 | card | succeeded | `demo-pay-0003` | — | 2030-07-14 09:05+00 | 2030-07-14 09:06+00 |
| 4 | 4 | 7600.00 | card | pending | `demo-pay-0004` | — | 2030-07-14 10:05+00 | — |

**`refunds`:**

| id | бронь | платёж | room_id | сумма | причина | статус | provider_ref | processed_by | created_at | completed_at |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 3 | 3 | — | 3500.00 | booking_cancelled | completed | `demo-refund-0001` | 1 | 2030-07-15 07:00+00 | 2030-07-15 10:00+00 |

В конец добавь `RESTART` счётчиков: `staff_members` — с 6, `payments` — с 5, `refunds` — с 2.

**Контрольные значения** — используй их в тестах:

- **Баланс** (`total / paid / pending / refunded → balance_due`):
  - бронь 1: 10500.00 / 10500.00 / 0.00 / 0.00 → 0.00;
  - бронь 2: 12200.00 / 5000.00 / 0.00 / 0.00 → 7200.00;
  - бронь 3: 0.00 / 3500.00 / 0.00 / 3500.00 → 0.00;
  - бронь 4: 7600.00 / 0.00 / 7600.00 / 0.00 → 7600.00.
- **Отчёт платежей** гостиницы 1 за `2030-07-12` — `2030-07-16`:
  - 07-12: 10500.00 / 0.00 / 10500.00;
  - 07-13: нули;
  - 07-14: 8500.00 / 0.00 / 8500.00;
  - 07-15: 0.00 / 3500.00 / −3500.00.
- **Активность персонала** гостиницы 1 за `2030-07-12` — `2030-07-17`:
  - сотрудник 1: `status_changes` 4, `check_ins` 1, `check_outs` 1, `cash_payments` 1, `refunds_completed` 1;
  - сотрудник 2: `cleanings_completed` 1;
  - сотрудники 3 и 4: нули.

Числа проверены: DDL из раздела 3 и эти демоданные применены к PostgreSQL 16, запросы дают ровно эти значения. Если твой SQL даёт другие, ищи ошибку в SQL.

## 9. Этапы и коммиты

1. **Схема и демоданные.**
   - Всё из разделов 3 и 8.
   - Новый файл `tests_functional/test_schema_constraints.py` — прямой SQL через `database.execute`, ожидаемые исключения asyncpg:
     - пересекающаяся позиция по номеру 1 на `2030-07-14 — 2030-07-15` → `ExclusionViolationError`;
     - такая же позиция по номеру 2 (у него только отменённая бронь) вставляется;
     - карточный платёж без `provider_ref` → `CheckViolationError`;
     - наличный платёж в статусе `pending` → `CheckViolationError`;
     - возврат с платежом другой брони → `ForeignKeyViolationError`;
     - уборка `done` без `completed_at` → `CheckViolationError`.
   - В `repositories/bookings.create_positions` перехватывай `asyncpg.ExclusionViolationError` и поднимай `Conflict(code='rooms_unavailable', ...)`. Иначе воркер посчитает это временной ошибкой и уйдёт в повторы.
2. **Персонал.**
   - Domain, repository, service, ручки из раздела 4.
   - `staff_id` в существующих операциях; обновлённые тесты.
   - Новые тесты:
     - уволенный сотрудник получает 409 `staff_inactive`;
     - сотрудник гостиницы 2 по брони гостиницы 1 — 409 `staff_wrong_hotel`;
     - горничная не может подтвердить заявку — 409 `staff_role_forbidden`;
     - история содержит `changed_by`;
     - уборку завершает не тот, кто начал, — 409 `cleaning_assigned_to_other`.
3. **Оплата и возвраты.** Раздел 5. Обязательные тесты:
   - наличные 5000.00 по брони 2 → 201, баланс 2200.00;
   - вторая оплата сверх остатка → 409 `overpayment`;
   - повтор карточного платежа с тем же `provider_ref` → тот же `id`, в таблице одна строка; тот же `provider_ref` с другой суммой → 409 `provider_ref_conflict`;
   - карта без `provider_ref` → 422 `provider_ref_required`; оплата отменённой брони 3 → 409 `payment_not_allowed`;
   - `result` для платежа 4: `succeeded` → повтор `succeeded` даёт 200 → `failed` даёт 409 `payment_already_processed`;
   - отмена брони 2 после наличной оплаты → возврат 5000.00 `booking_cancelled` от платежа 2;
   - отмена номера 3 в брони 2 → возврат `room_cancelled` с `room_id = 3`;
   - распределение: по брони 2 добавить карточный платёж 2000.00 и провести его, затем отменить бронь → два возврата: 2000.00 от нового карточного платежа и 5000.00 от наличного платежа 2. Сравнивай набор пар `(payment_id, amount)`;
   - отклонение брони 4 (платёж 4 в `pending`) → возвратов нет; затем `result succeeded` → возврат 7600.00 `overpayment`;
   - проведение возврата: администратор → `completed`; горничная → 409 `staff_role_forbidden`; карточный без `provider_ref` → 422;
   - очередь `GET /hotels/1/refunds?status=pending` и фильтр по статусу;
   - **параллельность, детерминированно.**
     1. Отдельное соединение asyncpg открывает транзакцию и делает `SELECT ... FROM bookings WHERE id = 2 FOR UPDATE`.
     2. В фоновом потоке уходит `POST` оплаты 7200.00.
     3. Убедиться, что запрос ждёт (не завершился за ~0,5 с).
     4. В той же транзакции вставить наличный платёж 7200.00 и сделать `COMMIT`.
     5. Фоновый запрос получает 409 `overpayment`.

     Тест доказывает, что сервис перечитывает баланс после блокировки.
4. **Вывод номера из фонда, телефон, число гостей.** Раздел 6 и поля из 3.2. Тесты:
   - выведенный номер пропадает из поиска;
   - оформление выведенного номера → 409 `room_decommissioned`;
   - вывод номера 3 с датой `2030-07-16` при брони 2 до 07-17 → 409 `room_has_bookings`;
   - `null` возвращает номер в продажу;
   - загрузка по дням уменьшает `total_rooms` с даты вывода;
   - телефон в неверном формате → 422.
5. **Отчёты.** Раздел 7. На каждую ручку — контрольные значения из раздела 8 и проверка периода и гостиницы, как в существующем `test_report_rejects_invalid_period_or_missing_hotel`.
6. **Документация.**
   - `README.md`:
     - таблица требований: число таблиц и новая строка «Деньги: оплата и возвраты»;
     - mermaid ERD;
     - таблица «Таблица → данные»;
     - «Целостность данных»: EXCLUDE, составные ключи, инварианты из 3.4;
     - «Операции записи»: новые операции и `changed_by`;
     - новый раздел «Итерация 4. Персонал, оплата и возвраты» с формулами баланса и возврата;
     - шаги демонстрации в Swagger: оплата, отмена с возвратом, проведение возврата, отчёты.
   - Добавь абзац с обоснованием: почему тариф хранится на номер, а не на категорию (номера одной категории могут стоить по-разному, например вид из окна). И правило: первичный ключ `booking_rooms (booking_id, room_id)` не даёт взять один номер в одну бронь дважды на разные даты — для этого нужна вторая бронь.
   - `sql/schema.erd.json` (ERD Editor, формат `3.0.0`): добавь три таблицы, новые столбцы, связи и индексы.
     - Сохрани формат и стиль идентификаторов файла.
     - Проверь скриптом: JSON валиден, все `id` уникальны, каждая ссылка в `relationshipEntities` и `indexColumnEntities` указывает на существующие таблицу и столбец, у всех столбцов из `schema.sql` есть пара в ERD.

## 10. Критерии приёмки

- `sql/schema.sql` и `sql/demo_data.sql` применяются к пустой БД PostgreSQL 16 без ошибок.
- Полный `pytest` зелёный; `ruff check`, `ruff format --check`, `mypy` — без замечаний.
- На каждую новую ручку не меньше двух функциональных тестов.
- Новые и изменённые ручки видны в Swagger с русскими описаниями полей. Тело `POST /bookings` содержит рабочий пример, как сейчас.
- README и ERD соответствуют схеме.
- В конце дай отчёт: что сделано по этапам, какие решения принял сам и почему, что осталось и какие тесты добавлены.
