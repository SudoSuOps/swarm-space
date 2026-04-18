"""Seed Speaker rows from data/seeds/*_hosts.json.

These are graph anchors — recurring hosts/voices we expect to see week after
week. Rolling stats (avg_signal_score, total_appearances, …) stay 0 until the
speaker actually appears in an ingested Space; the orchestrator rolls them
forward at that point.

Schema per entry: see data/seeds/hosts.schema.md
Required: handle. Everything else optional.

Idempotent: re-running merges aliases / recurring_topics / tags into existing
rows without resetting stats.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Iterable

from sqlalchemy import select

from swarmspace.config import settings
from swarmspace.db import init_db, session_scope
from swarmspace.models.tables import Speaker


SEEDS_DIR = Path(__file__).resolve().parent.parent / "data" / "seeds"


def _slug(handle: str) -> str:
    return "sp_" + handle.strip("@").lower().replace(".", "_")


def _merge_list(existing: list, incoming: Iterable[str]) -> list:
    out = list(existing or [])
    for item in incoming:
        if item and item not in out:
            out.append(item)
    return out


def _load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = json.loads(path.read_text() or "[]")
    if not isinstance(data, list):
        raise ValueError(f"{path} must be a JSON array")
    return data


def _upsert(db, entry: dict) -> tuple[str, str]:
    handle = entry.get("handle", "").strip().lstrip("@")
    if not handle:
        raise ValueError(f"entry missing handle: {entry}")
    aliases = list(entry.get("aliases") or [])
    aliases.extend(f"tag:{t}" for t in entry.get("tags") or [])

    existing = db.scalar(select(Speaker).where(Speaker.handle == handle))
    if existing is None:
        db.add(
            Speaker(
                id=_slug(handle),
                handle=handle,
                display_name=entry.get("display_name"),
                aliases=aliases,
                profile_url=entry.get("profile_url"),
                recurring_topics=list(entry.get("recurring_topics") or []),
                narrative_bias=entry.get("narrative_bias"),
                notes=entry.get("notes"),
            )
        )
        return handle, "inserted"

    existing.aliases = _merge_list(existing.aliases, aliases)
    existing.recurring_topics = _merge_list(
        existing.recurring_topics, entry.get("recurring_topics") or []
    )
    if entry.get("display_name") and not existing.display_name:
        existing.display_name = entry["display_name"]
    if entry.get("profile_url") and not existing.profile_url:
        existing.profile_url = entry["profile_url"]
    if entry.get("narrative_bias") and not existing.narrative_bias:
        existing.narrative_bias = entry["narrative_bias"]
    if entry.get("notes") and not existing.notes:
        existing.notes = entry["notes"]
    return handle, "updated"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "files",
        nargs="*",
        help="seed JSONs (default: all *_hosts.json under data/seeds/)",
    )
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    paths = [Path(p) for p in args.files] if args.files else sorted(SEEDS_DIR.glob("*_hosts.json"))
    if not paths:
        print(f"no seed files found under {SEEDS_DIR}", file=sys.stderr)
        sys.exit(1)

    init_db()
    summary: dict[str, int] = {"inserted": 0, "updated": 0}
    with session_scope() as db:
        for path in paths:
            entries = _load(path)
            for entry in entries:
                handle, action = _upsert(db, entry)
                summary[action] += 1
                print(f"  [{action}] @{handle}  ({path.name})")
        if args.dry_run:
            db.rollback()
            print("(dry-run — rolled back)")

    print(json.dumps({"db": settings.db_url, **summary}, indent=2))


if __name__ == "__main__":
    main()
