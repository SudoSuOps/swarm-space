"""SwarmSpace MCP tool definitions + handlers.

Each entry is a tool the MCP server advertises via `tools/list` and dispatches
via `tools/call`. Handlers receive a fresh DB session and the validated
arguments dict, and return a JSON-serialisable result.
"""

from __future__ import annotations

from typing import Any, Callable

from sqlalchemy import func, or_, select

from ..db import SessionLocal
from ..models.tables import (
    Block,
    Claim,
    Edge,
    LedgerEntry,
    Narrative,
    Quote,
    Space,
    Speaker,
    Topic,
)
from ..pipeline.export import export_jsonl
from ..skills.space_signal_memo import build_memo


def _with_session(handler: Callable[[Any, dict], Any]) -> Callable[[dict], Any]:
    def wrapped(args: dict) -> Any:
        db = SessionLocal()
        try:
            return handler(db, args or {})
        finally:
            db.close()
    return wrapped


# ---- handlers ----------------------------------------------------------------

def _list_spaces(db, args):
    limit = int(args.get("limit", 20))
    rows = list(db.scalars(select(Space).order_by(Space.created_at.desc()).limit(limit)))
    return [
        {
            "id": s.id,
            "title": s.title,
            "platform": s.platform,
            "host": s.host,
            "recorded_at": s.recorded_at.isoformat() if s.recorded_at else None,
            "tags": s.tags or [],
            "block_count": db.scalar(select(func.count(Block.id)).where(Block.space_id == s.id)) or 0,
        }
        for s in rows
    ]


def _get_space(db, args):
    sid = args["space_id"]
    s = db.get(Space, sid)
    if not s:
        return {"error": "not_found"}
    blocks = list(db.scalars(select(Block).where(Block.space_id == sid).order_by(Block.seq)))
    speaker_ids = {b.speaker_id for b in blocks if b.speaker_id}
    speakers = {sp.id: sp for sp in db.scalars(select(Speaker).where(Speaker.id.in_(speaker_ids)))}
    return {
        "id": s.id,
        "title": s.title,
        "host": s.host,
        "platform": s.platform,
        "recorded_at": s.recorded_at.isoformat() if s.recorded_at else None,
        "tags": s.tags or [],
        "blocks": len(blocks),
        "honey_blocks": sum(1 for b in blocks if b.grade in {"genesis", "honey"}),
        "speakers": [
            {"id": sp.id, "handle": sp.handle, "avg_signal_score": sp.avg_signal_score}
            for sp in speakers.values()
        ],
    }


def _get_block(db, args):
    bid = args["block_id"]
    b = db.get(Block, bid)
    if not b:
        return {"error": "not_found"}
    sp = db.get(Speaker, b.speaker_id) if b.speaker_id else None
    return {
        "id": b.id,
        "space_id": b.space_id,
        "seq": b.seq,
        "speaker": {"id": sp.id, "handle": sp.handle} if sp else None,
        "text": b.cleaned_text,
        "topic": b.topic_guess,
        "summary": b.summary,
        "grade": b.grade,
        "scores": {
            "signal": b.signal_score, "novelty": b.novelty,
            "truth_risk": b.truth_risk, "actionability": b.actionability,
            "disagreement_richness": b.disagreement_richness,
            "quote_quality": b.quote_quality,
            "transcript_quality": b.transcript_quality,
            "signal_density": b.signal_density,
        },
        "explain": b.score_explain or {},
    }


def _search_speakers(db, args):
    q = (args.get("query") or "").strip().lower()
    limit = int(args.get("limit", 10))
    stmt = select(Speaker)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Speaker.handle.ilike(like), Speaker.display_name.ilike(like)))
    stmt = stmt.order_by(Speaker.avg_signal_score.desc()).limit(limit)
    return [
        {
            "id": s.id, "handle": s.handle, "display_name": s.display_name,
            "appearances": s.total_appearances,
            "avg_signal_score": s.avg_signal_score,
            "avg_truth_risk": s.avg_truth_risk,
            "avg_influence": s.avg_influence,
            "signal_to_noise": s.signal_to_noise,
        }
        for s in db.scalars(stmt)
    ]


