from fastapi import APIRouter

from hotel_booking.db import check_database
from hotel_booking.web.dependencies import Connection

router: APIRouter = APIRouter(tags=['system'])


@router.get('/health')
async def health(connection: Connection) -> dict[str, str]:
    await check_database(connection)
    return {'status': 'ok'}
