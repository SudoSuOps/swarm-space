"""Signal memo API — deterministic markdown analyst memo for a Space."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..db import get_session
from ..models.tables import Space
from ..skills.space_signal_memo import build_memo

router = APIRouter(prefix="/api/memo", tags=["memo"])


@router.get("/{space_id}", response_class=PlainTextResponse)
def signal_memo(space_id: str, db: Session = Depends(get_session)) -> str:
    space = db.get(Space, space_id)
    if not space:
        raise HTTPException(404, "space not found")
    return build_memo(db, space_id)
