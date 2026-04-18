"""MCP status API — surfaces the skill / plugin / MCP-tool registries.

This is the canonical "what does this swarm do?" endpoint. Anything callable
across the edge plane, the main plane, or the MCP boundary shows up here.
"""

from __future__ import annotations

from fastapi import APIRouter

from ..mcp.tools import TOOLS
from ..plugins import registry as plugin_registry
from ..skills import registry as skill_registry

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


@router.get("/status")
def status() -> dict:
    return {
        "skills": skill_registry.list(),
        "plugins": plugin_registry.list(),
        "mcp_tools": [
            {"name": t["name"], "description": t["description"]}
            for t in TOOLS
        ],
        "transport": {"protocol": "json-rpc-2.0", "channel": "stdio"},
        "entrypoint": "python -m scripts.mcp_stdio",
    }
