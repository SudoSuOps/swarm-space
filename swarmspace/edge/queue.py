"""On-disk resumable queue for the edge runner.

A queue is a directory with three subdirs:
    inbox/    refs the scout has dropped (one .ref file per source)
    pending/  artifacts mid-flight (one <id>/ directory per pending job)
    sent/     successfully synced upstream
    failed/   gave up, see error.json inside

A queue entry is filesystem-only — no Postgres, no Redis. That keeps the edge
node self-contained and offline-tolerant.
"""

from __future__ import annotations

import json
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional


@dataclass
class QueueItem:
    job_id: str
    ref: str
    payload_dir: Path  # where this item's files live
    state: str         # "inbox" | "pending" | "sent" | "failed"


class EdgeQueue:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        for sub in ("inbox", "pending", "sent", "failed"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    # ---- enqueue --------------------------------------------------------------

    def enqueue(self, ref: str, *, hint: Optional[dict] = None) -> str:
        job_id = f"job_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        path = self.root / "inbox" / f"{job_id}.ref"
        path.write_text(json.dumps({"ref": ref, "hint": hint or {}, "ts": time.time()}))
        return job_id

    # ---- iterate inbox --------------------------------------------------------

    def claim_next(self) -> Optional[QueueItem]:
        for ref_file in sorted((self.root / "inbox").glob("*.ref")):
            job_id = ref_file.stem
            data = json.loads(ref_file.read_text())
            target = self.root / "pending" / job_id
            target.mkdir(parents=True, exist_ok=True)
            (target / "ref.json").write_text(ref_file.read_text())
            ref_file.unlink()
            return QueueItem(job_id=job_id, ref=data["ref"], payload_dir=target, state="pending")
        return None

    # ---- transitions ----------------------------------------------------------

    def mark_sent(self, item: QueueItem, *, response: dict) -> None:
        (item.payload_dir / "response.json").write_text(json.dumps(response, indent=2))
        target = self.root / "sent" / item.job_id
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(item.payload_dir), str(target))

    def mark_failed(self, item: QueueItem, *, error: str, retry: bool = False) -> None:
        (item.payload_dir / "error.json").write_text(
            json.dumps({"error": error, "ts": time.time()}, indent=2)
        )
        if retry:
            ref_payload = json.loads((item.payload_dir / "ref.json").read_text())
            (self.root / "inbox" / f"{item.job_id}.ref").write_text(json.dumps(ref_payload))
            shutil.rmtree(item.payload_dir)
        else:
            target = self.root / "failed" / item.job_id
            if target.exists():
                shutil.rmtree(target)
            shutil.move(str(item.payload_dir), str(target))

    # ---- introspection --------------------------------------------------------

    def stats(self) -> dict:
        return {
            "inbox": len(list((self.root / "inbox").glob("*.ref"))),
            "pending": len([p for p in (self.root / "pending").iterdir() if p.is_dir()]),
            "sent": len([p for p in (self.root / "sent").iterdir() if p.is_dir()]),
            "failed": len([p for p in (self.root / "failed").iterdir() if p.is_dir()]),
        }

    def iter_recent(self, state: str, limit: int = 20) -> Iterator[dict]:
        sub = self.root / state
        if state == "inbox":
            for f in sorted(sub.glob("*.ref"), reverse=True)[:limit]:
                yield {"job_id": f.stem, **json.loads(f.read_text())}
        else:
            for d in sorted(sub.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
                if not d.is_dir():
                    continue
                ref = json.loads((d / "ref.json").read_text()) if (d / "ref.json").exists() else {}
                yield {"job_id": d.name, **ref}
