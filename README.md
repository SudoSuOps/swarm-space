# SwarmSpace

> A graph-native intelligence system for the **public square**.
>
> X Spaces, X/Twitter conversations, YouTube videos, podcasts, live discussions —
> people are nodes, voice is signal, claims are graph objects, narratives are
> recurring structures, and the graph holds cross-episode memory.
>
> Royal Jelly (raw audio/transcripts) → Tribunal scoring → Honey Graph → Honey Forge dataset export.

SwarmSpace is **not** a podcast summariser, a transcript dump, or a generic LLM wrapper. It is a system that watches the public square over time, scores the conversation, and turns the signal into a graph that gets sharper every episode.

What it tracks:

- **Recurring speakers** — who shows up week after week, on what topics, with what conviction
- **Recurring topics** — what the public conversation actually keeps returning to
- **Claims** — what individual speakers actually assert, with truth-risk and novelty per claim
- **Narratives** — clusters of repeated claims that form a worldview
- **Disagreement** — who challenges whom, where the conversation is *alive* vs echo-chamber
- **Cross-episode memory** — the same speaker across multiple Spaces is one graph node, not N

CRE, AI, crypto, politics, sports — those are topic domains *inside* the system. The system itself is domain-agnostic.

---

## Core concepts

| Term         | Meaning                                                   |
|--------------|-----------------------------------------------------------|
| Royal Jelly  | Raw audio / transcript signal                             |
| Honey        | Validated, high-signal structured outputs                 |
| Propolis     | Low-signal, repetitive, broken, or misleading outputs     |
| Tribunal     | Multi-stage scoring + judging layer                       |
| Honey Graph  | Validated graph store (SQLite + NetworkX, Neo4j-shaped)   |
| Honey Forge  | Dataset export layer (JSONL)                              |
| Ledger       | Provenance / receipts / hashes / timestamps               |

---

## Quick start

```bash
# 1. Create venv
python3 -m venv .venv
source .venv/bin/activate

# 2. Install deps
pip install -r requirements.txt

# 3. Initialise DB + seed the demo Space (a Bitcoin / macro / AI X Space)
python -m scripts.seed

# 4. Run the app
uvicorn swarmspace.main:app --reload --port 8090

# 5. Open the console
open http://localhost:8090
```

The default sample Space is a four-voice recurring weekly X Space — a host, an on-chain analyst, a maximalist, a macro skeptic, and an AI-agents quant. It produces real disagreement, real claims, real numeric assertions, and a real graph on first run.

---

## What the system is for

**Watch the public square.** Drop in transcripts from any source — X Spaces, YouTube, podcasts, conference panels — and the same speakers, topics, and narratives accumulate into a single graph over time.

**Separate signal from noise.** Every block, claim, and speaker is scored. Honey rises. Propolis sinks. The graph is filtered before any dataset is exported, so you train on validated structure, not raw transcript dumps.

**Generate datasets that are auditable.** Every JSONL row carries provenance back to a block, a Space, a speaker, and a timestamp. You can always answer *where this came from* and *why it was kept*.

---

## End-to-end flow

1. POST `/api/spaces/ingest` with `{title, source_url, host, transcript}`
2. The pipeline runs synchronously (small enough for v1):
   - **ingest** — normalise transcript, detect speaker labels (`@handle:` or `Name:`)
   - **segment** — split into coherent speaker / topic blocks
   - **extract** — speakers, topics, claims, narratives, objections, quotes
   - **tribunal** — score every block + speaker, assign grade (Genesis / Honey / Cluster / Cell / Propolis)
   - **graph** — persist nodes + edges, roll speaker stats forward across episodes
3. Inspect via UI: dashboard, Space detail, graph view, speaker view
4. POST `/api/export/jsonl` with filter + mode → JSONL written to `exports/`

Recurring speaker behaviour: when the same `@handle` appears in a future Space, their `total_appearances`, `avg_signal_score`, `avg_truth_risk`, etc. roll forward. The graph remembers.

---

## Repo layout

