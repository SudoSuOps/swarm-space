"""Adapter: X / Twitter thread (text discourse).

Recognises refs like:
    https://x.com/<handle>/status/<id>
    https://twitter.com/<handle>/status/<id>

A thread is treated as a multi-turn artifact: each post becomes a `Turn`,
indented quote-tweets become continuations. v1 expects a local snapshot file
(JSON list of {handle, ts, text}) — fetching the live thread requires the
X API, which is intentionally out of scope here.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from ..config import settings
from .base import SourceArtifact, hostname, register


@register
class XThreadAdapter:
    name = "x_thread"
    platform = "x"
    version = "0.1.0"

    def can_handle(self, ref: str) -> bool:
        if not ref.startswith(("http://", "https://")):
            return False
        return hostname(ref) in {"x.com", "twitter.com"} and "/status/" in ref

    def fetch(self, ref: str, **kwargs) -> SourceArtifact:
        thread_id = ref.rstrip("/").split("/")[-1]
        snap = Path(kwargs.get("snapshot", settings.sample_dir / f"thread_{thread_id}.json"))
        if not snap.exists():
            return SourceArtifact(
                title=f"X Thread {thread_id}",
                platform=self.platform,
                source_url=ref,
                description=f"Pending snapshot — provide {snap}.",
                raw_meta={"thread_id": thread_id, "needs_capture": True},
                recorded_at=datetime.utcnow(),
            )
        posts = json.loads(snap.read_text())
        lines = [
            f"[{p.get('ts', '00:00:00')}] @{p['handle']}: {p['text']}"
            for p in posts
        ]
        return SourceArtifact(
            title=f"X Thread by @{posts[0]['handle']}",
            platform=self.platform,
            transcript="\n".join(lines),
            source_url=ref,
            host=f"@{posts[0]['handle']}",
            recorded_at=datetime.utcnow(),
            raw_meta={"thread_id": thread_id, "post_count": len(posts)},
        )
