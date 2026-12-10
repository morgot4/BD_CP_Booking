from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from hotel_booking.domain import BookingStatus, HousekeepingStatus

PositiveId = Annotated[int, Field(ge=1, le=9223372036854775807)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
GuestCount = Annotated[int, Field(ge=1, le=2147483647)]
RoomCapacity = Annotated[int, Field(ge=1, le=32767)]
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$'),
]
NightlyRate = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]


class ApiModel(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)


class HotelRequest(ApiModel):
    """Данные гостиницы для создания или обновления."""

    name: ShortText
    """Название гостиницы."""
    city: ShortText
    """Город, в котором находится гостиница."""


class HotelResponse(HotelRequest):
    """Карточка гостиницы."""

    id: int
    """Идентификатор гостиницы."""


class RoomTypeRequest(ApiModel):
    """Данные типа номера для создания или обновления."""

    name: ShortText
    """Название типа номера."""
    capacity: RoomCapacity
    """Максимальное число гостей в одном номере этого типа."""


class RoomTypeResponse(RoomTypeRequest):
    """Карточка типа номера."""

    id: int
    """Идентификатор типа номера."""


class RoomRequest(ApiModel):
    """Данные номера для создания или обновления."""

    number: ShortText
    """Обозначение номера внутри гостиницы."""
    room_type_id: PositiveId
    """Идентификатор типа номера."""


class RoomResponse(RoomRequest):
    """Карточка номера гостиницы."""

    id: int
    """Идентификатор номера."""
    hotel_id: int
    """Идентификатор гостиницы, в которой находится номер."""


class RateRequest(ApiModel):
    """Тариф номера и дата начала его действия."""

    valid_from: date
    """Первый день действия тарифа."""
    nightly_rate: NightlyRate
    """Цена за одну ночь проживания."""


class RateVersionResponse(RateRequest):
    """Сохранённая версия тарифа."""

    recorded_at: datetime
    """Дата и время регистрации версии тарифа."""


class RateHistoryResponse(RateVersionResponse):
    """Версия тарифа с вычисленной границей периода действия."""

    valid_to: date | None
    """Первый день действия следующего тарифа, если он задан."""


class AvailableRoomResponse(ApiModel):
    """Свободный номер и его стоимость на запрошенные даты."""

    room_id: int
    """Идентификатор номера."""
    hotel_id: int
    """Идентификатор гостиницы."""
    hotel_name: str
    """Название гостиницы."""
    city: str
    """Город, в котором находится гостиница."""
    number: str
    """Обозначение номера внутри гостиницы."""
    room_type: str
    """Название типа номера."""
    capacity: int
    """Максимальное число гостей в номере."""
    nightly_rate: Decimal
    """Цена за ночь по тарифу на дату заезда."""
    total_amount: Decimal
    """Стоимость номера за все запрошенные ночи."""


class GuestRequest(ApiModel):
    """Данные для регистрации гостя."""

    full_name: ShortText
    """Полное имя гостя."""
    email: Email
    """Адрес электронной почты гостя."""


class GuestResponse(GuestRequest):
    """Карточка зарегистрированного гостя."""

    id: int
    """Идентификатор гостя."""


class BookingCreateRequest(ApiModel):
    """Параметры заявки на бронирование номеров."""

    guest_id: PositiveId
    """Идентификатор гостя, на которого оформляется бронь."""
    hotel_id: PositiveId
    """Идентификатор гостиницы, в которой бронируются номера."""
    room_ids: Annotated[list[PositiveId], Field(min_length=1)]
    """Идентификаторы выбранных номеров."""
    guest_count: GuestCount
    """Общее число гостей во всех выбранных номерах."""
    check_in: date
    """Плановая дата заезда."""
    check_out: date
    """Плановая дата выезда, которая не входит в оплачиваемые ночи."""


class BookingDecisionRequest(ApiModel):
    """Решение администратора по брони."""

    decision: Annotated[Literal[BookingStatus.confirmed, BookingStatus.cancelled], Field(examples=['confirmed'])]
    """Подтверждение или отклонение брони."""


class BookingAcceptedResponse(ApiModel):
    """Подтверждение постановки заявки на бронь в очередь."""

    status: Literal['ok']
    """Заявка на бронь принята в обработку."""