def _search_topics(db, args):
    q = (args.get("query") or "").strip().lower()
    limit = int(args.get("limit", 10))
    stmt = select(Topic)
    if q:
        stmt = stmt.where(Topic.canonical_name.ilike(f"%{q}%"))
    stmt = stmt.order_by(Topic.recurrence_score.desc()).limit(limit)
    return [
        {"id": t.id, "name": t.canonical_name,
         "emergence_score": t.emergence_score, "recurrence_score": t.recurrence_score}
        for t in db.scalars(stmt)
    ]


def _search_claims(db, args):
    q = (args.get("query") or "").strip().lower()
    max_truth_risk = float(args.get("max_truth_risk", 1.0))
    min_recurrence = int(args.get("min_recurrence", 1))
    limit = int(args.get("limit", 20))
    stmt = select(Claim).where(
        Claim.truth_risk <= max_truth_risk,
        Claim.recurrence_count >= min_recurrence,
    )
    if q:
        stmt = stmt.where(Claim.normalized_text.ilike(f"%{q}%"))
    stmt = stmt.order_by(Claim.recurrence_count.desc(), Claim.last_seen_at.desc()).limit(limit)
    return [
        {
            "id": c.id, "text": c.text, "type": c.claim_type,
            "truth_risk": c.truth_risk, "novelty": c.novelty,
            "confidence": c.confidence, "recurrence_count": c.recurrence_count,
        }
        for c in db.scalars(stmt)
    ]


def _get_speaker_profile(db, args):
    sid = args["speaker_id"]
    s = db.get(Speaker, sid)
    if not s:
        return {"error": "not_found"}
    recent_blocks = list(
        db.scalars(
            select(Block).where(Block.speaker_id == sid).order_by(Block.signal_score.desc()).limit(5)
        )
    )
    return {
        "id": s.id, "handle": s.handle, "display_name": s.display_name,
        "appearances": s.total_appearances,
        "rolling": {
            "avg_signal_score": s.avg_signal_score,
            "avg_novelty": s.avg_novelty,
            "avg_truth_risk": s.avg_truth_risk,
            "avg_conviction": s.avg_conviction,
            "avg_influence": s.avg_influence,
            "signal_to_noise": s.signal_to_noise,
        },
        "notes": s.notes,
        "top_blocks": [
            {"id": b.id, "space_id": b.space_id, "grade": b.grade,
             "signal": b.signal_score, "summary": b.summary}
            for b in recent_blocks
        ],
    }


def _get_narrative_profile(db, args):
    nid = args["narrative_id"]
    n = db.get(Narrative, nid)
    if not n:
        return {"error": "not_found"}
    claim_ids = [
        e.dst_id for e in db.scalars(
            select(Edge).where(
                Edge.relation == "includes", Edge.src_type == "narrative", Edge.src_id == nid
            )
        )
    ]
    claims = list(db.scalars(select(Claim).where(Claim.id.in_(claim_ids))))
    pushers = [
        e.src_id for e in db.scalars(
            select(Edge).where(
                Edge.relation == "pushes", Edge.dst_type == "narrative", Edge.dst_id == nid
            )
        )
    ]
    return {
        "id": n.id, "label": n.label,
        "controversy_score": n.controversy_score, "momentum_score": n.momentum_score,
        "recurrence_count": n.recurrence_count,
        "claim_count": len(claims),
        "sample_claims": [{"id": c.id, "text": c.text} for c in claims[:8]],
        "pushed_by_speaker_ids": pushers[:10],
    }


