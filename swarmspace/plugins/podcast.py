"""Adapter: podcast / local audio file.

Recognises:
    /path/to/episode.mp3 / .wav / .m4a / .ogg / .flac
    *.rss feeds (resolved by an upstream fetcher; this adapter just normalises the local file)

If a transcript sibling file exists (`<stem>.txt`), it is used directly.
Otherwise the artifact carries `audio_path` and the `space_transcribe` skill
must call out to whisper / faster-whisper.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .base import SourceArtifact, register


AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}


@register
class PodcastAdapter:
    name = "podcast"
    platform = "podcast"
    version = "0.1.0"

    def can_handle(self, ref: str) -> bool:
        if ref.startswith("file://"):
            ref = ref[len("file://"):]
        p = Path(ref)
        return p.exists() and p.suffix.lower() in AUDIO_EXTS

    def fetch(self, ref: str, **kwargs) -> SourceArtifact:
        if ref.startswith("file://"):
            ref = ref[len("file://"):]
        path = Path(ref)
        sib_txt = path.with_suffix(".txt")
        transcript = sib_txt.read_text() if sib_txt.exists() else None
        return SourceArtifact(
            title=path.stem.replace("_", " "),
            platform=self.platform,
            transcript=transcript,
            audio_path=None if transcript else str(path),
            recorded_at=datetime.fromtimestamp(path.stat().st_mtime),
            raw_meta={"local_path": str(path), "size_bytes": path.stat().st_size},
        )
