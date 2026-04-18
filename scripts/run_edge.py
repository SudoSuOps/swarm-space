"""CLI entrypoint for the edge profile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from swarmspace.edge.queue import EdgeQueue
from swarmspace.edge.runner import EdgeConfig, loop_forever, run_once


def main() -> None:
    p = argparse.ArgumentParser(description="SwarmSpace edge runner — Recorder/Scout Bee")
    p.add_argument("--queue", type=Path, required=True, help="Queue root directory")
    p.add_argument("--upstream", type=str, required=True, help="Main node base URL, e.g. http://main:8090")
    p.add_argument("--once", action="store_true", help="Process at most one item and exit")
    p.add_argument("--enqueue", type=str, help="Enqueue a single ref (URL or path) and exit")
    p.add_argument("--stats", action="store_true", help="Print queue stats and exit")
    p.add_argument("--interval", type=float, default=15.0, help="Poll interval seconds")
    args = p.parse_args()

    if args.stats:
        print(json.dumps(EdgeQueue(args.queue).stats(), indent=2))
        return
    if args.enqueue:
        job_id = EdgeQueue(args.queue).enqueue(args.enqueue)
        print(f"enqueued {job_id}")
        return

    cfg = EdgeConfig(queue_root=args.queue, upstream_url=args.upstream, poll_interval_s=args.interval)
    if args.once:
        print(json.dumps(run_once(cfg), indent=2, default=str))
    else:
        loop_forever(cfg)


if __name__ == "__main__":
    main()
