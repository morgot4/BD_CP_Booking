# Бронирование гостиниц

Курсовой проект по базам данных. Приложение позволяет искать и бронировать номера, оформлять заезд и выезд, вести уборку, платежи и возвраты. PostgreSQL хранит 13 связанных предметных таблиц и рассчитывает отчёты по загрузке, бронированиям и оплате.

Стек проекта — Python, FastAPI, asyncpg, PostgreSQL 16 и PgQueuer. Интерфейс для проверки API — Swagger UI.

## Запуск

Понадобится Docker с Compose. Команды для Bash или Zsh выполняются из корня проекта.

```bash
if [ ! -e .env ]; then
    (umask 077; printf 'POSTGRES_PASSWORD=%s\nAPP_DB_PASSWORD=%s\n' "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" > .env)
fi
docker compose up -d --build --wait
```

Сервис `migrate` применяет миграции от имени владельца БД и задаёт пароль роли `hotel_app`. API и воркер подключаются как `hotel_app`: у этой роли нет прав на DDL, журнал аудита и удаление финансовых записей. Если раньше вы запускали проект со старой схемой, удалите том командой `docker compose down -v`.

Для первого запуска загрузите примеры в пустую БД.

```bash
docker compose exec -T db psql -U hotel_booking -d hotel_booking -v ON_ERROR_STOP=1 < sql/demo_data.sql
```

Откройте [Swagger UI](http://127.0.0.1:8000/docs). Для быстрого знакомства выполните `GET /api/v1/hotels`, затем отправьте пример из `POST /api/v1/bookings` и откройте `GET /api/v1/guests/1/bookings`. У гостя появится бронь в статусе `pending`, номера будут удержаны на выбранные даты.

`docker compose down` остановит сервисы и сохранит данные.

### Локальный запуск

С установленными PostgreSQL 16 и `uv` можно запустить API локально. Создайте пустую БД от роли с правом `CREATEDB`.

```bash
uv sync --locked
createdb hotel_booking_demo
DATABASE_URL='postgresql:///hotel_booking_demo' APP_DB_PASSWORD=app-password uv run --locked hotel-booking-migrate
psql -X -v ON_ERROR_STOP=1 -d hotel_booking_demo -f sql/demo_data.sql
DATABASE_URL='postgresql:///hotel_booking_demo' uv run --locked hotel-booking-init-queue
export DATABASE_URL='postgresql://hotel_app:app-password@localhost/hotel_booking_demo'
uv run --locked uvicorn hotel_booking.web.app:app --host 127.0.0.1
```

Миграции создают роль `hotel_app`, поэтому владельцу БД нужно право `CREATEROLE`. В другом терминале запустите воркер командой `DATABASE_URL='postgresql://hotel_app:app-password@localhost/hotel_booking_demo' uv run --locked hotel-booking-worker`.

[Схема связей](sql/schema.erd.json) · [Миграции](src/hotel_booking/migrations) · [Функциональные тесты](tests_functional)
