from decimal import Decimal
from importlib.resources import files

import asyncpg

from hotel_booking.finance import BookingBalance, Payment, PaymentMethod, PaymentStatus
from hotel_booking.repositories.mappers import booking_balance_mapper, payment_mapper

BALANCE_SQL: str = files('hotel_booking.repositories').joinpath('queries/booking_balance.sql').read_text('utf-8')


async def get_balance(*, connection: asyncpg.Connection, booking_id: int) -> BookingBalance | None:
    row = await connection.fetchrow(BALANCE_SQL, booking_id)
    return booking_balance_mapper(row) if row is not None else None


async def list_payments(*, connection: asyncpg.Connection, booking_id: int) -> list[Payment] | None:
    rows = await connection.fetch(
        """
        SELECT payment.*
        FROM bookings AS booking
        LEFT JOIN payments AS payment ON payment.booking_id = booking.id
        WHERE booking.id = $1
        ORDER BY payment.id
        """,
        booking_id,
    )
    return [payment_mapper(row) for row in rows if row['id'] is not None] if rows else None


async def get_payment(*, connection: asyncpg.Connection, payment_id: int, for_update: bool = False) -> Payment | None:
    query = 'SELECT * FROM payments WHERE id = $1'
    if for_update:
        query += ' FOR UPDATE'
    row = await connection.fetchrow(query, payment_id)
    return payment_mapper(row) if row is not None else None


async def get_by_provider_ref(*, connection: asyncpg.Connection, provider_ref: str) -> Payment | None:
    row = await connection.fetchrow('SELECT * FROM payments WHERE provider_ref = $1', provider_ref)
    return payment_mapper(row) if row is not None else None


async def create_payment(
    *,
    connection: asyncpg.Connection,
    booking_id: int,
    amount: Decimal,
    method: PaymentMethod,
    provider_ref: str | None,
    accepted_by: int | None,
) -> Payment | None:
    row = await connection.fetchrow(
        """
        INSERT INTO payments (booking_id, amount, method, status, provider_ref, accepted_by, completed_at)
        VALUES ($1, $2, $3::payment_method,
                CASE WHEN $3::payment_method = 'cash' THEN 'succeeded'::payment_status
                     ELSE 'pending'::payment_status END,
                $4, $5, CASE WHEN $3::payment_method = 'cash' THEN statement_timestamp() END)
        ON CONFLICT (provider_ref) DO NOTHING
        RETURNING *
        """,
        booking_id,
        amount,
        method,
        provider_ref,
        accepted_by,
    )
    return payment_mapper(row) if row is not None else None


async def finish_payment(*, connection: asyncpg.Connection, payment_id: int, status: PaymentStatus) -> Payment:
    row = await connection.fetchrow(
        """
        UPDATE payments SET status = $2, completed_at = GREATEST(created_at, statement_timestamp())
        WHERE id = $1
        RETURNING *
        """,
        payment_id,
        status,
    )
    return payment_mapper(row)
