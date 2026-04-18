"""Spaces API — ingest + read."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models.schemas import (
    BlockOut,
    ClaimOut,
    IngestResult,
    QuoteOut,
    SpaceDetail,
    SpaceIngestRequest,
    SpaceOut,
    SpeakerOut,
)
from ..models.tables import Block, Claim, Edge, Quote, Space, Speaker
from ..pipeline.runner import run_full_pipeline

router = APIRouter(prefix="/api/spaces", tags=["spaces"])


def _space_summary(db: Session, space: Space) -> SpaceOut:
    block_count = db.scalar(select(func.count(Block.id)).where(Block.space_id == space.id)) or 0
    honey = db.scalar(
        select(func.count(Block.id)).where(Block.space_id == space.id, Block.grade.in_(["genesis", "honey"]))
    ) or 0
    return SpaceOut(
        id=space.id,
        title=space.title,
        host=space.host,
        source_url=space.source_url,
        recorded_at=space.recorded_at,
        tags=space.tags or [],
        transcript_status=space.transcript_status,
        ingestion_status=space.ingestion_status,
        block_count=block_count,
        honey_ratio=round(honey / block_count, 3) if block_count else 0.0,
    )


@router.post("/ingest", response_model=IngestResult)
def ingest(payload: SpaceIngestRequest, db: Session = Depends(get_session)) -> IngestResult:
    result = run_full_pipeline(db, payload)
    db.commit()
    return result


@router.get("", response_model=list[SpaceOut])
def list_spaces(db: Session = Depends(get_session)) -> list[SpaceOut]:
    return [_space_summary(db, s) for s in db.scalars(select(Space).order_by(Space.created_at.desc()))]


@router.get("/{space_id}", response_model=SpaceDetail)
def space_detail(space_id: str, db: Session = Depends(get_session)) -> SpaceDetail:
    space = db.get(Space, space_id)
    if not space:
        raise HTTPException(404, "space not found")

    blocks_q = db.scalars(select(Block).where(Block.space_id == space_id).order_by(Block.seq)).all()

    speaker_ids = {b.speaker_id for b in blocks_q if b.speaker_id}
    speakers_by_id: dict[str, Speaker] = {
        s.id: s for s in db.scalars(select(Speaker).where(Speaker.id.in_(speaker_ids)))
    }

    blocks_out: list[BlockOut] = []
    for b in blocks_q:
        sp = speakers_by_id.get(b.speaker_id) if b.speaker_id else None
        blocks_out.append(
            BlockOut(
                id=b.id,
                seq=b.seq,
                speaker_id=b.speaker_id,
                speaker_handle=sp.handle if sp else None,
                cleaned_text=b.cleaned_text,
                topic_guess=b.topic_guess,
                summary=b.summary,
                transcript_quality=b.transcript_quality,
                signal_density=b.signal_density,
                novelty=b.novelty,
                disagreement_richness=b.disagreement_richness,
                actionability=b.actionability,
                truth_risk=b.truth_risk,
                quote_quality=b.quote_quality,
                signal_score=b.signal_score,
                grade=b.grade,
                score_explain=b.score_explain or {},
            )
        )

    speakers_out = [
        SpeakerOut(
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
        for s in speakers_by_id.values()
    ]

    block_ids = [b.id for b in blocks_q]
    claim_edges = db.scalars(
        select(Edge).where(
            Edge.relation == "appeared_in",
            Edge.dst_type == "block",
            Edge.dst_id.in_(block_ids),
            Edge.src_type == "claim",
        )
    ).all()
    claim_ids = sorted({e.src_id for e in claim_edges})
    claims = db.scalars(select(Claim).where(Claim.id.in_(claim_ids))).all()
    claims_out = [
        ClaimOut(
            id=c.id,
            text=c.text,
            claim_type=c.claim_type,
            truth_risk=c.truth_risk,
            novelty=c.novelty,
            confidence=c.confidence,
            recurrence_count=c.recurrence_count,
        )
        for c in claims
    ]

    quotes = db.scalars(select(Quote).where(Quote.block_id.in_(block_ids))).all()
    quotes_out = [
        QuoteOut(id=q.id, text=q.text, quote_score=q.quote_score, speaker_id=q.speaker_id, block_id=q.block_id)
        for q in quotes
    ]

    return SpaceDetail(
        space=_space_summary(db, space),
        blocks=blocks_out,
        speakers=speakers_out,
        claims=claims_out,
        quotes=quotes_out,
    )
