"""Stage 5 — graph persistence.

Take everything the prior stages produced and write it to the Honey Graph.
Single typed `edges` table keeps queries simple while leaving the door open
to a Neo4j swap (one row per edge, with relation as the type).

Rolling speaker stats (total_appearances, avg_signal, …) are merged on every
ingest so the speaker becomes more accurate the more they show up.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from ..models.tables import (
    Block as BlockRow,
    Claim as ClaimRow,
    Edge as EdgeRow,
    LedgerEntry,
    Narrative as NarrativeRow,
    Quote as QuoteRow,
    Space as SpaceRow,
    Speaker as SpeakerRow,
    Topic as TopicRow,
)
from .extract import (
    ClaimExtract,
    NarrativeExtract,
    ObjectionExtract,
    QuoteExtract,
    SpeakerExtract,
    TopicExtract,
)
from .ingest import Turn
from .segment import Block as BlockObj
from .tribunal import BlockScore, SpeakerScore


def _hash_payload(payload: object) -> str:
    return hashlib.sha256(repr(payload).encode("utf-8")).hexdigest()


def _upsert_edge(
    db: Session,
    src_type: str,
    src_id: str,
    relation: str,
    dst_type: str,
    dst_id: str,
    weight: float = 1.0,
    evidence: Optional[dict] = None,
) -> None:
    stmt = sqlite_insert(EdgeRow).values(
        src_type=src_type,
        src_id=src_id,
        relation=relation,
        dst_type=dst_type,
        dst_id=dst_id,
        weight=weight,
        evidence=evidence or {},
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["src_type", "src_id", "relation", "dst_type", "dst_id"],
        set_={"weight": EdgeRow.weight + weight},
    )
    db.execute(stmt)


def persist(
    db: Session,
    space: SpaceRow,
    blocks: list[BlockObj],
    speakers: dict[str, SpeakerExtract],
    topics: dict[str, TopicExtract],
    per_block_topics: dict[int, list[str]],
    claims: list[ClaimExtract],
    narratives: list[NarrativeExtract],
    objections: list[ObjectionExtract],
    quotes: list[QuoteExtract],
    block_scores: list[BlockScore],
    speaker_scores: list[SpeakerScore],
) -> None:
    score_by_seq = {bs.seq: bs for bs in block_scores}
    block_id_by_seq: dict[int, str] = {}
    speaker_id_by_handle: dict[str, str] = {}

    # ---- speakers (upsert + roll stats) -------------------------------------
    speaker_score_by_handle = {ss.handle: ss for ss in speaker_scores}
    for handle, sp in speakers.items():
        existing = db.scalar(select(SpeakerRow).where(SpeakerRow.handle == handle))
        ss = speaker_score_by_handle.get(handle)
        if existing is None:
            row = SpeakerRow(
                id=sp.id,
                handle=handle,
                display_name=sp.display_name,
                aliases=sp.aliases,
                total_appearances=1,
                avg_signal_score=ss.avg_signal_score if ss else 0.0,
                avg_novelty=ss.avg_novelty if ss else 0.0,
                avg_truth_risk=ss.avg_truth_risk if ss else 0.0,
                avg_conviction=ss.avg_conviction if ss else 0.0,
                avg_influence=ss.avg_influence if ss else 0.0,
                signal_to_noise=ss.signal_to_noise if ss else 0.0,
            )
            db.add(row)
            speaker_id_by_handle[handle] = sp.id
        else:
            n = existing.total_appearances
            n2 = n + 1

            def roll(prev: float, new: float) -> float:
                return round((prev * n + new) / n2, 4)

            if ss:
                existing.avg_signal_score = roll(existing.avg_signal_score, ss.avg_signal_score)
                existing.avg_novelty = roll(existing.avg_novelty, ss.avg_novelty)
                existing.avg_truth_risk = roll(existing.avg_truth_risk, ss.avg_truth_risk)
                existing.avg_conviction = roll(existing.avg_conviction, ss.avg_conviction)
                existing.avg_influence = roll(existing.avg_influence, ss.avg_influence)
                existing.signal_to_noise = roll(existing.signal_to_noise, ss.signal_to_noise)
            existing.total_appearances = n2
            for alias in sp.aliases:
                if alias and alias not in (existing.aliases or []):
                    existing.aliases = (existing.aliases or []) + [alias]
            speaker_id_by_handle[handle] = existing.id

    db.flush()

    # ---- topics -------------------------------------------------------------
    topic_id_by_canonical: dict[str, str] = {}
    for canonical, t in topics.items():
        existing = db.scalar(select(TopicRow).where(TopicRow.canonical_name == canonical))
        if existing is None:
            row = TopicRow(
                id=t.id,
                canonical_name=canonical,
                emergence_score=round(min(1.0, t.score / 5.0), 3),
                recurrence_score=0.0,
            )
            db.add(row)
            topic_id_by_canonical[canonical] = t.id
        else:
            existing.recurrence_score = round(min(1.0, existing.recurrence_score + 0.1), 3)
            topic_id_by_canonical[canonical] = existing.id
    db.flush()

    # ---- blocks -------------------------------------------------------------
    for b in blocks:
        bs = score_by_seq[b.seq]
        block_id = f"bl_{space.id}_{b.seq:04d}"
        block_id_by_seq[b.seq] = block_id
        topic_terms = per_block_topics.get(b.seq, [])
        topic_guess = topic_terms[0] if topic_terms else None
        summary = b.raw_text[:240] + ("…" if len(b.raw_text) > 240 else "")
        speaker_id = speaker_id_by_handle.get(b.speaker_handle)
        db.add(
            BlockRow(
                id=block_id,
                space_id=space.id,
                speaker_id=speaker_id,
                seq=b.seq,
                start_time=b.start_seconds,
                end_time=b.end_seconds,
                raw_text=b.raw_text,
                cleaned_text=b.raw_text,
                topic_guess=topic_guess,
                summary=summary,
                transcript_quality=bs.transcript_quality,
                signal_density=bs.signal_density,
                novelty=bs.novelty,
                disagreement_richness=bs.disagreement_richness,
                actionability=bs.actionability,
                truth_risk=bs.truth_risk,
                quote_quality=bs.quote_quality,
                signal_score=bs.signal_score,
                grade=bs.grade,
                score_explain=bs.explain,
            )
        )
    db.flush()

    # ---- claims -------------------------------------------------------------
    claim_id_map: dict[str, str] = {}
    for c in claims:
        existing = db.get(ClaimRow, c.id)
        if existing is None:
            db.add(
                ClaimRow(
                    id=c.id,
                    text=c.text,
                    normalized_text=c.normalized_text,
                    claim_type=c.claim_type,
                    truth_risk=c.truth_risk,
                    novelty=c.novelty,
                    confidence=c.confidence,
                    recurrence_count=1,
                )
            )
        else:
            existing.recurrence_count += 1
            existing.last_seen_at = datetime.utcnow()
            # repeated claims become less novel.
            existing.novelty = round(max(0.0, existing.novelty * 0.85), 3)
        claim_id_map[c.id] = c.id
    db.flush()

    # ---- narratives ---------------------------------------------------------
    narrative_id_map: dict[str, str] = {}
    for n in narratives:
        existing = db.get(NarrativeRow, n.id)
        if existing is None:
            db.add(
                NarrativeRow(
                    id=n.id,
                    label=n.label,
                    description=None,
                    recurrence_count=1,
                    controversy_score=n.controversy_score,
                    momentum_score=n.momentum_score,
                )
            )
        else:
            existing.recurrence_count += 1
            existing.controversy_score = round(max(existing.controversy_score, n.controversy_score), 3)
            existing.momentum_score = round(min(1.0, existing.momentum_score + 0.1), 3)
        narrative_id_map[n.id] = n.id
    db.flush()

    # ---- quotes -------------------------------------------------------------
    # Quote extract IDs are seeded from (block_seq, sentence) and so collide
    # across Spaces; rewrite them with the block_id prefix for global uniqueness.
    for q in quotes:
        block_id = block_id_by_seq.get(q.block_seq)
        if not block_id:
            continue
        qid = f"{q.id}_{block_id[-8:]}"
        db.add(
            QuoteRow(
                id=qid,
                block_id=block_id,
                speaker_id=speaker_id_by_handle.get(q.speaker_handle),
                text=q.text,
                quote_score=q.quote_score,
                tags=q.tags,
            )
        )
    db.flush()

    # ---- edges --------------------------------------------------------------
    for handle, sp in speakers.items():
        sid = speaker_id_by_handle[handle]
        _upsert_edge(db, "speaker", sid, "spoke_in", "space", space.id)
        for seq in sp.block_seqs:
            bid = block_id_by_seq.get(seq)
            if bid:
                _upsert_edge(db, "speaker", sid, "appeared_in", "block", bid)

    for canonical, t in topics.items():
        tid = topic_id_by_canonical[canonical]
        _upsert_edge(db, "space", space.id, "covered", "topic", tid, weight=round(t.score, 3))
        for seq in t.block_seqs:
            bid = block_id_by_seq.get(seq)
            if not bid:
                continue
            block_speaker_handle = next((b.speaker_handle for b in blocks if b.seq == seq), None)
            if block_speaker_handle:
                sid = speaker_id_by_handle[block_speaker_handle]
                _upsert_edge(db, "speaker", sid, "discussed", "topic", tid)

    for c in claims:
        sid = speaker_id_by_handle.get(c.speaker_handle)
        bid = block_id_by_seq.get(c.block_seq)
        if sid:
            _upsert_edge(db, "speaker", sid, "made", "claim", c.id, evidence={"text": c.text[:200]})
        if bid:
            _upsert_edge(db, "claim", c.id, "appeared_in", "block", bid)
        _upsert_edge(db, "claim", c.id, "appeared_in", "space", space.id)
        # claim -> dominant topic for the block
        block_topic_terms = per_block_topics.get(c.block_seq, [])
        if block_topic_terms:
            tid = topic_id_by_canonical.get(block_topic_terms[0])
            if tid:
                _upsert_edge(db, "claim", c.id, "belongs_to", "topic", tid)

    for n in narratives:
        for cid in n.claim_ids:
            _upsert_edge(db, "narrative", n.id, "includes", "claim", cid)
        # speakers pushing the narrative = speakers who made any of its claims
        pushers = {c.speaker_handle for c in claims if c.id in n.claim_ids}
        for handle in pushers:
            sid = speaker_id_by_handle.get(handle)
            if sid:
                _upsert_edge(db, "speaker", sid, "pushes", "narrative", n.id)

    for o in objections:
        if o.target_speaker_handle:
            src = speaker_id_by_handle.get(o.speaker_handle)
            dst = speaker_id_by_handle.get(o.target_speaker_handle)
            if src and dst and src != dst:
                _upsert_edge(db, "speaker", src, "challenged", "speaker", dst, evidence={"text": o.text[:200]})

    _upsert_edge(db, "space", space.id, "contains", "space", space.id, weight=0.0)  # self-anchor
    for seq, bid in block_id_by_seq.items():
        _upsert_edge(db, "space", space.id, "contains", "block", bid)

    # ---- ledger -------------------------------------------------------------
    ledger_payload = {
        "space_id": space.id,
        "blocks": len(blocks),
        "speakers": len(speakers),
        "topics": len(topics),
        "claims": len(claims),
        "narratives": len(narratives),
        "quotes": len(quotes),
    }
    db.add(
        LedgerEntry(
            space_id=space.id,
            stage="ingest_complete",
            payload_hash=_hash_payload(ledger_payload),
            meta=ledger_payload,
        )
    )
    db.flush()
