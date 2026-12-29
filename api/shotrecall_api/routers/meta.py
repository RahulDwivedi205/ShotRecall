import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import current_user
from ..models import UsageEvent, User

router = APIRouter(tags=["meta"])

EVENT_KINDS = {"search_opened", "result_previewed", "comparison_opened", "third_comparison", "note_added",
               "link_shared", "sync_mode_changed"}


class EventIn(BaseModel):
    kind: str = Field(max_length=40)
    payload: dict = Field(default_factory=dict)


@router.get("/health")
def health():
    """Liveness plus the features this deployment offers (the web app reads video_uploads)."""
    s = get_settings()
    return {"ok": True, "video_uploads": s.video_uploads, "upload_mode": s.upload_mode, "storage": s.storage_backend}


@router.get("/evaluation")
def evaluation():
    """The published evaluation report (synthetic until the pilot data exists)."""
    path = get_settings().eval_results_path
    if not path.exists():
        raise HTTPException(404, "No evaluation has been run. Run: shotrecall eval")
    r = json.loads(path.read_text())
    r.pop("queries", None)
    return r


@router.post("/events", status_code=204)
def record(body: EventIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Instrumentation for the timed pilot: e.g. time from search_opened to third_comparison."""
    if body.kind not in EVENT_KINDS:
        raise HTTPException(422, "Unknown event kind.")
    db.add(UsageEvent(user_id=user.id, kind=body.kind, payload=body.payload))
    db.commit()
