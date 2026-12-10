from collections import defaultdict
from decimal import Decimal

import asyncpg

from hotel_booking.domain import BookingStatus, Conflict, InvalidRequest
from hotel_booking.finance import (
    BookingBalance,
    Payment,
    PaymentDetails,
    PaymentMethod,
    PaymentStatus,
    Refund,
    RefundReason,
)
from hotel_booking.repositories import payments as payment_repo
from hotel_booking.repositories import refunds as refund_repo
from hotel_booking.services import refunds, staff
from hotel_booking.services.validation import require_found, require_locked_booking


async def get_balance(*, connection: asyncpg.Connection, booking_id: int) -> BookingBalance:
    balance = await payment_repo.get_balance(connection=connection, booking_id=booking_id)
    return require_found(result=balance, message='Бронь не найдена')


async def create_payment(
    *,
    connection: asyncpg.Connection,
    booking_id: int,
    amount: Decimal,
    method: PaymentMethod,
    provider_ref: str | None,
    staff_id: int | None,
) -> Payment:
    async with connection.transaction():
        booking = await require_locked_booking(connection=connection, booking_id=booking_id)
        if booking.status == BookingStatus.cancelled:
            raise Conflict(code='payment_not_allowed', message='Отменённую бронь оплатить нельзя')
        accepted_by = await _validate_payment(
            connection=connection,
            hotel_id=booking.hotel_id,
            method=method,
            provider_ref=provider_ref,
            staff_id=staff_id,
        )
        existing = await _find_matching_payment(
            connection=connection, booking_id=booking_id, amount=amount, method=method, provider_ref=provider_ref
        )
        if existing is not None:
            return existing
        return await _create_payment_within_balance(
            connection=connection,
            booking_id=booking_id,
            amount=amount,
            method=method,
            provider_ref=provider_ref,
            accepted_by=accepted_by,
        )


async def _create_payment_within_balance(
    *,
    connection: asyncpg.Connection,
    booking_id: int,
    amount: Decimal,
    method: PaymentMethod,
    provider_ref: str | None,
    accepted_by: int | None,
) -> Payment:
    balance = await get_balance(connection=connection, booking_id=booking_id)
    if amount > balance.balance_due - balance.pending_amount:
        raise Conflict(code='overpayment', message='Сумма превышает остаток к оплате')
    payment = await payment_repo.create_payment(
        connection=connection,
        booking_id=booking_id,
        amount=amount,
        method=method,
        provider_ref=provider_ref,
        accepted_by=accepted_by,
    )
    if payment is None:
        raise Conflict(code='provider_ref_conflict', message='Идентификатор платежа уже используется')
    return payment


async def finish_payment(*, connection: asyncpg.Connection, payment_id: int, status: PaymentStatus) -> Payment:
    async with connection.transaction():
        reference = await payment_repo.get_payment(connection=connection, payment_id=payment_id)
        reference = require_found(result=reference, message='Платёж не найден')
        await require_locked_booking(connection=connection, booking_id=reference.booking_id)
        payment = await payment_repo.get_payment(connection=connection, payment_id=payment_id, for_update=True)
        payment = require_found(result=payment, message='Платёж не найден')
        if payment.status == status:
            return payment
        if payment.status != PaymentStatus.pending:
            raise Conflict(code='payment_already_processed', message='По платежу уже получен другой результат')
        updated = await payment_repo.finish_payment(connection=connection, payment_id=payment_id, status=status)
        if status == PaymentStatus.succeeded:
            await refunds.settle_overpayment(
                connection=connection, booking_id=payment.booking_id, reason=RefundReason.overpayment
            )
        return updated


async def list_payments(*, connection: asyncpg.Connection, booking_id: int) -> list[PaymentDetails]:
    async with connection.transaction(isolation='repeatable_read', readonly=True):
        payments = await payment_repo.list_payments(connection=connection, booking_id=booking_id)
        payments = require_found(result=payments, message='Бронь не найдена')
        if not payments:
            return []
        booking_refunds = await refund_repo.list_booking_refunds(connection=connection, booking_id=booking_id)
    by_payment: defaultdict[int, list[Refund]] = defaultdict(list)
    for refund in booking_refunds:
        by_payment[refund.payment_id].append(refund)
    return [PaymentDetails(payment=payment, refunds=by_payment[payment.id]) for payment in payments]


async def _validate_payment(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    method: PaymentMethod,
    provider_ref: str | None,
    staff_id: int | None,
) -> int | None:
    if method == PaymentMethod.card:
        if provider_ref is None:
            raise InvalidRequest(code='provider_ref_required', message='Укажите идентификатор платежа у провайдера')
        return None
    if staff_id is None:
        raise InvalidRequest(code='staff_required', message='Укажите сотрудника, принявшего наличные')
    if provider_ref is not None:
        raise InvalidRequest(code='invalid_payment', message='У наличного платежа нет идентификатора провайдера')
    await staff.require_staff(connection=connection, staff_id=staff_id, hotel_id=hotel_id, roles=staff.RECEPTION_ROLES)
    return staff_id


async def _find_matching_payment(
    *,
    connection: asyncpg.Connection,
    booking_id: int,
    amount: Decimal,
    method: PaymentMethod,
    provider_ref: str | None,
) -> Payment | None:
    if provider_ref is None:
        return None
    existing = await payment_repo.get_by_provider_ref(connection=connection, provider_ref=provider_ref)
    if existing is None or (existing.booking_id, existing.amount, existing.method) == (booking_id, amount, method):
        return existing
    raise Conflict(code='provider_ref_conflict', message='Идентификатор платежа уже используется')
