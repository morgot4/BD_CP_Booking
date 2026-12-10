import asyncpg

from hotel_booking.domain import BookingStatus, Conflict, HousekeepingStatus, HousekeepingTask, RoomStay
from hotel_booking.repositories import catalog as catalog_repo
from hotel_booking.repositories import stays as stay_repo
from hotel_booking.services import bookings, catalog
from hotel_booking.services.validation import require_found


async def check_in(*, connection: asyncpg.Connection, booking_id: int, room_id: int) -> RoomStay:
    async with connection.transaction():
        current = await bookings.lock_booking_status(connection=connection, booking_id=booking_id)
        await _lock_active_position(connection=connection, booking_id=booking_id, room_id=room_id)
        stay = await stay_repo.get_stay(connection=connection, booking_id=booking_id, room_id=room_id)
        if stay is not None and stay.checked_out_at is None:
            return stay
        if stay is not None or current not in {BookingStatus.confirmed, BookingStatus.checked_in}:
            raise Conflict(code='check_in_not_allowed', message='В этот номер по данной брони заселиться нельзя')
        await _require_ready_room(connection=connection, room_id=room_id)
        result = await stay_repo.create_stay(connection=connection, booking_id=booking_id, room_id=room_id)
        if current == BookingStatus.confirmed:
            await bookings.change_status(
                connection=connection,
                booking_id=booking_id,
                previous_status=current,
                new_status=BookingStatus.checked_in,
            )
        return result


async def check_out(*, connection: asyncpg.Connection, booking_id: int, room_id: int) -> RoomStay:
    async with connection.transaction():
        current = await bookings.lock_booking_status(connection=connection, booking_id=booking_id)
        await _lock_active_position(connection=connection, booking_id=booking_id, room_id=room_id)
        stay = await stay_repo.get_stay(connection=connection, booking_id=booking_id, room_id=room_id)
        if stay is None:
            raise Conflict(code='check_out_not_allowed', message='Гость ещё не заселён в номер')
        if stay.checked_out_at is not None:
            return stay
        if current != BookingStatus.checked_in:
            raise Conflict(code='check_out_not_allowed', message='Бронь должна быть в статусе проживания')
        closed = await stay_repo.close_stay(connection=connection, stay_id=stay.id)
        await stay_repo.create_cleaning_task(connection=connection, stay_id=stay.id)
        await bookings.reconcile_status(connection=connection, booking_id=booking_id, current=current)
        return closed


async def list_cleaning_tasks(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    status: HousekeepingStatus | None,
) -> list[HousekeepingTask]:
    await catalog.require_hotel(connection=connection, hotel_id=hotel_id)
    return await stay_repo.list_cleaning_tasks(connection=connection, hotel_id=hotel_id, status=status)


async def change_cleaning_status(
    *,
    connection: asyncpg.Connection,
    task_id: int,
    status: HousekeepingStatus,
) -> HousekeepingTask:
    async with connection.transaction():
        task = await _get_cleaning_task(connection=connection, task_id=task_id)
        await catalog_repo.lock_rooms(connection=connection, room_ids=[task.room_id])
        task = await _get_cleaning_task(connection=connection, task_id=task_id)
        current = task.status
        if current == status:
            return task
        if (current, status) not in {
            (HousekeepingStatus.pending, HousekeepingStatus.in_progress),
            (HousekeepingStatus.in_progress, HousekeepingStatus.done),
        }:
            raise Conflict(code='invalid_cleaning_state', message='Уборку нужно начать перед завершением')
        await stay_repo.update_cleaning_status(connection=connection, task_id=task_id, status=status)
        return await _get_cleaning_task(connection=connection, task_id=task_id)


async def _lock_active_position(*, connection: asyncpg.Connection, booking_id: int, room_id: int) -> None:
    position = await bookings.require_position(connection=connection, booking_id=booking_id, room_id=room_id)
    if position.cancelled_at is not None:
        raise Conflict(code='room_cancelled', message='Номер отменён в этой брони')
    await catalog_repo.lock_rooms(connection=connection, room_ids=[room_id])


async def _require_ready_room(*, connection: asyncpg.Connection, room_id: int) -> None:
    if await stay_repo.has_active_stay(connection=connection, room_id=room_id):
        raise Conflict(code='room_occupied', message='В номере ещё проживает другой гость')
    if await stay_repo.has_pending_cleaning(connection=connection, room_id=room_id):
        raise Conflict(code='cleaning_required', message='Сначала завершите уборку номера')


async def _get_cleaning_task(*, connection: asyncpg.Connection, task_id: int) -> HousekeepingTask:
    task = await stay_repo.get_cleaning_task(connection=connection, task_id=task_id)
    return require_found(result=task, message='Задача на уборку не найдена')
