from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from hotel_booking.db import open_pool
from hotel_booking.domain import Conflict, DomainError, InvalidRequest, NotFound
from hotel_booking.web.urls import router

ERROR_STATUS: dict[type[DomainError], int] = {
    NotFound: status.HTTP_404_NOT_FOUND,
    Conflict: status.HTTP_409_CONFLICT,
    InvalidRequest: status.HTTP_422_UNPROCESSABLE_ENTITY,
}


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    pool = await open_pool()
    application.state.pool = pool
    try:
        yield
    finally:
        await pool.close()


async def domain_error_handler(request: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, DomainError):
        raise error
    return JSONResponse(
        status_code=ERROR_STATUS.get(type(error), status.HTTP_400_BAD_REQUEST),
        content={'code': error.code, 'detail': str(error)},
    )


app: FastAPI = FastAPI(
    title='Бронирование гостиниц',
    description=(
        'В **catalog** можно найти номер и посмотреть тарифы, в **bookings** — подать и подтвердить заявку, '
        'в **reception** оформить заезд, выезд и уборку. В **staff** доступен каталог сотрудников, '
        'в **payments** и **refunds** можно провести оплату и возврат. В **reports** доступны отчёты руководителя.'
    ),
    lifespan=lifespan,
)
app.add_exception_handler(DomainError, domain_error_handler)
app.include_router(router)