```
swarmspace/
├── README.md
├── requirements.txt
├── scripts/
│   ├── seed.py            # demo Space → orchestrator → graph
│   ├── run_main.py        # main-node CLI: ingest one ref end-to-end
│   ├── run_edge.py        # edge CLI: enqueue / poll / sync upstream
│   └── mcp_stdio.py       # MCP server entrypoint (json-rpc / stdio)
├── data/
│   └── samples/           # demo Bitcoin / macro / AI X Space
├── exports/               # JSONL exports land here
├── tests/
└── swarmspace/
    ├── main.py            # FastAPI app (main-plane)
    ├── config.py
    ├── db.py
    ├── models/            # SQLAlchemy + Pydantic
    ├── pipeline/          # the engine: ingest, segment, extract, tribunal, graph, export
    ├── skills/            # 10 named skills wrapping the pipeline (edge / main / both)
    ├── plugins/           # 5 source adapters (X Spaces, X thread, YouTube, podcast, generic)
    ├── main_node/         # main-plane orchestrator + profile
    ├── edge/              # edge-plane queue + runner (Jetson / Orin / ZimaBoard)
    ├── mcp/               # JSON-RPC MCP server: 14 tools
    ├── api/               # FastAPI routers
    ├── templates/         # Jinja2 (dashboard, space, topic, memo, edge, mcp, graph)
    └── static/
```

---

## Skills, plugins, MCP — the modular boundary

SwarmSpace runs as a **swarm of skills** orchestrated against pluggable sources, exposed over a real MCP boundary.

### Skills (`swarmspace/skills/`)

Each skill is a small class implementing the `Skill` protocol — `name`, `version`, `profile_tags`, `run(ctx)`. The orchestrator pipes the outputs of stage N into the inputs of stage N+1; skills never import each other.

| Skill                  | Profiles      | What it does                                           |
|------------------------|---------------|--------------------------------------------------------|
| `space_capture`        | edge, main    | wraps a SourceArtifact, computes source hash           |
| `space_transcribe`     | edge, main    | pass-through if transcript present (whisper TBD)       |
| `space_segment`        | edge, main    | parse + segment into typed blocks                      |
| `space_topic_map`      | main          | extract speakers + topics                              |
| `space_claim_extract`  | main          | claims, narratives, objections, quotes                 |
| `space_voice_score`    | main          | conviction / hype / uncertainty / dominance / calmness |
| `space_tribunal`       | main          | block + speaker scoring, grade assignment              |
| `space_graph_update`   | main          | persist nodes + edges, roll speaker stats forward      |
| `space_dataset_export` | main          | filtered JSONL export                                  |
| `space_signal_memo`    | main          | deterministic markdown analyst memo                    |

### Plugins (`swarmspace/plugins/`)

A plugin's only job: turn a source-specific reference (URL or file) into a normalised `SourceArtifact`.

| Adapter         | Detects                                        |
|-----------------|------------------------------------------------|
| `x_spaces`      | `x.com/i/spaces/<id>`, `twitter.com/i/spaces/...` |
| `x_thread`      | `x.com/.../status/<id>` (local thread snapshot) |
| `youtube`       | `youtu.be/<id>`, `youtube.com/watch?v=<id>`    |
| `podcast`       | local `.mp3 .wav .m4a .ogg .flac .aac`         |
| `generic_text`  | any `.txt .md .json` or `file://` ref          |

### MCP (`swarmspace/mcp/`)

A pure-Python JSON-RPC 2.0 stdio server. No SDK dep. Wire it into Claude desktop / mcp-cli:

```json
{
  "mcpServers": {
    "swarmspace": {
      "command": "python",
      "args": ["-m", "scripts.mcp_stdio"],
      "cwd": "/abs/path/to/swarmspace"
    }
  }
}
```

The server advertises 14 tools: `list_spaces`, `get_space`, `get_block`, `search_speakers`, `search_topics`, `search_claims`, `get_speaker_profile`, `get_narrative_profile`, `get_high_signal_blocks`, `export_dataset`, `query_graph_neighbors`, `get_evidence_span`, `get_source_receipt`, `signal_memo`. Browse the live registry at `/mcp`.

