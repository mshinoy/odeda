"""The assistant's functions as an MCP server, over standard input and output.

MCP is the open protocol AI apps use to call tools. This is the small part of it a tool
server needs (`initialize`, `tools/list`, `tools/call`, `ping`), written against the
standard library so Odeda gains no dependency. It speaks one JSON message per line.

**Read-only is enforced by the database, not by promise.** `open_readonly` opens SQLite
with `mode=ro` and `query_only`, so a function that tried to write would fail rather than
write. Nothing here syncs, edits or deletes, and the server opens no network port: the AI
app starts it as a child process (`odeda mcp`, or through `docker exec -i odeda odeda mcp`)
and talks to it over a pipe.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from typing import Any, IO

from .. import __version__
from . import tools

#: Protocol versions this server can speak, newest first. A client's own is echoed when listed.
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

_PARSE_ERROR, _INVALID, _NO_METHOD, _BAD_PARAMS = -32700, -32600, -32601, -32602

INSTRUCTIONS = (
    "Odeda holds one athlete's training and health history. Call these tools to answer "
    "questions about it; quote their numbers and say which tool they came from. Results show "
    "what changed, not why: treat a cause as a hypothesis and say how much data it rests on."
)


def open_readonly(settings=None):
    """A `Store` over the database that cannot write."""
    from ..config import load_settings
    from ..db.store import Store

    settings = settings or load_settings()
    conn = sqlite3.connect(f"file:{settings.db_path}?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return Store(conn, settings)


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def handle(store, message: Any) -> dict[str, Any] | None:
    """One incoming message to its reply, or None for a notification (which gets none)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or "method" not in message:
        return _error(message.get("id") if isinstance(message, dict) else None, _INVALID,
                      "not a JSON-RPC 2.0 request")
    method = message["method"]
    request_id = message.get("id")
    params = message.get("params") or {}
    if "id" not in message:  # a notification: initialized, cancelled, ...
        return None

    if method == "initialize":
        asked = params.get("protocolVersion")
        return _result(request_id, {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "odeda", "version": __version__},
            "instructions": INSTRUCTIONS,
        })
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": [
            {"name": s["name"], "description": s["description"], "inputSchema": s["parameters"]}
            for s in tools.specs()
        ]})
    if method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str):
            return _error(request_id, _BAD_PARAMS, "tools/call needs a tool name")
        out = tools.call(store, name, params.get("arguments") or {})
        failed = "error" in out
        text = out["error"] if failed else json.dumps(out["result"], default=str)
        return _result(request_id, {"content": [{"type": "text", "text": text}], "isError": failed})
    return _error(request_id, _NO_METHOD, f"unknown method {method}")


def serve(store, stdin: IO[str] | None = None, stdout: IO[str] | None = None) -> None:
    """Answer messages, one JSON per line, until the client closes the pipe."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = handle(store, json.loads(line))
        except json.JSONDecodeError:
            reply = _error(None, _PARSE_ERROR, "that line is not JSON")
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()
