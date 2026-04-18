"""Run the SwarmSpace MCP server over stdio.

Wire this into any MCP-compatible client (Claude desktop, mcp-cli, etc.):

    {
      "mcpServers": {
        "swarmspace": {
          "command": "python",
          "args": ["-m", "scripts.mcp_stdio"],
          "cwd": "/abs/path/to/swarmspace"
        }
      }
    }
"""

from __future__ import annotations

from swarmspace.db import init_db
from swarmspace.mcp.server import MCPServer


def main() -> None:
    init_db()
    MCPServer().serve_forever()


if __name__ == "__main__":
    main()
