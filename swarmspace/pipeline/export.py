"""Stage 6 — Honey Forge dataset export.

Pulls graph-filtered rows out of the Honey Graph and emits JSONL in one of
several training-shaped modes. Every row carries provenance metadata so the
dataset is auditable end to end.

modes:
    qa                  — block summary -> Q/A
    claim_class         — claim text + label (assertion/data/opinion)
    objection_response  — challenged claim + response pair
    narrative_fact      — narrative text vs concrete data claims
    stance              — speaker stance toward narrative
    speaker_profile     — rolled speaker profile dump
    market_memo         — high-signal blocks rolled into a memo bundle
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models.tables import (
    Block,
    Claim,
    Edge,
    Narrative,
    Quote,
    Space,
    Speaker,
)


def _filtered_blocks(
    db: Session,
    grades: list[str],
    min_signal: float,
    max_truth_risk: float,
    space_ids: Optional[list[str]],
) -> list[Block]:
    stmt = select(Block).where(
        Block.signal_score >= min_signal,
        Block.truth_risk <= max_truth_risk,
        Block.grade.in_(grades),
    )
    if space_ids:
        stmt = stmt.where(Block.space_id.in_(space_ids))
    return list(db.scalars(stmt))


def _block_meta(b: Block, speaker: Optional[Speaker]) -> dict:
    return {
        "space_id": b.space_id,
        "block_id": b.id,
        "speaker_id": speaker.id if speaker else None,
        "speaker_handle": speaker.handle if speaker else None,
        "topic": b.topic_guess,
        "grade": b.grade,
        "scores": {
            "signal": b.signal_score,
            "novelty": b.novelty,
            "truth_risk": b.truth_risk,
            "actionability": b.actionability,
            "disagreement_richness": b.disagreement_richness,
            "quote_quality": b.quote_quality,
        },
        "start_seconds": b.start_time,
    }


def _qa_rows(db: Session, blocks: list[Block]) -> Iterable[dict]:
    for b in blocks:
        speaker = db.get(Speaker, b.speaker_id) if b.speaker_id else None
        instruction = f"Summarise the speaker's point on '{b.topic_guess or 'this topic'}'."
        yield {
            "instruction": instruction,
            "input": b.cleaned_text,
            "output": b.summary or b.cleaned_text[:240],
            "metadata": _block_meta(b, speaker),
        }


def _claim_class_rows(db: Session, blocks: list[Block]) -> Iterable[dict]:
    for b in blocks:
        claim_edges = db.scalars(
            select(Edge).where(
                Edge.relation == "appeared_in",
                Edge.dst_type == "block",
                Edge.dst_id == b.id,
                Edge.src_type == "claim",
            )
        ).all()
        for e in claim_edges:
            claim = db.get(Claim, e.src_id)
            if not claim:
                continue
            speaker = db.get(Speaker, b.speaker_id) if b.speaker_id else None
            yield {
                "instruction": "Classify this claim as assertion, data, or opinion.",
                "input": claim.text,
                "output": claim.claim_type,
                "metadata": {
                    **_block_meta(b, speaker),
                    "claim_id": claim.id,
                    "truth_risk": claim.truth_risk,
                    "novelty": claim.novelty,
                    "confidence": claim.confidence,
                },
            }


def _objection_rows(db: Session, blocks: list[Block]) -> Iterable[dict]:
    block_ids = {b.id for b in blocks}
    challenges = db.scalars(
        select(Edge).where(Edge.relation == "challenged", Edge.src_type == "speaker", Edge.dst_type == "speaker")
    ).all()
    for e in challenges:
        target = db.get(Speaker, e.dst_id)
        challenger = db.get(Speaker, e.src_id)
        if not target or not challenger:
            continue
        # find a target block that fits the filter
        target_block = db.scalar(
            select(Block).where(Block.speaker_id == target.id, Block.id.in_(block_ids))
        )
        if not target_block:
            continue
        challenger_block = db.scalar(
            select(Block).where(Block.speaker_id == challenger.id, Block.id.in_(block_ids))
        )
        if not challenger_block:
            continue
        yield {
            "instruction": "Write a sharp, evidence-led objection to the following position.",
            "input": target_block.cleaned_text,
            "output": challenger_block.cleaned_text,
            "metadata": {
                "target_speaker": target.handle,
                "challenger_speaker": challenger.handle,
                "target_block_id": target_block.id,
                "challenger_block_id": challenger_block.id,
                "target_grade": target_block.grade,
                "challenger_grade": challenger_block.grade,
            },
        }


def _narrative_fact_rows(db: Session, blocks: list[Block]) -> Iterable[dict]:
    block_ids = {b.id for b in blocks}
    narratives = list(db.scalars(select(Narrative)))
    for n in narratives:
        claim_ids = [
            e.dst_id for e in db.scalars(
                select(Edge).where(Edge.relation == "includes", Edge.src_type == "narrative", Edge.src_id == n.id)
            )
        ]
        if not claim_ids:
            continue
        data_claims, opinion_claims = [], []
        for cid in claim_ids:
            c = db.get(Claim, cid)
            if not c:
                continue
            (data_claims if c.claim_type == "data" else opinion_claims).append(c)
        if not data_claims or not opinion_claims:
            continue
        yield {
            "instruction": f"Distinguish narrative framing from concrete data within '{n.label}'.",
            "input": "\n".join(o.text for o in opinion_claims[:5]),
            "output": "\n".join(d.text for d in data_claims[:5]),
            "metadata": {
                "narrative_id": n.id,
                "controversy_score": n.controversy_score,
                "momentum_score": n.momentum_score,
                "claim_ids": claim_ids,
            },
        }
        _ = block_ids  # block filter kept for future per-narrative slicing


def _stance_rows(db: Session, blocks: list[Block]) -> Iterable[dict]:
    pushes = db.scalars(
        select(Edge).where(Edge.relation == "pushes", Edge.src_type == "speaker", Edge.dst_type == "narrative")
    ).all()
    for e in pushes:
        speaker = db.get(Speaker, e.src_id)
        narrative = db.get(Narrative, e.dst_id)
        if not speaker or not narrative:
            continue
        yield {
            "instruction": "Identify the speaker's stance on the given narrative.",
            "input": f"Speaker: @{speaker.handle.lstrip('@')}\nNarrative: {narrative.label}",
            "output": "supports",
            "metadata": {
                "speaker_id": speaker.id,
                "narrative_id": narrative.id,
                "speaker_signal": speaker.avg_signal_score,
                "speaker_truth_risk": speaker.avg_truth_risk,
            },
        }


def _speaker_profile_rows(db: Session, _blocks: list[Block]) -> Iterable[dict]:
    for s in db.scalars(select(Speaker)):
        yield {
            "instruction": "Produce a one-paragraph analyst profile of this X Spaces speaker.",
            "input": json.dumps({
                "handle": s.handle,
                "appearances": s.total_appearances,
                "avg_signal_score": s.avg_signal_score,
                "avg_novelty": s.avg_novelty,
                "avg_truth_risk": s.avg_truth_risk,
                "avg_conviction": s.avg_conviction,
                "avg_influence": s.avg_influence,
                "signal_to_noise": s.signal_to_noise,
            }),
            "output": (
                f"@{s.handle.lstrip('@')} has appeared in {s.total_appearances} space(s). "
                f"Average signal {s.avg_signal_score:.2f}, novelty {s.avg_novelty:.2f}, "
                f"truth-risk {s.avg_truth_risk:.2f}, conviction {s.avg_conviction:.2f}. "
                f"Net signal/noise {s.signal_to_noise:.2f}."
            ),
            "metadata": {"speaker_id": s.id},
        }


def _market_memo_rows(db: Session, blocks: list[Block]) -> Iterable[dict]:
    by_space: dict[str, list[Block]] = {}
    for b in blocks:
        by_space.setdefault(b.space_id, []).append(b)
    for space_id, bs in by_space.items():
        space = db.get(Space, space_id)
        bs.sort(key=lambda x: x.signal_score, reverse=True)
        bullets = []
        sources = []
        for b in bs[:8]:
            speaker = db.get(Speaker, b.speaker_id) if b.speaker_id else None
            handle = speaker.handle if speaker else "unknown"
            bullets.append(f"- ({b.grade}, sig {b.signal_score:.2f}) {handle}: {b.summary}")
            sources.append(b.id)
        yield {
            "instruction": "Write a one-page market intelligence memo from the top-signal blocks of this Space.",
            "input": (space.title if space else space_id) + "\n\n" + "\n".join(bullets),
            "output": "TODO: model-generated memo",
            "metadata": {
                "space_id": space_id,
                "block_ids": sources,
                "min_signal": min((b.signal_score for b in bs), default=0.0),
                "max_truth_risk": max((b.truth_risk for b in bs), default=0.0),
            },
        }


_MODES = {
    "qa": _qa_rows,
    "claim_class": _claim_class_rows,
    "objection_response": _objection_rows,
    "narrative_fact": _narrative_fact_rows,
    "stance": _stance_rows,
    "speaker_profile": _speaker_profile_rows,
    "market_memo": _market_memo_rows,
}


def export_jsonl(
    db: Session,
    mode: str,
    *,
    grades: list[str],
    min_signal: float,
    max_truth_risk: float,
    space_ids: Optional[list[str]] = None,
    speaker_ids: Optional[list[str]] = None,  # noqa: ARG001 — reserved
    topic_ids: Optional[list[str]] = None,    # noqa: ARG001 — reserved
    limit: Optional[int] = None,
) -> tuple[Path, int]:
    if mode not in _MODES:
        raise ValueError(f"unknown export mode: {mode}")

    blocks = _filtered_blocks(db, grades, min_signal, max_truth_risk, space_ids)
    rows = _MODES[mode](db, blocks)

    ts = time.strftime("%Y%m%dT%H%M%S")
    out_path = settings.export_dir / f"{mode}_{ts}.jsonl"
    n = 0
    with out_path.open("w", encoding="utf-8") as fp:
        for row in rows:
            if limit is not None and n >= limit:
                break
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
    return out_path, n
