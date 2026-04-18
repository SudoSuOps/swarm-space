"""HTML views — Jinja templates."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_session
from ..edge.queue import EdgeQueue
from ..mcp.tools import TOOLS as MCP_TOOLS
from ..models.tables import Block, Claim, Edge, Space, Speaker, Topic
from ..plugins import registry as plugin_registry
from ..skills import registry as skill_registry
from ..skills.space_signal_memo import build_memo

router = APIRouter()
templates = Jinja2Templates(directory=str(settings.template_dir))


def _grade_color(grade: str) -> str:
    return {
        "genesis": "#7CFFB2",
        "honey": "#FFC857",
        "cluster": "#9CC1FF",
        "cell": "#9AA0A6",
        "propolis": "#5B5B5B",
    }.get(grade, "#9AA0A6")


templates.env.filters["grade_color"] = _grade_color


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_session)) -> HTMLResponse:
    spaces = list(db.scalars(select(Space).order_by(Space.created_at.desc()).limit(20)))
    speakers = list(db.scalars(select(Speaker).order_by(Speaker.avg_signal_score.desc()).limit(10)))
    topics = list(db.scalars(select(Topic).order_by(Topic.recurrence_score.desc()).limit(10)))
    claims = list(db.scalars(select(Claim).order_by(Claim.last_seen_at.desc()).limit(10)))
    total_blocks = db.scalar(select(func.count(Block.id))) or 0
    honey = db.scalar(select(func.count(Block.id)).where(Block.grade.in_(["genesis", "honey"]))) or 0
    propolis = db.scalar(select(func.count(Block.id)).where(Block.grade == "propolis")) or 0

    block_counts = {
        s.id: db.scalar(select(func.count(Block.id)).where(Block.space_id == s.id)) or 0
        for s in spaces
    }

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "spaces": spaces,
            "block_counts": block_counts,
            "speakers": speakers,
            "topics": topics,
            "claims": claims,
            "total_blocks": total_blocks,
            "honey": honey,
            "propolis": propolis,
            "honey_ratio": round(honey / total_blocks, 3) if total_blocks else 0.0,
        },
    )


@router.get("/spaces/{space_id}", response_class=HTMLResponse)
def space_detail_view(space_id: str, request: Request, db: Session = Depends(get_session)) -> HTMLResponse:
    space = db.get(Space, space_id)
    if not space:
        raise HTTPException(404, "space not found")
    blocks = list(db.scalars(select(Block).where(Block.space_id == space_id).order_by(Block.seq)))
    speaker_ids = {b.speaker_id for b in blocks if b.speaker_id}
    speakers = {s.id: s for s in db.scalars(select(Speaker).where(Speaker.id.in_(speaker_ids)))}
    return templates.TemplateResponse(
        "space_detail.html",
        {"request": request, "space": space, "blocks": blocks, "speakers": speakers},
    )


@router.get("/graph", response_class=HTMLResponse)
def graph_view(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("graph.html", {"request": request})


@router.get("/speakers/{speaker_id}", response_class=HTMLResponse)
def speaker_view(speaker_id: str, request: Request, db: Session = Depends(get_session)) -> HTMLResponse:
    s = db.get(Speaker, speaker_id)
    if not s:
        raise HTTPException(404, "speaker not found")
    blocks = list(
        db.scalars(select(Block).where(Block.speaker_id == speaker_id).order_by(Block.signal_score.desc()))
    )
    return templates.TemplateResponse(
        "speaker.html",
        {"request": request, "speaker": s, "blocks": blocks},
    )


@router.get("/export", response_class=HTMLResponse)
def export_view(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("export.html", {"request": request})


@router.get("/topics/{topic_id}", response_class=HTMLResponse)
def topic_detail_view(topic_id: str, request: Request, db: Session = Depends(get_session)) -> HTMLResponse:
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
    blocks.sort(key=lambda b: -(b.signal_score or 0.0))
    return templates.TemplateResponse(
        "topic.html",
        {"request": request, "topic": topic, "blocks": blocks, "speakers": speakers},
    )


@router.get("/spaces/{space_id}/memo", response_class=HTMLResponse)
def space_memo_view(space_id: str, request: Request, db: Session = Depends(get_session)) -> HTMLResponse:
    space = db.get(Space, space_id)
    if not space:
        raise HTTPException(404, "space not found")
    memo_md = build_memo(db, space_id)
    return templates.TemplateResponse(
        "memo.html",
        {"request": request, "space": space, "memo_md": memo_md},
    )


@router.get("/edge", response_class=HTMLResponse)
def edge_view(request: Request) -> HTMLResponse:
    q = EdgeQueue(settings.edge_queue_root)
    return templates.TemplateResponse(
        "edge.html",
        {
            "request": request,
            "queue_root": str(q.root),
            "stats": q.stats(),
            "recent_sent": list(q.iter_recent("sent", 10)),
            "recent_failed": list(q.iter_recent("failed", 10)),
        },
    )


@router.get("/mcp", response_class=HTMLResponse)
def mcp_view(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        "mcp.html",
        {
            "request": request,
            "skills": skill_registry.list(),
            "plugins": plugin_registry.list(),
            "tools": [{"name": t["name"], "description": t["description"]} for t in MCP_TOOLS],
        },
    )
