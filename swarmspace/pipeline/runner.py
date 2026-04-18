"""Pipeline orchestrator.

Tiny on purpose. Each stage is a pure function consumed by the next.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from ..models.schemas import IngestResult, SpaceIngestRequest
from ..models.tables import Space as SpaceRow
from . import extract as ex
from . import graph as gr
from . import ingest as ig
from . import segment as sg
from . import tribunal as tr


def _space_id(payload: SpaceIngestRequest) -> str:
    raw = (payload.source_url or payload.title) + str(payload.recorded_at or "")
    return "sp_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def run_full_pipeline(db: Session, payload: SpaceIngestRequest) -> IngestResult:
    space_id = _space_id(payload)
    space = db.get(SpaceRow, space_id)
    if space is None:
        space = SpaceRow(
            id=space_id,
            title=payload.title,
            source_url=payload.source_url,
            platform=payload.platform,
            host=payload.host,
            description=payload.description,
            tags=payload.tags,
            audience_listeners=payload.audience_listeners,
            recorded_at=payload.recorded_at or datetime.utcnow(),
            transcript_status="received",
            ingestion_status="processing",
        )
        db.add(space)
        db.flush()
    else:
        space.ingestion_status = "processing"
        # purge prior derived rows for idempotent re-ingest
        from sqlalchemy import delete

        from ..models.tables import Block as BlockRow, Edge as EdgeRow, Quote as QuoteRow

        block_ids = [bid for (bid,) in db.execute(
            __import__("sqlalchemy").select(BlockRow.id).where(BlockRow.space_id == space_id)
        )]
        if block_ids:
            db.execute(delete(QuoteRow).where(QuoteRow.block_id.in_(block_ids)))
        db.execute(delete(BlockRow).where(BlockRow.space_id == space_id))
        db.execute(delete(EdgeRow).where(
            ((EdgeRow.src_type == "space") & (EdgeRow.src_id == space_id))
            | ((EdgeRow.dst_type == "space") & (EdgeRow.dst_id == space_id))
        ))
        db.flush()

    # 1. ingest
    turns = ig.parse_transcript(payload.transcript)

    # 2. segment
    blocks = sg.segment(turns)

    # 3. extract
    speakers = ex.extract_speakers(blocks)
    per_block_topics, topics = ex.extract_topics(blocks)
    claims = ex.extract_claims(blocks)
    narratives = ex.extract_narratives(claims)
    objections = ex.extract_objections(blocks)
    quotes = ex.extract_quotes(blocks)

    # 4. tribunal
    block_scores = tr.score_blocks(blocks, claims, objections, quotes)
    speaker_scores = tr.score_speakers(blocks, block_scores, objections)

    # claim novelty = block novelty for the block it was made in
    novelty_by_seq = {bs.seq: bs.novelty for bs in block_scores}
    for c in claims:
        c.novelty = novelty_by_seq.get(c.block_seq, c.novelty)

    # 5. graph persist
    gr.persist(
        db,
        space=space,
        blocks=blocks,
        speakers=speakers,
        topics=topics,
        per_block_topics=per_block_topics,
        claims=claims,
        narratives=narratives,
        objections=objections,
        quotes=quotes,
        block_scores=block_scores,
        speaker_scores=speaker_scores,
    )

    space.transcript_status = "parsed"
    space.ingestion_status = "complete"

    honey = sum(1 for bs in block_scores if bs.grade in {"genesis", "honey"})
    propolis = sum(1 for bs in block_scores if bs.grade == "propolis")

    return IngestResult(
        space_id=space.id,
        blocks=len(blocks),
        speakers=len(speakers),
        topics=len(topics),
        claims=len(claims),
        narratives=len(narratives),
        quotes=len(quotes),
        honey_blocks=honey,
        propolis_blocks=propolis,
    )
