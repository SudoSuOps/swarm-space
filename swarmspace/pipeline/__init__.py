"""SwarmSpace tribunal pipeline.

Stages:
    ingest    -> normalise transcript + register source artifact
    segment   -> coherent speaker / topic blocks
    extract   -> speakers, topics, claims, narratives, objections, quotes
    tribunal  -> per-block + per-speaker scores + grades
    graph     -> persist nodes and edges
    export    -> filtered JSONL datasets

Each stage is pure-ish (consumes prev stage output, returns next stage input)
so it can be tested in isolation. The orchestrator lives in `runner.py`.
"""
