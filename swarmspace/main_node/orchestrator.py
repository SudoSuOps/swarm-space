"""Main-node orchestrator.

Runs the MAIN_PROFILE_SKILLS in order against a SourceArtifact, returning an
IngestResult. Each skill writes its outputs into the shared `inputs` dict for
the next stage. Idempotent: re-ingesting the same artifact re-derives blocks
+ edges for that space cleanly.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models.schemas import IngestResult
from ..models.tables import (
    Block as BlockRow,
    Edge as EdgeRow,
    LedgerEntry,
    Quote as QuoteRow,
    Space as SpaceRow,
)
from ..plugins.base import SourceArtifact
from ..skills import registry
from ..skills.base import SkillContext
from .profile import MAIN_PROFILE_SKILLS


def _space_id(artifact: SourceArtifact) -> str:
    raw = (artifact.source_url or artifact.title) + str(artifact.recorded_at or "")
    return "sp_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _purge_prior_derivations(db: Session, space_id: str) -> None:
    block_ids = [bid for (bid,) in db.execute(select(BlockRow.id).where(BlockRow.space_id == space_id))]
    if block_ids:
        db.execute(delete(QuoteRow).where(QuoteRow.block_id.in_(block_ids)))
    db.execute(delete(BlockRow).where(BlockRow.space_id == space_id))
    db.execute(
        delete(EdgeRow).where(
            ((EdgeRow.src_type == "space") & (EdgeRow.src_id == space_id))
            | ((EdgeRow.dst_type == "space") & (EdgeRow.dst_id == space_id))
        )
    )
    db.flush()


def _upsert_space(db: Session, artifact: SourceArtifact, source_hash: str) -> SpaceRow:
    sid = _space_id(artifact)
    space = db.get(SpaceRow, sid)
    if space is None:
        space = SpaceRow(
            id=sid,
            title=artifact.title,
            source_url=artifact.source_url,
            platform=artifact.platform,
            host=artifact.host,
            description=artifact.description,
            tags=artifact.tags,
            audience_listeners=artifact.audience_listeners,
            recorded_at=artifact.recorded_at or datetime.utcnow(),
            transcript_status="received",
            ingestion_status="processing",
        )
        db.add(space)
    else:
        space.ingestion_status = "processing"
        _purge_prior_derivations(db, sid)
    db.flush()
    db.add(
        LedgerEntry(
            space_id=sid,
            stage="capture",
            payload_hash=source_hash,
            meta={"platform": artifact.platform, "source_url": artifact.source_url},
        )
    )
    db.flush()
    return space


def ingest_artifact(db: Session, artifact: SourceArtifact) -> IngestResult:
    """Run the full main-node pipeline against a SourceArtifact."""

    ctx = SkillContext(
        inputs={"artifact": artifact.as_dict()},
        state={"db": db},
        meta={"platform": artifact.platform, "source_url": artifact.source_url},
    )

    receipts: list[dict] = []

    for stage_name in MAIN_PROFILE_SKILLS:
        skill = registry.get(stage_name)
        result = skill.run(ctx)
        receipts.append(result.receipts)
        if not result.ok:
            raise RuntimeError(f"{stage_name} failed: {result.errors}")
        # Stage-specific side effects:
        if stage_name == "space_capture":
            space = _upsert_space(db, artifact, result.outputs["source_hash"])
            ctx.state["space_row"] = space
        # Roll outputs forward.
        ctx.inputs.update(result.outputs)

    space: SpaceRow = ctx.state["space_row"]
    space.transcript_status = "parsed"
    space.ingestion_status = "complete"

    block_scores = ctx.inputs.get("block_scores") or []
    honey = sum(1 for bs in block_scores if bs.grade in {"genesis", "honey"})
    propolis = sum(1 for bs in block_scores if bs.grade == "propolis")

    return IngestResult(
        space_id=space.id,
        blocks=len(ctx.inputs.get("blocks") or []),
        speakers=len(ctx.inputs.get("speakers") or {}),
        topics=len(ctx.inputs.get("topics") or {}),
        claims=len(ctx.inputs.get("claims") or []),
        narratives=len(ctx.inputs.get("narratives") or []),
        quotes=len(ctx.inputs.get("quotes") or []),
        honey_blocks=honey,
        propolis_blocks=propolis,
    )


def ingest_from_ref(db: Session, ref: str, **adapter_kwargs) -> IngestResult:
    """Convenience: pick the right adapter for `ref`, then ingest."""
    from ..plugins import registry as plugin_registry  # local import to allow override

    adapter = plugin_registry.for_ref(ref)
    artifact = adapter.fetch(ref, **adapter_kwargs)
    if not artifact.transcript:
        raise RuntimeError(
            f"adapter {adapter.name} produced no transcript for {ref}; "
            "needs edge capture or sidecar transcript file."
        )
    return ingest_artifact(db, artifact)


__all__ = ["ingest_artifact", "ingest_from_ref"]
