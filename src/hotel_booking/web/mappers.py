from collections.abc import Sequence
from dataclasses import asdict

from pydantic import BaseModel

from hotel_booking.domain import BookingDetails, BookingRequest
from hotel_booking.finance import PaymentDetails
from hotel_booking.web.schemas import (
    BookingCreateRequest,
    BookingDetailsResponse,
    BookingRoomResponse,
    PaymentDetailsResponse,
    RefundResponse,
)


def response_mapper[ResponseModel: BaseModel](*, model: type[ResponseModel], entity: object) -> ResponseModel:
    return model.model_validate(entity, from_attributes=True)


def response_list_mapper[ResponseModel: BaseModel](
    *,
    model: type[ResponseModel],
    entities: Sequence[object],
) -> list[ResponseModel]:
    return [response_mapper(model=model, entity=entity) for entity in entities]


def booking_request_mapper(request: BookingCreateRequest) -> BookingRequest:
    """Convert the HTTP request into the booking service input."""
    return BookingRequest(
        guest_id=request.guest_id,
        hotel_id=request.hotel_id,
        room_ids=request.room_ids,
        guest_count=request.guest_count,
        check_in=request.check_in,
        check_out=request.check_out,
    )


def booking_details_mapper(details: BookingDetails) -> BookingDetailsResponse:
    """Combine the booking summary and booked rooms into one response."""
    rooms = response_list_mapper(model=BookingRoomResponse, entities=details.rooms)
    return BookingDetailsResponse(**asdict(details.booking), rooms=rooms)


def payment_details_mapper(details: PaymentDetails) -> PaymentDetailsResponse:
    refunds = response_list_mapper(model=RefundResponse, entities=details.refunds)
    return PaymentDetailsResponse(**asdict(details.payment), refunds=refunds)
