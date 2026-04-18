"""Environment-based config."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    db_url: str = os.getenv(
        "SWARMSPACE_DB_URL", f"sqlite:///{ROOT / 'data' / 'swarmspace.db'}"
    )
    export_dir: Path = Path(os.getenv("SWARMSPACE_EXPORT_DIR", ROOT / "exports"))
    edge_queue_root: Path = Path(os.getenv("SWARMSPACE_EDGE_QUEUE", ROOT / "data" / "edge_queue"))
    sample_dir: Path = ROOT / "data" / "samples"
    template_dir: Path = ROOT / "swarmspace" / "templates"
    static_dir: Path = ROOT / "swarmspace" / "static"


settings = Settings()
settings.export_dir.mkdir(parents=True, exist_ok=True)
(ROOT / "data").mkdir(parents=True, exist_ok=True)
