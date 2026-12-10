from fastapi import APIRouter, status

from hotel_booking.services import staff
from hotel_booking.web.dependencies import Connection, PathId
from hotel_booking.web.mappers import response_list_mapper, response_mapper
from hotel_booking.web.schemas import StaffRequest, StaffResponse

router: APIRouter = APIRouter(tags=['staff'])


@router.get('/hotels/{hotel_id}/staff', summary='Список сотрудников гостиницы')
async def list_staff(*, connection: Connection, hotel_id: PathId, active: bool | None = None) -> list[StaffResponse]:
    employees = await staff.list_staff(connection=connection, hotel_id=hotel_id, active=active)
    return response_list_mapper(model=StaffResponse, entities=employees)


@router.post('/hotels/{hotel_id}/staff', status_code=status.HTTP_201_CREATED, summary='Добавить сотрудника')
async def create_staff(*, connection: Connection, hotel_id: PathId, request: StaffRequest) -> StaffResponse:
    employee = await staff.create_staff(
        connection=connection, hotel_id=hotel_id, full_name=request.full_name, role=request.role
    )
    return response_mapper(model=StaffResponse, entity=employee)


@router.post('/staff/{staff_id}/dismiss', summary='Оформить увольнение сотрудника')
async def dismiss_staff(*, connection: Connection, staff_id: PathId) -> StaffResponse:
    employee = await staff.dismiss_staff(connection=connection, staff_id=staff_id)
    return response_mapper(model=StaffResponse, entity=employee)
