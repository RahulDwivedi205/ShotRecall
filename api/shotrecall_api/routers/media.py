from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from ..security import check_signed
from ..storage import get_storage

router = APIRouter(tags=["media"])


@router.get("/media/{key:path}")
def media(key: str, exp: int = Query(...), sig: str = Query(...)):
    """Private media through short-lived signed URLs; supports Range requests for seeking."""
    if not check_signed(f"/media/{key}", exp, sig):
        raise HTTPException(403, "This media link has expired.")
    try:
        path = get_storage().path(key)
    except ValueError:
        raise HTTPException(404) from None
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, headers={"Cache-Control": "private, max-age=600"})
