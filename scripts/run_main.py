"""CLI entrypoint for the main-node profile (one-shot ingest from a ref)."""

from __future__ import annotations

import argparse
import json

from swarmspace.db import init_db, session_scope
from swarmspace.main_node.orchestrator import ingest_from_ref


def main() -> None:
    p = argparse.ArgumentParser(description="SwarmSpace main-node ingest")
    p.add_argument("ref", help="URL or local file path resolvable by a plugin adapter")
    args = p.parse_args()

    init_db()
    with session_scope() as db:
        result = ingest_from_ref(db, args.ref)
    print(json.dumps(result.model_dump(), indent=2))


if __name__ == "__main__":
    main()
