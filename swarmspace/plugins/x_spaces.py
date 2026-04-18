"""Adapter: X Spaces.

Detects refs of the form:
    https://x.com/i/spaces/<id>
    https://twitter.com/i/spaces/<id>

X does not give recorded Spaces audio via a public API. The expected
deployment pattern is: the edge recorder bee captures the audio + posts
metadata to a sidecar file `<spaces_id>.json` next to a transcript file.
This adapter resolves that local pair into a SourceArtifact.

If only a URL is given (no local files), it emits a stub SourceArtifact and
flags `needs_capture=True` so the edge runner can pick it up.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ..config import settings
from .base import SourceArtifact, hostname, register


def _spaces_id(url: str) -> str:
    return url.rstrip("/").split("/")[-1]


@register
class XSpacesAdapter:
    name = "x_spaces"
    platform = "x"
    version = "0.1.0"

    def can_handle(self, ref: str) -> bool:
        if not ref.startswith(("http://", "https://")):
            return False
        host = hostname(ref)
        return host in {"x.com", "twitter.com"} and "/i/spaces/" in ref

    def fetch(self, ref: str, **kwargs) -> SourceArtifact:
        sid = _spaces_id(ref)
        local_dir = Path(kwargs.get("local_dir", settings.sample_dir))
        txt = local_dir / f"{sid}.txt"
        meta = local_dir / f"{sid}.json"

        if txt.exists():
            from .generic_text import GenericTextAdapter

            artifact = GenericTextAdapter().fetch(str(txt))
            artifact.platform = self.platform
            artifact.source_url = ref
            return artifact

        return SourceArtifact(
            title=f"X Space {sid}",
            platform=self.platform,
            source_url=ref,
            description="Pending edge capture — drop transcript at "
                        f"{local_dir}/{sid}.txt (and optional {sid}.json sidecar).",
            raw_meta={"spaces_id": sid, "needs_capture": True},
            recorded_at=datetime.utcnow(),
        )
