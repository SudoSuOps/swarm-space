"""Edge plane API — queue stats + recent items.

Surfaces the filesystem-backed EdgeQueue so the main node UI can show what
recorder/scout bees on Jetson / Orin / ZimaBoard have captured and synced.
"""

from __future__ import annotations

from fastapi import APIRouter

from ..config import settings
from ..edge.queue import EdgeQueue

router = APIRouter(prefix="/api/edge", tags=["edge"])


def _queue() -> EdgeQueue:
    return EdgeQueue(settings.edge_queue_root)


@router.get("/status")
def status() -> dict:
    q = _queue()
    return {
        "queue_root": str(q.root),
        "stats": q.stats(),
    }


@router.get("/items")
def items(state: str = "sent", limit: int = 25) -> list[dict]:
    if state not in {"inbox", "pending", "sent", "failed"}:
        return []
    return list(_queue().iter_recent(state, limit))
