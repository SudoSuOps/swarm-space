"""End-to-end test: ingest -> graph -> export JSONL has the expected shape."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest


@pytest.fixture()
def temp_app(monkeypatch):
    tmp = Path(tempfile.mkdtemp(prefix="swarmspace_test_"))
    monkeypatch.setenv("SWARMSPACE_DB_URL", f"sqlite:///{tmp / 'test.db'}")
    monkeypatch.setenv("SWARMSPACE_EXPORT_DIR", str(tmp / "exports"))
    # reload modules so settings/engine pick up env
    import importlib
    import swarmspace.config as cfg
    import swarmspace.db as db_mod
    import swarmspace.pipeline.export as export_mod
    importlib.reload(cfg)
    importlib.reload(db_mod)
    importlib.reload(export_mod)
    db_mod.init_db()
    return tmp, db_mod, export_mod


def test_full_ingest_and_export(temp_app):
    _tmp, db_mod, export_mod = temp_app
    from datetime import datetime

    from swarmspace.models.schemas import SpaceIngestRequest
    from swarmspace.pipeline.runner import run_full_pipeline

    transcript = (
        "[00:00:05] @alice: The Fed will cut rates twice in 2026. CPI services are slowing. "
        "Industrial DSCR is 1.6 which means lenders are extending.\n"
        "[00:00:30] @bob: I disagree. Inflation is sticky and the Fed will hold. The wall of debt is 800 billion in cash terms not 2.2 trillion.\n"
        "[00:01:00] @carol: Both of you are missing the actionability. Buy multifamily distressed paper at 65 and underwrite a 5.5 cap exit. Hedge with rate floors.\n"
    )
    payload = SpaceIngestRequest(
        title="Test Space",
        transcript=transcript,
        host="@alice",
        recorded_at=datetime(2026, 4, 1),
    )
    with db_mod.session_scope() as db:
        result = run_full_pipeline(db, payload)
    assert result.blocks >= 3
    assert result.speakers == 3

    with db_mod.session_scope() as db:
        path, n = export_mod.export_jsonl(
            db,
            mode="qa",
            grades=["genesis", "honey", "cluster", "cell"],
            min_signal=0.0,
            max_truth_risk=1.0,
        )
    assert n > 0
    rows = [json.loads(l) for l in Path(path).read_text().splitlines()]
    for r in rows:
        assert {"instruction", "input", "output", "metadata"} <= set(r.keys())
        meta = r["metadata"]
        assert "space_id" in meta and "block_id" in meta and "scores" in meta