---

## Two deployment planes

### Edge plane — Recorder / Scout Bee

Designed for Jetson Nano, Orin Nano, ZimaBoard. No DB, no FastAPI — just a filesystem queue and the `space_capture → space_transcribe → space_segment` skill chain. Syncs upstream over plain HTTP POST (stdlib `urllib`).

```bash
# enqueue a ref (URL or local file)
python -m scripts.run_edge --queue ./edge_queue --upstream http://main:8090 \
       --enqueue ./data/samples/sample_transcript.txt

# process one item and exit
python -m scripts.run_edge --queue ./edge_queue --upstream http://main:8090 --once

# loop forever
python -m scripts.run_edge --queue ./edge_queue --upstream http://main:8090
```

### Main plane — Tribunal / Graph Forge

Full pipeline + tribunal + graph + export + memo + MCP + UI. Single command:

```bash
# one-shot ingest from a ref (any plugin handles it)
python -m scripts.run_main ./data/samples/sample_transcript.txt

# full UI
uvicorn swarmspace.main:app --reload --port 8090
```

---

## What is heuristic vs what should later become model-driven

| Stage                | v1 implementation                | Later upgrade path                       |
|----------------------|----------------------------------|------------------------------------------|
| Speaker normalisation | regex + alias map               | speaker-diarisation model on raw audio   |
| Segmentation         | speaker-turn + TF-IDF shift      | semantic segmentation w/ embeddings      |
| Topic extraction     | TF-IDF noun phrases              | topic model + embedding clustering       |
| Claim extraction     | regex + assertive sentence rules | fine-tuned claim detector                |
| Narrative grouping   | claim-text similarity            | embedding clustering + LLM labelling     |
| Objection detection  | discourse markers + cue words    | NLI model                                |
| Scoring              | explainable heuristics 0..1      | learned per-domain scorers               |
| Truth risk           | hedge / vagueness markers        | retrieval + claim verification           |

The lexicons in `pipeline/extract.py` are **deliberately broad**: generic discourse markers, plus crypto / macro / AI cue words. They are designed to work on any topic in the public square. Add a domain pack by extending the sets — no schema changes required.

The heuristics are **explicit on purpose**. Every score has an `explain` field so a future learned model can train on the same signal.

---

## API surface

| Method | Path                          | Purpose                              |
|--------|-------------------------------|--------------------------------------|
| POST   | `/api/spaces/ingest`          | Ingest a transcript end-to-end       |
| GET    | `/api/spaces`                 | List Spaces                          |
| GET    | `/api/spaces/{id}`            | Space detail (blocks, claims, etc.)  |
| GET    | `/api/speakers`               | List speakers w/ rolling scores      |
| GET    | `/api/speakers/{id}`          | Speaker detail                       |
| GET    | `/api/graph`                  | Graph nodes + edges (filtered)       |
| POST   | `/api/export/jsonl`           | Export filtered dataset              |
| GET    | `/api/topics/{id}`            | Topic detail (blocks + speakers)     |
| GET    | `/api/memo/{space_id}`        | Signal memo (markdown)               |
| GET    | `/api/edge/status`            | Edge queue stats                     |
| GET    | `/api/mcp/status`             | Skill + plugin + MCP-tool registry   |
| GET    | `/`                           | Dashboard                            |
| GET    | `/spaces/{id}`                | Space detail UI                      |
| GET    | `/spaces/{id}/memo`           | Rendered signal memo                 |
| GET    | `/topics/{id}`                | Topic detail UI                      |
| GET    | `/graph`                      | Graph view (Cytoscape.js)            |
| GET    | `/speakers/{id}`              | Speaker view                         |
| GET    | `/edge`                       | Edge plane status UI                 |
| GET    | `/mcp`                        | MCP / skill / plugin registry UI     |
| GET    | `/export`                     | Export view                          |

---

## Tests

```bash
pytest -q
```

Covers: speaker / turn parsing, segmentation boundaries, claim extraction, scoring monotonicity, full ingest → JSONL export schema with provenance.