class BookingSummaryResponse(ApiModel):
    """Сводка по брони."""

    id: int
    """Идентификатор брони."""
    guest_id: int
    """Идентификатор гостя, на которого оформлена бронь."""
    hotel_id: int
    """Идентификатор гостиницы."""
    status: BookingStatus
    """Текущий статус брони."""
    created_at: datetime
    """Дата и время создания брони."""
    total_amount: Decimal
    """Общая стоимость неотменённых позиций брони."""


class BookingRoomResponse(ApiModel):
    """Номер в составе брони."""

    room_id: int
    """Идентификатор номера."""
    room_number: str
    """Обозначение номера внутри гостиницы."""
    check_in: date
    """Плановая дата заезда."""
    check_out: date
    """Плановая дата выезда."""
    agreed_nightly_rate: Decimal
    """Цена за ночь, зафиксированная при бронировании."""
    cancelled_at: datetime | None
    """Время отмены этого номера в брони, если его отменили."""
    checked_in_at: datetime | None
    """Фактическое время заселения, если оно состоялось."""
    checked_out_at: datetime | None
    """Фактическое время выезда, если он состоялся."""


class BookingDetailsResponse(BookingSummaryResponse):
    """Сводка по брони и её позиции."""

    rooms: list[BookingRoomResponse]
    """Все номера, входившие в бронь, включая отменённые позиции."""


class BookingHistoryResponse(ApiModel):
    """Запись в истории статусов брони."""

    id: int
    """Идентификатор записи истории."""
    booking_id: int
    """Идентификатор брони."""
    previous_status: BookingStatus | None
    """Статус до изменения, если бронь уже существовала."""
    new_status: BookingStatus
    """Статус после изменения."""
    changed_at: datetime
    """Дата и время записи нового статуса."""


class StayResponse(ApiModel):
    """Фактическое проживание по брони."""

    id: int
    """Идентификатор проживания."""
    booking_id: int
    """Идентификатор брони."""
    room_id: int
    """Идентификатор номера."""
    checked_in_at: datetime
    """Фактическое время заселения."""
    checked_out_at: datetime | None
    """Фактическое время выезда, если он состоялся."""


class HousekeepingRequest(ApiModel):
    """Запрос на изменение статуса уборки."""

    status: Literal[HousekeepingStatus.in_progress, HousekeepingStatus.done]
    """Статус начала или завершения уборки."""


class HousekeepingResponse(ApiModel):
    """Задача на уборку номера после выезда."""

    id: int
    """Идентификатор задачи на уборку."""
    room_stay_id: int
    """Идентификатор проживания, после которого назначена уборка."""
    booking_id: int
    """Идентификатор брони завершённого проживания."""
    room_id: int
    """Идентификатор номера, который нужно убрать."""
    hotel_id: int
    """Идентификатор гостиницы."""
    status: HousekeepingStatus
    """Текущий статус уборки."""
    created_at: datetime
    """Дата и время постановки задачи на уборку."""
    started_at: datetime | None
    """Дата и время начала уборки, если она началась."""
    completed_at: datetime | None
    """Дата и время завершения уборки, если она закончилась."""


class DailyOccupancyResponse(ApiModel):
    """Загрузка гостиницы на одну ночь."""

    stay_date: date
    """Дата начала ночи."""
    total_rooms: int
    """Число номеров в текущем каталоге гостиницы."""
    booked_rooms: int
    """Число номеров с действующей позицией брони на эту ночь."""
    occupancy_percent: Decimal | None
    """Процент забронированных номеров, если в гостинице есть номера."""


class BookingValueResponse(ApiModel):
    """Стоимость забронированных ночей для типа номера."""

    room_type_id: int
    """Идентификатор типа номера."""
    room_type: str
    """Текущее название типа номера."""
    booked_nights: int
    """Количество неотменённых ночей, попавших в период."""
    total_amount: Decimal
    """Сумма за эти ночи по зафиксированному в бронях тарифу."""


class DailyStatusChangesResponse(ApiModel):
    """Число записей журнала для одного статуса за день."""

    event_date: date
    """Дата записи в журнал по UTC."""
    status: BookingStatus
    """Статус, в который перешла бронь."""
    event_count: int
    """Количество записей об этом статусе за день."""
