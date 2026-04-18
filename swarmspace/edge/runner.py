"""Edge runner — Recorder Bee / Scout Bee main loop.

Pulls a job from the EdgeQueue, runs the EDGE_PROFILE_SKILLS chain, packages
the result, and POSTs it to the main node's `/api/spaces/ingest` endpoint.

Designed to be run on Jetson Nano / Orin Nano / ZimaBoard / any low-power
Ubuntu node. No GPU required for the v1 edge subset (transcribe is
pass-through unless audio is supplied; segment is pure-Python TF-IDF).

CLI:
    python -m scripts.run_edge --queue ./edge_queue --upstream http://main:8090 --once
    python -m scripts.run_edge --queue ./edge_queue --upstream http://main:8090 --interval 30
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..plugins import registry as plugin_registry
from ..skills import registry as skill_registry
from ..skills.base import SkillContext
from .profile import EDGE_PROFILE_SKILLS
from .queue import EdgeQueue, QueueItem


@dataclass
class EdgeConfig:
    queue_root: Path
    upstream_url: str          # e.g. http://main:8090
    poll_interval_s: float = 15.0
    max_retries: int = 3


def _process_one(item: QueueItem, cfg: EdgeConfig) -> dict:
    adapter = plugin_registry.for_ref(item.ref)
    artifact = adapter.fetch(item.ref)

    ctx = SkillContext(
        inputs={"artifact": artifact.as_dict()},
        state={},
        meta={"platform": artifact.platform, "source_url": artifact.source_url},
    )
    receipts = []
    for stage in EDGE_PROFILE_SKILLS:
        skill = skill_registry.get(stage)
        result = skill.run(ctx)
        receipts.append({"skill": stage, **result.receipts})
        if not result.ok:
            raise RuntimeError(f"edge stage {stage} failed: {result.errors}")
        ctx.inputs.update(result.outputs)

    # Persist the edge receipts next to the job for debuggability.
    (item.payload_dir / "edge_receipts.json").write_text(json.dumps(receipts, indent=2))
    package_path = item.payload_dir / "package.json"
    package = {
        "title": artifact.title,
        "platform": artifact.platform,
        "source_url": artifact.source_url,
        "host": artifact.host,
        "description": artifact.description,
        "tags": artifact.tags,
        "audience_listeners": artifact.audience_listeners,
        "recorded_at": (artifact.recorded_at.isoformat() if artifact.recorded_at else None),
        "transcript": ctx.inputs.get("transcript"),
    }
    package_path.write_text(json.dumps(package, indent=2))

    return _post_upstream(cfg.upstream_url, package)


def _post_upstream(upstream_url: str, payload: dict) -> dict:
    url = upstream_url.rstrip("/") + "/api/spaces/ingest"
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def loop_forever(cfg: EdgeConfig) -> None:
    queue = EdgeQueue(cfg.queue_root)
    while True:
        item = queue.claim_next()
        if item is None:
            time.sleep(cfg.poll_interval_s)
            continue
        try:
            response = _process_one(item, cfg)
            queue.mark_sent(item, response=response)
            print(f"[edge] sent {item.job_id} -> {response}")
        except (urllib.error.URLError, ConnectionError) as e:
            queue.mark_failed(item, error=f"upstream unreachable: {e}", retry=True)
            print(f"[edge] retry {item.job_id} (upstream offline)")
            time.sleep(cfg.poll_interval_s)
        except Exception as e:  # noqa: BLE001
            queue.mark_failed(item, error=str(e), retry=False)
            print(f"[edge] failed {item.job_id}: {e}")


def run_once(cfg: EdgeConfig) -> dict:
    queue = EdgeQueue(cfg.queue_root)
    item = queue.claim_next()
    if item is None:
        return {"status": "idle", "stats": queue.stats()}
    try:
        response = _process_one(item, cfg)
        queue.mark_sent(item, response=response)
        return {"status": "sent", "job_id": item.job_id, "response": response, "stats": queue.stats()}
    except Exception as e:  # noqa: BLE001
        queue.mark_failed(item, error=str(e), retry=False)
        return {"status": "failed", "job_id": item.job_id, "error": str(e), "stats": queue.stats()}
