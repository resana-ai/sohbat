"""Routes that exist only with the fake Platform (``SOHBAT_PLATFORM_MODE=fake``)."""

from fastapi import APIRouter, Request, Response

router = APIRouter(prefix="/dev", tags=["dev"], include_in_schema=False)


@router.put("/uploads/{file_id}", status_code=204)
async def upload(file_id: str, request: Request) -> Response:
    request.app.state.platform.files[file_id] = await request.body()
    return Response(status_code=204)