def _get_high_signal_blocks(db, args):
    min_signal = float(args.get("min_signal", 0.7))
    limit = int(args.get("limit", 20))
    space_id = args.get("space_id")
    stmt = select(Block).where(Block.signal_score >= min_signal)
    if space_id:
        stmt = stmt.where(Block.space_id == space_id)
    stmt = stmt.order_by(Block.signal_score.desc()).limit(limit)
    out = []
    for b in db.scalars(stmt):
        sp = db.get(Speaker, b.speaker_id) if b.speaker_id else None
        out.append({
            "id": b.id, "space_id": b.space_id,
            "speaker": sp.handle if sp else None,
            "grade": b.grade, "signal": b.signal_score,
            "summary": b.summary,
        })
    return out


def _export_dataset(db, args):
    path, n = export_jsonl(
        db,
        mode=args["mode"],
        grades=args.get("grades", ["genesis", "honey"]),
        min_signal=args.get("min_signal", 0.0),
        max_truth_risk=args.get("max_truth_risk", 1.0),
        space_ids=args.get("space_ids"),
        speaker_ids=args.get("speaker_ids"),
        topic_ids=args.get("topic_ids"),
        limit=args.get("limit"),
    )
    return {"mode": args["mode"], "rows": n, "path": str(path)}


def _query_graph_neighbors(db, args):
    node_type = args["node_type"]
    node_id = args["node_id"]
    limit = int(args.get("limit", 25))
    out_edges = list(db.scalars(
        select(Edge).where(Edge.src_type == node_type, Edge.src_id == node_id).limit(limit)
    ))
    in_edges = list(db.scalars(
        select(Edge).where(Edge.dst_type == node_type, Edge.dst_id == node_id).limit(limit)
    ))
    return {
        "outgoing": [
            {"relation": e.relation, "dst_type": e.dst_type, "dst_id": e.dst_id, "weight": e.weight}
            for e in out_edges
        ],
        "incoming": [
            {"relation": e.relation, "src_type": e.src_type, "src_id": e.src_id, "weight": e.weight}
            for e in in_edges
        ],
    }


def _get_evidence_span(db, args):
    """Return the raw block text surrounding a claim or quote for citation."""
    claim_id = args.get("claim_id")
    quote_id = args.get("quote_id")
    block_ids: set[str] = set()
    if claim_id:
        block_ids.update(
            e.dst_id for e in db.scalars(
                select(Edge).where(
                    Edge.relation == "appeared_in",
                    Edge.src_type == "claim", Edge.src_id == claim_id,
                    Edge.dst_type == "block",
                )
            )
        )
    if quote_id:
        q = db.get(Quote, quote_id)
        if q:
            block_ids.add(q.block_id)
    if not block_ids:
        return {"error": "no_evidence_blocks_found"}
    blocks = list(db.scalars(select(Block).where(Block.id.in_(block_ids))))
    return [
        {"block_id": b.id, "space_id": b.space_id, "speaker_id": b.speaker_id,
         "text": b.cleaned_text, "start_time": b.start_time, "grade": b.grade}
        for b in blocks
    ]


def _get_source_receipt(db, args):
    sid = args["space_id"]
    entries = list(db.scalars(
        select(LedgerEntry).where(LedgerEntry.space_id == sid).order_by(LedgerEntry.created_at)
    ))
    return [
        {"stage": e.stage, "payload_hash": e.payload_hash,
         "meta": e.meta, "created_at": e.created_at.isoformat()}
        for e in entries
    ]


def _signal_memo(db, args):
    return {"space_id": args["space_id"], "memo_markdown": build_memo(db, args["space_id"])}


# ---- tool registry -----------------------------------------------------------

TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_spaces",
        "description": "List recently ingested Spaces (X Spaces, YouTube, podcasts, etc).",
        "input_schema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 20}},
        },
        "handler": _with_session(_list_spaces),
    },
    {
        "name": "get_space",
        "description": "Get a single Space summary with block + speaker counts.",
        "input_schema": {
            "type": "object",
            "properties": {"space_id": {"type": "string"}},
            "required": ["space_id"],
        },
        "handler": _with_session(_get_space),
    },
    {
        "name": "get_block",
        "description": "Get a single transcript block with all scores + explain dict.",
        "input_schema": {
            "type": "object",
            "properties": {"block_id": {"type": "string"}},
            "required": ["block_id"],
        },
        "handler": _with_session(_get_block),
    },
    {
        "name": "search_speakers",
        "description": "Search recurring public-square voices by handle / display name.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 10}},
        },
        "handler": _with_session(_search_speakers),
    },
    {
        "name": "search_topics",
        "description": "Search canonicalised topics across all ingested Spaces.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 10}},
        },
        "handler": _with_session(_search_topics),
    },
    {
        "name": "search_claims",
        "description": "Search claims; filter by truth-risk and recurrence across episodes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_truth_risk": {"type": "number", "default": 1.0},
                "min_recurrence": {"type": "integer", "default": 1},
                "limit": {"type": "integer", "default": 20},
            },
        },
        "handler": _with_session(_search_claims),
    },
    {
        "name": "get_speaker_profile",
        "description": "Full profile of a recurring speaker incl. rolling stats + top blocks.",
        "input_schema": {
            "type": "object",
            "properties": {"speaker_id": {"type": "string"}},
            "required": ["speaker_id"],
        },
        "handler": _with_session(_get_speaker_profile),
    },
    {
        "name": "get_narrative_profile",
        "description": "Narrative cluster details: included claims, momentum, controversy, pushers.",
        "input_schema": {
            "type": "object",
            "properties": {"narrative_id": {"type": "string"}},
            "required": ["narrative_id"],
        },
        "handler": _with_session(_get_narrative_profile),
    },
    {
        "name": "get_high_signal_blocks",
        "description": "Return top-signal blocks, optionally scoped to a single Space.",
        "input_schema": {
            "type": "object",
            "properties": {
                "min_signal": {"type": "number", "default": 0.7},
                "limit": {"type": "integer", "default": 20},
                "space_id": {"type": "string"},
            },
        },
        "handler": _with_session(_get_high_signal_blocks),
    },
    {
        "name": "export_dataset",
        "description": "Export a JSONL dataset from filtered graph signal (qa / claim_class / objection_response / narrative_fact / stance / speaker_profile / market_memo).",
        "input_schema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string"},
                "grades": {"type": "array", "items": {"type": "string"}},
                "min_signal": {"type": "number", "default": 0.0},
                "max_truth_risk": {"type": "number", "default": 1.0},
                "space_ids": {"type": "array", "items": {"type": "string"}},
                "limit": {"type": "integer"},
            },
            "required": ["mode"],
        },
        "handler": _with_session(_export_dataset),
    },
    {
        "name": "query_graph_neighbors",
        "description": "List outgoing + incoming edges for any node (speaker/topic/claim/narrative/space/block).",
        "input_schema": {
            "type": "object",
            "properties": {
                "node_type": {"type": "string"},
                "node_id": {"type": "string"},
                "limit": {"type": "integer", "default": 25},
            },
            "required": ["node_type", "node_id"],
        },
        "handler": _with_session(_query_graph_neighbors),
    },
    {
        "name": "get_evidence_span",
        "description": "Resolve a claim_id or quote_id back to the raw block text(s) for citation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "claim_id": {"type": "string"},
                "quote_id": {"type": "string"},
            },
        },
        "handler": _with_session(_get_evidence_span),
    },
    {
        "name": "get_source_receipt",
        "description": "Provenance ledger entries for a Space (capture hash, stage receipts).",
        "input_schema": {
            "type": "object",
            "properties": {"space_id": {"type": "string"}},
            "required": ["space_id"],
        },
        "handler": _with_session(_get_source_receipt),
    },
    {
        "name": "signal_memo",
        "description": "Generate a deterministic markdown analyst memo for a single Space.",
        "input_schema": {
            "type": "object",
            "properties": {"space_id": {"type": "string"}},
            "required": ["space_id"],
        },
        "handler": _with_session(_signal_memo),
    },
]


def tool_index() -> dict[str, dict]:
    return {t["name"]: t for t in TOOLS}
