"""SwarmSpace MCP server.

Exposes the Honey Graph + Honey Forge as a tool/context layer for outside
agents. Speaks JSON-RPC 2.0 over stdio (the MCP transport). The tool surface
is defined declaratively in `tools.py`; the wire layer in `server.py`.
"""

from .server import MCPServer  # noqa: F401
from .tools import TOOLS  # noqa: F401
