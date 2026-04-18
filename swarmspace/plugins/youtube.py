"""Adapter: YouTube video.

For deployment, expect either:
  - a local transcript file at <sample_dir>/<video_id>.txt (+ optional .json sidecar), OR
  - the upstream caller to have run yt-dlp + whisper.cpp and written one.

Recognises:
    https://youtu.be/<id>
    https://www.youtube.com/watch?v=<id>
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ..config import settings
from .base import SourceArtifact, hostname, register


def _video_id(url: str) -> str:
    p = urlparse(url)
    if hostname(url) == "youtu.be":
        return p.path.strip("/")
    if "v" in parse_qs(p.query):
        return parse_qs(p.query)["v"][0]
    return p.path.strip("/")


@register
class YouTubeAdapter:
    name = "youtube"
    platform = "youtube"
    version = "0.1.0"

    def can_handle(self, ref: str) -> bool:
        if not ref.startswith(("http://", "https://")):
            return False
        host = hostname(ref)
        return host in {"youtu.be", "youtube.com", "www.youtube.com", "m.youtube.com"}

    def fetch(self, ref: str, **kwargs) -> SourceArtifact:
        vid = _video_id(ref)
        local_dir = Path(kwargs.get("local_dir", settings.sample_dir))
        txt = local_dir / f"{vid}.txt"

        if txt.exists():
            from .generic_text import GenericTextAdapter

            artifact = GenericTextAdapter().fetch(str(txt))
            artifact.platform = self.platform
            artifact.source_url = ref
            return artifact

        return SourceArtifact(
            title=f"YouTube video {vid}",
            platform=self.platform,
            source_url=ref,
            description=f"Pending local transcript at {local_dir}/{vid}.txt "
                        "(produce with yt-dlp + whisper.cpp).",
            raw_meta={"video_id": vid, "needs_capture": True},
        )
