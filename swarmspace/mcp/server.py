"""SwarmSpace MCP server.

Minimal, dependency-free JSON-RPC 2.0 dispatcher over stdio. Implements the
subset of MCP needed to expose the Honey Graph + Honey Forge tool surface:

    initialize             — handshake + server capability advertisement
    tools/list             — return advertised tool definitions
    tools/call             — dispatch by name into `tools.py`

Transport is line-delimited JSON on stdin/stdout (one JSON object per line),
which is the lowest-friction MCP transport and what `claude` / `mcp-cli` use
when launching a server via `command + args`.
"""

from __future__ import annotations

import json
import sys
import traceback
from typing import Any, IO

from .tools import TOOLS, tool_index


PROTOCOL_VERSION = "2025-03-26"
SERVER_NAME = "swarmspace"
SERVER_VERSION = "0.1.0"


class MCPServer:
    def __init__(
        self,
        stdin: IO[str] | None = None,
        stdout: IO[str] | None = None,
        stderr: IO[str] | None = None,
    ) -> None:
        self._in = stdin or sys.stdin
        self._out = stdout or sys.stdout
        self._err = stderr or sys.stderr
        self._tools = tool_index()
        self._initialized = False

    # ---- transport ----------------------------------------------------------

    def _write(self, payload: dict[str, Any]) -> None:
        line = json.dumps(payload, default=str, ensure_ascii=False)
        self._out.write(line + "\n")
        self._out.flush()

    def _log(self, msg: str) -> None:
        self._err.write(f"[swarmspace-mcp] {msg}\n")
        self._err.flush()

    # ---- protocol -----------------------------------------------------------

    def _success(self, req_id: Any, result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def _error(self, req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
        err: dict[str, Any] = {"code": code, "message": message}
        if data is not None:
            err["data"] = data
        return {"jsonrpc": "2.0", "id": req_id, "error": err}

    def _handle_initialize(self, req_id: Any, params: dict) -> dict[str, Any]:
        self._initialized = True
        return self._success(
            req_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        )

    def _handle_tools_list(self, req_id: Any, _params: dict) -> dict[str, Any]:
        listing = [
            {
                "name": t["name"],
                "description": t["description"],
                "inputSchema": t["input_schema"],
            }
            for t in TOOLS
        ]
        return self._success(req_id, {"tools": listing})

    def _handle_tools_call(self, req_id: Any, params: dict) -> dict[str, Any]:
        name = params.get("name")
        args = params.get("arguments") or {}
        tool = self._tools.get(name)
        if not tool:
            return self._error(req_id, -32602, f"unknown tool: {name}")
        try:
            result = tool["handler"](args)
        except KeyError as exc:
            return self._error(req_id, -32602, f"missing argument: {exc.args[0]}")
        except Exception as exc:  # noqa: BLE001 — surface as JSON-RPC error
            self._log(f"tool {name} failed: {exc}\n{traceback.format_exc()}")
            return self._error(req_id, -32000, f"tool error: {exc}")
        # MCP tools/call expects {content: [...]}; wrap with a single text part
        # carrying the JSON payload so any MCP client (incl. Claude) can read it.
        text = json.dumps(result, default=str, ensure_ascii=False, indent=2)
        return self._success(
            req_id,
            {
                "content": [{"type": "text", "text": text}],
                "isError": False,
                "structuredContent": result if isinstance(result, (dict, list)) else None,
            },
        )

    # ---- dispatch -----------------------------------------------------------

    _HANDLERS = {
        "initialize": "_handle_initialize",
        "tools/list": "_handle_tools_list",
        "tools/call": "_handle_tools_call",
    }

    def dispatch(self, msg: dict) -> dict | None:
        req_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        # Notifications (no id) — ack silently except for the well-known
        # "notifications/initialized" handshake which we just observe.
        if req_id is None:
            return None

        handler_name = self._HANDLERS.get(method)
        if not handler_name:
            return self._error(req_id, -32601, f"method not found: {method}")
        return getattr(self, handler_name)(req_id, params)

    # ---- run loop -----------------------------------------------------------

    def serve_forever(self) -> None:
        self._log(f"ready — {len(TOOLS)} tools registered")
        for raw in self._in:
            line = raw.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as exc:
                self._write(self._error(None, -32700, f"parse error: {exc}"))
                continue
            response = self.dispatch(msg)
            if response is not None:
                self._write(response)
