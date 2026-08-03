"""MCP-compatible adapter over the CommandRegistry.

Speaks the JSON-RPC 2.0 shape MCP uses (`initialize`, `tools/list`,
`tools/call`), so an MCP client can drive the engine directly.

The adapter is intentionally thin: it translates message envelopes and
nothing else. All validation, permission checking, and mutation stay in
`CommandRegistry` and `SceneCommandExecutor`. That is what makes a second
protocol cheap to add -- and it means a protocol bug cannot become a
safety bug, because the adapter has no authority of its own to misuse.

Transport is left to the caller. `handle_message` takes a decoded request
dict and returns a response dict, so the same adapter serves stdio, a
socket, or an in-process editor panel without change.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from engine.ai_integration.command_registry import CommandRegistry

logger = logging.getLogger("ape.ai")

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "ai-pie-engine"
SERVER_VERSION = "0.1.0"

# JSON-RPC 2.0 error codes.
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INTERNAL_ERROR = -32603


class MCPAdapter:
    """Translates MCP JSON-RPC messages into CommandRegistry calls."""

    def __init__(self, registry: CommandRegistry) -> None:
        self.registry = registry

    # --- Message handling --------------------------------------------------------

    def handle_message(self, message: dict[str, Any]) -> Optional[dict[str, Any]]:
        """Handle one decoded JSON-RPC request.

        Returns the response dict, or None for notifications (messages with
        no `id`), which per JSON-RPC must not be answered.
        """
        method = message.get("method")
        request_id = message.get("id")
        params = message.get("params") or {}

        if method is None:
            return self._error(request_id, INVALID_REQUEST, "Missing 'method'")

        try:
            if method == "initialize":
                result = self._initialize()
            elif method == "tools/list":
                result = {"tools": self.registry.schemas()}
            elif method == "tools/call":
                result = self._call_tool(params)
            elif method.startswith("notifications/"):
                return None
            else:
                return self._error(
                    request_id, METHOD_NOT_FOUND, f"Unknown method '{method}'"
                )
        except Exception as exc:  # noqa: BLE001 -- must never kill the session
            logger.exception("MCP method '%s' failed", method)
            return self._error(request_id, INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")

        if request_id is None:
            return None
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def handle_raw(self, raw: str) -> Optional[str]:
        """Handle a raw JSON string, returning a raw JSON response."""
        try:
            message = json.loads(raw)
        except json.JSONDecodeError as exc:
            return json.dumps(self._error(None, PARSE_ERROR, f"Invalid JSON: {exc}"))

        response = self.handle_message(message)
        return None if response is None else json.dumps(response, ensure_ascii=False)

    # --- Methods -------------------------------------------------------------------

    def _initialize(self) -> dict[str, Any]:
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }

    def _call_tool(self, params: dict[str, Any]) -> dict[str, Any]:
        """Run a tool and format the result the way MCP expects.

        A failed tool is reported with `isError` inside a *successful*
        JSON-RPC response, not as a protocol error. That distinction
        matters: "you asked to delete an object that doesn't exist" is
        feedback the agent should read and act on, whereas a JSON-RPC
        error suggests the connection itself is broken.
        """
        name = params.get("name", "")
        arguments = params.get("arguments") or {}

        result = self.registry.call(name, arguments)

        payload: dict[str, Any] = {"success": result.success, "message": result.message}
        if result.data:
            payload["data"] = result.data

        return {
            "content": [
                {"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}
            ],
            "isError": not result.success,
        }

    @staticmethod
    def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        }

    def __repr__(self) -> str:
        return f"<MCPAdapter {len(self.registry.tool_names())} tools>"
