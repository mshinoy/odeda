"""The MCP server: the protocol's small surface, and a database that cannot be written to."""

from __future__ import annotations

import io
import json
import sqlite3

import pytest

from odeda.assistant import mcp


def ask(store, method, params=None, id=1):
    msg = {"jsonrpc": "2.0", "id": id, "method": method}
    if params is not None:
        msg["params"] = params
    return mcp.handle(store, msg)


class TestProtocol:
    def test_initialize_names_the_server_and_its_tools_capability(self, seeded_store):
        r = ask(seeded_store, "initialize", {"protocolVersion": "2025-03-26"})["result"]
        assert r["protocolVersion"] == "2025-03-26" and r["serverInfo"]["name"] == "odeda"
        assert "tools" in r["capabilities"] and "Odeda" in r["instructions"]

    def test_an_unknown_version_gets_ours(self, seeded_store):
        r = ask(seeded_store, "initialize", {"protocolVersion": "1999-01-01"})["result"]
        assert r["protocolVersion"] == mcp.PROTOCOL_VERSIONS[0]

    def test_a_notification_gets_no_reply(self, seeded_store):
        assert mcp.handle(seeded_store, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    def test_tools_list_has_a_schema_for_each(self, seeded_store):
        tools = ask(seeded_store, "tools/list")["result"]["tools"]
        assert len(tools) >= 10
        assert all(t["inputSchema"]["type"] == "object" and t["description"] for t in tools)

    def test_a_call_returns_the_result_as_text(self, seeded_store):
        r = ask(seeded_store, "tools/call", {"name": "overview", "arguments": {}})["result"]
        assert r["isError"] is False
        assert json.loads(r["content"][0]["text"])["activities"]["count"] > 0

    def test_a_bad_call_is_a_tool_error_the_model_can_read(self, seeded_store):
        r = ask(seeded_store, "tools/call", {"name": "efforts_over_time", "arguments": {}})["result"]
        assert r["isError"] is True and "required" in r["content"][0]["text"]

    def test_odd_requests_get_errors_not_crashes(self, seeded_store):
        assert ask(seeded_store, "nope")["error"]["code"] == -32601
        assert ask(seeded_store, "tools/call", {})["error"]["code"] == -32602
        assert mcp.handle(seeded_store, ["not", "a", "request"])["error"]["code"] == -32600
        assert ask(seeded_store, "ping")["result"] == {}


class TestServing:
    def test_one_json_per_line_in_and_out(self, seeded_store):
        lines = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}),
            "",
            "garbage",
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        ]
        out = io.StringIO()
        mcp.serve(seeded_store, io.StringIO("\n".join(lines) + "\n"), out)
        replies = [json.loads(x) for x in out.getvalue().splitlines()]
        assert [r.get("id") for r in replies] == [1, None, 2]
        assert replies[1]["error"]["code"] == -32700


class TestReadOnly:
    def test_the_database_refuses_a_write(self, store, settings):
        store.conn.commit()
        ro = mcp.open_readonly(settings)
        try:
            assert ro.scalar("SELECT COUNT(*) FROM activities") == 0
            with pytest.raises(sqlite3.OperationalError):
                ro.conn.execute("DELETE FROM activities")
            with pytest.raises(sqlite3.OperationalError):
                ro.conn.execute("INSERT INTO app_settings (key, value) VALUES ('x', 'y')")
        finally:
            ro.close()

    def test_the_tools_work_over_it(self, store, settings):
        store.conn.commit()
        ro = mcp.open_readonly(settings)
        try:
            r = ask(ro, "tools/call", {"name": "weekly_summary", "arguments": {"weeks": 4}})["result"]
            assert r["isError"] is False
        finally:
            ro.close()

    def test_a_missing_database_is_reported_by_the_command(self, tmp_path, monkeypatch, capsys):
        from odeda.cli import main

        monkeypatch.setenv("GA_DATA_DIR", str(tmp_path / "none"))
        monkeypatch.setenv("GA_DB", str(tmp_path / "none" / "x.db"))
        assert main(["mcp"]) == 2
        assert "read-only" in capsys.readouterr().err
