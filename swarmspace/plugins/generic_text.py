"""Adapter: generic text / local transcript file.

Reference forms:
    /path/to/transcript.txt
    /path/to/transcript.json   (uses sample_space.json sidecar conventions)
    file:///path/to/transcript.txt
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .base import SourceArtifact, register


@register
class GenericTextAdapter:
    name = "generic_text"
    platform = "text"
    version = "0.1.0"

    def can_handle(self, ref: str) -> bool:
        if ref.startswith("file://"):
            return True
        p = Path(ref)
        return p.exists() and p.suffix.lower() in {".txt", ".md", ".json"}

    def fetch(self, ref: str, **kwargs) -> SourceArtifact:
        if ref.startswith("file://"):
            ref = ref[len("file://"):]
        path = Path(ref)

        sidecar = path.with_suffix(".json") if path.suffix.lower() != ".json" else path
        meta = {}
        if sidecar.exists() and sidecar != path:
            try:
                meta = json.loads(sidecar.read_text())
            except json.JSONDecodeError:
                meta = {}

        if path.suffix.lower() == ".json":
            data = json.loads(path.read_text())
            transcript = data.get("transcript") or ""
            meta = {k: v for k, v in data.items() if k != "transcript"}
        else:
            transcript = path.read_text()

        recorded_at = meta.get("recorded_at")
        if isinstance(recorded_at, str):
            try:
                recorded_at = datetime.fromisoformat(recorded_at)
            except ValueError:
                recorded_at = None

        return SourceArtifact(
            title=meta.get("title") or path.stem,
            platform=meta.get("platform", self.platform),
            transcript=transcript,
            source_url=meta.get("source_url"),
            host=meta.get("host"),
            description=meta.get("description"),
            tags=meta.get("tags", []),
            audience_listeners=meta.get("audience_listeners"),
            recorded_at=recorded_at,
            raw_meta={"local_path": str(path)},
        )
