"""Source adapter protocol + registry.

A plugin's only job: take a source-specific reference (URL or file) and emit a
normalised `SourceArtifact`. After this point the pipeline is source-agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Protocol, runtime_checkable
from urllib.parse import urlparse


@dataclass
class SourceArtifact:
    """Normalised input to `space_capture`. Every field optional except title +
    transcript-or-audio."""

    title: str
    platform: str
    transcript: Optional[str] = None
    audio_path: Optional[str] = None       # local path if present; transcribe skill handles it
    source_url: Optional[str] = None
    host: Optional[str] = None
    description: Optional[str] = None
    tags: list[str] = field(default_factory=list)
    audience_listeners: Optional[int] = None
    recorded_at: Optional[datetime] = None
    raw_meta: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        d = self.__dict__.copy()
        if isinstance(d.get("recorded_at"), datetime):
            d["recorded_at"] = d["recorded_at"].isoformat()
        return d


@runtime_checkable
class SourceAdapter(Protocol):
    name: str
    platform: str
    version: str

    def can_handle(self, ref: str) -> bool:
        """Return True if this adapter wants the given reference (URL or path)."""

    def fetch(self, ref: str, **kwargs) -> SourceArtifact:
        """Resolve the reference into a SourceArtifact."""


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: list[SourceAdapter] = []

    def register(self, adapter: SourceAdapter) -> SourceAdapter:
        self._adapters.append(adapter)
        return adapter

    def for_ref(self, ref: str) -> SourceAdapter:
        for a in self._adapters:
            if a.can_handle(ref):
                return a
        raise LookupError(f"no adapter for ref: {ref}")

    def list(self) -> list[dict]:
        return [
            {"name": a.name, "platform": a.platform, "version": a.version}
            for a in self._adapters
        ]


registry = AdapterRegistry()


def register(cls: type) -> type:
    inst = cls()
    registry.register(inst)
    return cls


def hostname(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


__all__ = [
    "SourceAdapter",
    "SourceArtifact",
    "AdapterRegistry",
    "registry",
    "register",
    "hostname",
]
