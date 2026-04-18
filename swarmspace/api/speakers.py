"""Speakers API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models.schemas import SpeakerOut
from ..models.tables import Speaker

router = APIRouter(prefix="/api/speakers", tags=["speakers"])


def _to_out(s: Speaker) -> SpeakerOut:
    return SpeakerOut(
        id=s.id,
        handle=s.handle,
        display_name=s.display_name,
        total_appearances=s.total_appearances,
        avg_signal_score=s.avg_signal_score,
        avg_novelty=s.avg_novelty,
        avg_truth_risk=s.avg_truth_risk,
        avg_conviction=s.avg_conviction,
        avg_influence=s.avg_influence,
        signal_to_noise=s.signal_to_noise,
        recurring_topics=s.recurring_topics or [],
    )


@router.get("", response_model=list[SpeakerOut])
def list_speakers(db: Session = Depends(get_session)) -> list[SpeakerOut]:
    return [
        _to_out(s)
        for s in db.scalars(select(Speaker).order_by(Speaker.avg_signal_score.desc()))
    ]


@router.get("/{speaker_id}", response_model=SpeakerOut)
def speaker_detail(speaker_id: str, db: Session = Depends(get_session)) -> SpeakerOut:
    s = db.get(Speaker, speaker_id)
    if not s:
        raise HTTPException(404, "speaker not found")
    return _to_out(s)
