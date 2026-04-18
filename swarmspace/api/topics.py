"""Topics API — read-side detail view."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models.tables import Block, Edge, Speaker, Topic

router = APIRouter(prefix="/api/topics", tags=["topics"])


@router.get("")
def list_topics(limit: int = 50, db: Session = Depends(get_session)) -> list[dict]:
    rows = list(
        db.scalars(select(Topic).order_by(Topic.recurrence_score.desc()).limit(limit))
    )
    return [
        {
            "id": t.id,
            "name": t.canonical_name,
            "emergence_score": t.emergence_score,
            "recurrence_score": t.recurrence_score,
            "category": t.category,
        }
        for t in rows
    ]


@router.get("/{topic_id}")
def topic_detail(topic_id: str, db: Session = Depends(get_session)) -> dict:
    topic = db.get(Topic, topic_id)
    if not topic:
        raise HTTPException(404, "topic not found")

    block_edges = list(
        db.scalars(
            select(Edge).where(
                Edge.relation == "discusses",
                Edge.dst_type == "topic",
                Edge.dst_id == topic_id,
            )
        )
    )
    block_ids = [e.src_id for e in block_edges]
    blocks = list(db.scalars(select(Block).where(Block.id.in_(block_ids)))) if block_ids else []
    speaker_ids = {b.speaker_id for b in blocks if b.speaker_id}
    speakers = {
        s.id: s for s in db.scalars(select(Speaker).where(Speaker.id.in_(speaker_ids)))
    } if speaker_ids else {}

    return {
        "id": topic.id,
        "name": topic.canonical_name,
        "aliases": topic.aliases or [],
        "category": topic.category,
        "emergence_score": topic.emergence_score,
        "recurrence_score": topic.recurrence_score,
        "block_count": len(blocks),
        "speaker_count": len(speaker_ids),
        "speakers": [
            {"id": s.id, "handle": s.handle, "avg_signal_score": s.avg_signal_score}
            for s in speakers.values()
        ],
        "blocks": [
            {
                "id": b.id,
                "space_id": b.space_id,
                "speaker_id": b.speaker_id,
                "speaker": speakers[b.speaker_id].handle if b.speaker_id in speakers else None,
                "summary": b.summary,
                "grade": b.grade,
                "signal": b.signal_score,
            }
            for b in sorted(blocks, key=lambda x: -(x.signal_score or 0.0))[:50]
        ],
    }
