from fastapi import APIRouter

from hotel_booking.web.handlers import bookings, catalog, finance, reports, staff, stays, system

router: APIRouter = APIRouter()
api_router: APIRouter = APIRouter(prefix='/api/v1')
api_router.include_router(catalog.router)
api_router.include_router(bookings.router)
api_router.include_router(stays.router)
api_router.include_router(reports.router)
api_router.include_router(staff.router)
api_router.include_router(finance.router)
router.include_router(system.router)
router.include_router(api_router)
