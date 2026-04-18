"""Export API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_session
from ..models.schemas import ExportRequest, ExportResult
from ..pipeline.export import export_jsonl

router = APIRouter(prefix="/api/export", tags=["export"])


@router.post("/jsonl", response_model=ExportResult)
def export(req: ExportRequest, db: Session = Depends(get_session)) -> ExportResult:
    try:
        path, n = export_jsonl(
            db,
            mode=req.mode,
            grades=req.grades,
            min_signal=req.min_signal,
            max_truth_risk=req.max_truth_risk,
            space_ids=req.space_ids,
            speaker_ids=req.speaker_ids,
            topic_ids=req.topic_ids,
            limit=req.limit,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    return ExportResult(mode=req.mode, rows=n, path=str(path))
