from fastapi import APIRouter

from sohbat_api.api.v1 import (
    interviews,
    kits,
    live,
    me,
    org,
    practice,
    reports,
    room,
    vaght,
)
from sohbat_api.api.v1.internal import router as internal_router

router = APIRouter()
for module in (me, practice, kits, interviews, room, reports, live, org, vaght):
    router.include_router(module.router)

__all__ = ["internal_router", "router"]
