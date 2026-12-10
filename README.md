# Бронирование гостиниц

Курсовой проект по базам данных. Приложение позволяет искать и бронировать номера, оформлять заезд и выезд, вести уборку, платежи и возвраты. PostgreSQL хранит 13 связанных предметных таблиц и рассчитывает отчёты по загрузке, бронированиям и оплате.

Стек проекта — Python, FastAPI, asyncpg, PostgreSQL 16 и PgQueuer. Интерфейс для проверки API — Swagger UI.

## Запуск

Понадобится Docker с Compose. Команды для Bash или Zsh выполняются из корня проекта.

```bash
if [ ! -e .env ]; then
    (umask 077; printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
fi
docker compose up -d --build --wait
```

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
psql -X -v ON_ERROR_STOP=1 -d hotel_booking_demo -f sql/schema.sql -f sql/demo_data.sql
export DATABASE_URL='postgresql:///hotel_booking_demo'
uv run --locked hotel-booking-init-queue
uv run --locked uvicorn hotel_booking.web.app:app --host 127.0.0.1
```

В другом терминале запустите воркер командой `DATABASE_URL=postgresql:///hotel_booking_demo uv run --locked hotel-booking-worker`.

[Схема связей](sql/schema.erd.json) · [SQL-схема](sql/schema.sql) · [Функциональные тесты](tests_functional)
