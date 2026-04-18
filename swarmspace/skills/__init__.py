"""SwarmSpace skills.

Each skill is a small class implementing the `Skill` protocol from `base.py`.
The pipeline engine (in `swarmspace/pipeline/`) does the heavy lifting; skills
are the orchestration unit the API, MCP server, edge runner, and main
orchestrator all call. This separation lets a skill be plugged into any
profile (edge / main / hybrid) without changing its implementation.
"""

from .base import Skill, SkillContext, SkillResult, registry  # noqa: F401

# Importing the modules registers the skills.
from . import (  # noqa: F401
    space_capture,
    space_transcribe,
    space_segment,
    space_claim_extract,
    space_voice_score,
    space_topic_map,
    space_tribunal,
    space_graph_update,
    space_dataset_export,
    space_signal_memo,
)
