from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, Response

from ..security import check_signed
from ..storage import get_storage

router = APIRouter(tags=["media"])


@router.get("/media/{key:path}")
def media(key: str, exp: int = Query(...), sig: str = Query(...)):
    """Private media through short-lived signed URLs; supports Range requests for seeking."""
    if not check_signed(f"/media/{key}", exp, sig):
        raise HTTPException(403, "This media link has expired.")
    storage = get_storage()
    headers = {"Cache-Control": "private, max-age=600"}
    if not storage.local:
        try:
            return Response(storage.get_bytes(key), media_type="application/octet-stream", headers=headers)
        except FileNotFoundError:
            raise HTTPException(404) from None
    try:
        path = storage.path(key)
    except ValueError:
        raise HTTPException(404) from None
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, headers=headers)
