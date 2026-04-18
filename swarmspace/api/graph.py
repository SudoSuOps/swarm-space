"""Graph API — returns Cytoscape-friendly nodes/edges."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models.schemas import GraphEdge, GraphNode, GraphResponse
from ..models.tables import Block, Claim, Edge, Narrative, Space, Speaker, Topic

router = APIRouter(prefix="/api/graph", tags=["graph"])


_TYPE_MODELS = {
    "speaker": Speaker,
    "topic": Topic,
    "claim": Claim,
    "narrative": Narrative,
    "space": Space,
    "block": Block,
}


def _node_label(obj) -> str:
    if isinstance(obj, Speaker):
        return obj.display_name or obj.handle
    if isinstance(obj, Topic):
        return obj.canonical_name
    if isinstance(obj, Claim):
        return obj.text[:80] + ("…" if len(obj.text) > 80 else "")
    if isinstance(obj, Narrative):
        return obj.label
    if isinstance(obj, Space):
        return obj.title
    if isinstance(obj, Block):
        return f"block #{obj.seq}"
    return str(getattr(obj, "id", "?"))


def _node_score(obj) -> float:
    if isinstance(obj, Speaker):
        return obj.avg_signal_score
    if isinstance(obj, Block):
        return obj.signal_score
    if isinstance(obj, Claim):
        return 1.0 - obj.truth_risk
    if isinstance(obj, Topic):
        return obj.recurrence_score or obj.emergence_score
    if isinstance(obj, Narrative):
        return obj.momentum_score
    return 0.5


@router.get("", response_model=GraphResponse)
def graph(
    db: Session = Depends(get_session),
    types: list[str] = Query(default=["speaker", "topic", "claim", "narrative"]),
    min_score: float = 0.0,
    max_truth_risk: float = 1.0,
    space_id: Optional[str] = None,
    limit_nodes: int = 250,
) -> GraphResponse:
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []

    selected_ids: dict[str, set[str]] = {}

    for t in types:
        Model = _TYPE_MODELS.get(t)
        if Model is None:
            continue
        rows = list(db.scalars(select(Model)))
        kept_ids: set[str] = set()
        for obj in rows:
            score = _node_score(obj)
            if score < min_score:
                continue
            if isinstance(obj, Claim) and obj.truth_risk > max_truth_risk:
                continue
            if isinstance(obj, Block) and obj.truth_risk > max_truth_risk:
                continue
            if isinstance(obj, Block) and space_id and obj.space_id != space_id:
                continue
            nodes.append(
                GraphNode(
                    id=str(obj.id),
                    type=t,
                    label=_node_label(obj),
                    score=round(float(score), 3),
                    meta={},
                )
            )
            kept_ids.add(str(obj.id))
            if len(nodes) >= limit_nodes:
                break
        selected_ids[t] = kept_ids
        if len(nodes) >= limit_nodes:
            break

    edge_rows = list(db.scalars(select(Edge)))
    for e in edge_rows:
        if e.src_type not in selected_ids or e.dst_type not in selected_ids:
            continue
        if e.src_id not in selected_ids[e.src_type] or e.dst_id not in selected_ids[e.dst_type]:
            continue
        edges.append(
            GraphEdge(
                source=str(e.src_id),
                target=str(e.dst_id),
                relation=e.relation,
                weight=round(e.weight, 3),
            )
        )

    return GraphResponse(nodes=nodes, edges=edges)
