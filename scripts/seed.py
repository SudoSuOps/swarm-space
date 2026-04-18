"""Seed SwarmSpace with the sample Space — flows through the plugin + skill chain.

Demonstrates the public-square pipeline end-to-end:
    plugin (generic_text) -> SourceArtifact -> main_node.orchestrator -> graph
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from swarmspace.config import settings
from swarmspace.db import init_db, session_scope
from swarmspace.main_node.orchestrator import ingest_artifact
from swarmspace.plugins.base import SourceArtifact


def main() -> None:
    init_db()

    meta = json.loads((settings.sample_dir / "sample_space.json").read_text())
    transcript = (settings.sample_dir / "sample_transcript.txt").read_text()

    if isinstance(meta.get("recorded_at"), str):
        meta["recorded_at"] = datetime.fromisoformat(meta["recorded_at"])

    artifact = SourceArtifact(
        title=meta["title"],
        platform=meta.get("platform", "x"),
        transcript=transcript,
        source_url=meta.get("source_url"),
        host=meta.get("host"),
        description=meta.get("description"),
        tags=meta.get("tags", []),
        audience_listeners=meta.get("audience_listeners"),
        recorded_at=meta.get("recorded_at"),
        raw_meta={"local_path": str(settings.sample_dir / "sample_transcript.txt")},
    )

    with session_scope() as db:
        result = ingest_artifact(db, artifact)
    print(json.dumps(result.model_dump(), indent=2))


if __name__ == "__main__":
    main()
