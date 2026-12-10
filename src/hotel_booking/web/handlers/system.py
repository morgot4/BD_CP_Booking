from fastapi import APIRouter
from fastapi.responses import RedirectResponse

from hotel_booking.db import check_database
from hotel_booking.web.dependencies import Connection

router: APIRouter = APIRouter(tags=['system'])


@router.get('/', include_in_schema=False)
async def docs_redirect() -> RedirectResponse:
    return RedirectResponse('/docs')


@router.get('/health')
async def health(connection: Connection) -> dict[str, str]:
    await check_database(connection)
    return {'status': 'ok'}
