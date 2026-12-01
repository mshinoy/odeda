"""The in-app assistant: the model adapters on the wire (against a local fake server), the
tool-calling loop (with a scripted model), the settings file, and the endpoints."""

from __future__ import annotations

import json
import stat
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from odeda.api.server import create_app
from odeda.assistant import chat, llm
from odeda.assistant import config as cfg
from odeda.assistant.llm import ToolCall, Turn


class Scripted:
    """A model that says what it is told to, and keeps what it was sent."""

    def __init__(self, *turns):
        self.turns, self.sent = list(turns), []

    def step(self, system, messages, tools):
        self.sent.append((system, [dict(m) for m in messages], len(tools)))
        return self.turns.pop(0)


@pytest.fixture
def fake_model():
    """A local server that answers like a model API, recording what it was sent."""
    seen: dict = {"requests": [], "replies": []}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen["requests"].append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
            code, reply = seen["replies"].pop(0)
            data = json.dumps(reply).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{server.server_port}"
    yield seen
    server.shutdown()


class TestTheLoop:
    def test_it_calls_a_tool_then_answers_from_the_result(self, seeded_store):
        model = Scripted(
            Turn("", [ToolCall("c1", "overview", {})]),
            Turn("You have 12 sessions."),
        )
        out = chat.run(seeded_store, model, [{"role": "user", "content": "what data do I have?"}])
        assert out["answer"] == "You have 12 sessions."
        assert [t["tool"] for t in out["tools_used"]] == ["overview"]
        # The second call carried the tool's real result back to the model.
        sent = model.sent[1][1]
        assert sent[-1]["role"] == "tool" and '"activities"' in sent[-1]["content"]
        assert "Today is" in model.sent[0][0] and model.sent[0][2] >= 10

    def test_a_bad_tool_call_is_reported_to_the_model_not_raised(self, seeded_store):
        model = Scripted(Turn("", [ToolCall("c1", "efforts_over_time", {})]), Turn("Sorry."))
        out = chat.run(seeded_store, model, [{"role": "user", "content": "x"}])
        assert "required" in model.sent[1][1][-1]["content"]
        assert out["tools_used"][0]["error"]

    def test_it_stops_after_a_few_steps_and_asks_for_an_answer(self, seeded_store):
        loop = [Turn("", [ToolCall(f"c{i}", "overview", {})]) for i in range(chat.MAX_STEPS)]
        model = Scripted(*loop, Turn("Here is what I have."))
        out = chat.run(seeded_store, model, [{"role": "user", "content": "x"}])
        assert out["answer"] == "Here is what I have." and model.sent[-1][2] == 0  # no tools left

    def test_a_huge_result_is_cut_and_says_so(self, seeded_store, monkeypatch):
        monkeypatch.setattr(chat, "MAX_TOOL_CHARS", 50)
        model = Scripted(Turn("", [ToolCall("c1", "overview", {})]), Turn("ok"))
        chat.run(seeded_store, model, [{"role": "user", "content": "x"}])
        assert "cut" in model.sent[1][1][-1]["content"]

    @pytest.mark.parametrize("history", [
        [], [{"role": "assistant", "content": "hi"}], [{"role": "system", "content": "x"}],
        [{"role": "user", "content": ""}], [{"role": "user", "content": "x" * 5000}],
    ])
    def test_a_bad_conversation_is_refused(self, seeded_store, history):
        with pytest.raises(chat.ChatError):
            chat.run(seeded_store, Scripted(Turn("x")), history)

    def test_only_the_recent_conversation_is_sent(self):
        many = [{"role": "user" if i % 2 == 0 else "assistant", "content": str(i)} for i in range(41)]
        assert len(chat.clean_history(many)) == chat.MAX_HISTORY

    def test_a_silent_model_is_an_error(self, seeded_store):
        with pytest.raises(llm.LLMError):
            chat.run(seeded_store, Scripted(Turn("")), [{"role": "user", "content": "x"}])


class TestOpenAIStyleOnTheWire:
    def config(self, seen, key="sk-secret"):
        return cfg.AssistantConfig("custom", seen["url"], "some-model", key)

    def test_a_tool_round_trip(self, fake_model):
        fake_model["replies"] = [(200, {"choices": [{"message": {"content": None, "tool_calls": [
            {"id": "t1", "type": "function", "function": {"name": "overview", "arguments": "{}"}}]}}]})]
        turn = llm.OpenAIStyle(self.config(fake_model)).step(
            "sys", [{"role": "user", "content": "hi"}],
            [{"name": "overview", "description": "d", "parameters": {"type": "object", "properties": {}}}])
        assert turn.tool_calls == [ToolCall("t1", "overview", {})]
        req = fake_model["requests"][0]
        assert req["path"] == "/chat/completions" and req["headers"]["authorization"] == "Bearer sk-secret"
        assert req["body"]["tools"][0]["function"]["name"] == "overview"
        assert req["body"]["messages"][0] == {"role": "system", "content": "sys"}

    def test_a_tool_result_goes_back_in_the_openai_shape(self, fake_model):
        fake_model["replies"] = [(200, {"choices": [{"message": {"content": "done"}}]})]
        msgs = [{"role": "user", "content": "q"},
                {"role": "assistant", "content": "", "tool_calls": [ToolCall("t1", "overview", {})]},
                {"role": "tool", "tool_call_id": "t1", "name": "overview", "content": "{}"}]
        assert llm.OpenAIStyle(self.config(fake_model)).step("s", msgs, []).text == "done"
        sent = fake_model["requests"][0]["body"]["messages"]
        assert sent[2]["tool_calls"][0]["function"]["arguments"] == "{}" and sent[3]["role"] == "tool"

    def test_no_key_sends_no_header(self, fake_model):
        fake_model["replies"] = [(200, {"choices": [{"message": {"content": "x"}}]})]
        llm.OpenAIStyle(self.config(fake_model, key="")).step("s", [{"role": "user", "content": "q"}], [])
        assert "authorization" not in fake_model["requests"][0]["headers"]

    def test_an_error_names_the_problem_and_never_the_key(self, fake_model):
        fake_model["replies"] = [(401, {"error": {"message": "bad key sk-secret"}})]
        with pytest.raises(llm.LLMError) as e:
            llm.OpenAIStyle(self.config(fake_model)).step("s", [{"role": "user", "content": "q"}], [])
        assert "check the key" in str(e.value) and "sk-secret" not in str(e.value)

    def test_an_unreachable_model_is_an_error(self):
        c = cfg.AssistantConfig("custom", "http://127.0.0.1:9", "m", "")
        with pytest.raises(llm.LLMError, match="could not reach"):
            llm.OpenAIStyle(c).step("s", [{"role": "user", "content": "q"}], [])


class TestAnthropicOnTheWire:
    def test_a_tool_round_trip(self, fake_model):
        fake_model["replies"] = [(200, {"content": [
            {"type": "text", "text": "Looking."},
            {"type": "tool_use", "id": "u1", "name": "overview", "input": {}}]})]
        c = cfg.AssistantConfig("anthropic", fake_model["url"], "claude-x", "key-1")
        turn = llm.AnthropicStyle(c).step("sys", [{"role": "user", "content": "hi"}],
                                          [{"name": "overview", "description": "d", "parameters": {}}])
        assert turn.text == "Looking." and turn.tool_calls == [ToolCall("u1", "overview", {})]
        req = fake_model["requests"][0]
        assert req["path"] == "/v1/messages" and req["headers"]["x-api-key"] == "key-1"
        assert req["body"]["system"] == "sys" and req["body"]["tools"][0]["input_schema"] == {}

    def test_a_turns_tool_results_go_back_together(self, fake_model):
        fake_model["replies"] = [(200, {"content": [{"type": "text", "text": "ok"}]})]
        msgs = [{"role": "user", "content": "q"},
                {"role": "assistant", "content": "", "tool_calls": [ToolCall("a", "x", {}), ToolCall("b", "y", {})]},
                {"role": "tool", "tool_call_id": "a", "name": "x", "content": "1"},
                {"role": "tool", "tool_call_id": "b", "name": "y", "content": "2"}]
        c = cfg.AssistantConfig("anthropic", fake_model["url"], "m", "k")
        llm.AnthropicStyle(c).step("s", msgs, [])
        sent = fake_model["requests"][0]["body"]["messages"]
        assert len(sent) == 3 and [b["tool_use_id"] for b in sent[2]["content"]] == ["a", "b"]


class TestSettingsFile:
    def test_the_file_is_private_and_the_page_never_sees_the_key(self, tmp_path):
        saved = cfg.save(tmp_path, provider="openai", base_url=None, model="gpt-x", api_key="sk-1")
        mode = stat.S_IMODE((tmp_path / cfg.FILE_NAME).stat().st_mode)
        assert mode == 0o600 and saved.configured
        shown = json.dumps(cfg.public(saved))
        assert "sk-1" not in shown and cfg.public(saved)["has_key"] is True

    def test_a_blank_key_keeps_the_saved_one_and_empty_clears_it(self, tmp_path):
        cfg.save(tmp_path, provider="openai", base_url=None, model="a", api_key="sk-1")
        assert cfg.save(tmp_path, provider="openai", base_url=None, model="b", api_key=None).api_key == "sk-1"
        assert cfg.save(tmp_path, provider="openai", base_url=None, model="b", api_key="").api_key == ""

    def test_a_key_is_never_handed_to_another_provider(self, tmp_path):
        cfg.save(tmp_path, provider="openai", base_url=None, model="a", api_key="sk-1")
        assert cfg.save(tmp_path, provider="openrouter", base_url=None, model="a", api_key=None).api_key == ""

    @pytest.mark.parametrize("kwargs, why", [
        (dict(provider="nope", model="m"), "provider"),
        (dict(provider="custom", base_url="ftp://x", model="m"), "http"),
        (dict(provider="custom", base_url="http://example.com/v1", model="m"), "https"),
        (dict(provider="openai", model=" "), "model"),
    ])
    def test_bad_settings_are_refused(self, tmp_path, kwargs, why):
        with pytest.raises(cfg.ConfigError, match=why):
            cfg.save(tmp_path, base_url=kwargs.pop("base_url", None), api_key=None, **kwargs)

    @pytest.mark.parametrize("url, off", [
        ("https://api.openai.com/v1", True), ("http://localhost:11434/v1", False),
        ("http://127.0.0.1:1234", False), ("http://192.168.1.5:8080", False),
        ("http://100.64.0.2:11434", False), ("https://example.com", True), ("http://studio.local", False),
    ])
    def test_it_knows_when_the_questions_leave_the_machine(self, url, off):
        assert cfg.leaves_machine(url) is off

    def test_a_local_model_needs_no_key(self, tmp_path):
        assert cfg.save(tmp_path, provider="ollama", base_url=None, model="llama", api_key=None).configured

    def test_the_hourly_limit(self):
        limit = cfg.HourlyLimit(2)
        assert [limit.allow(), limit.allow(), limit.allow()] == [True, True, False]


class TestEndpoints:
    @pytest.fixture
    def client(self, settings, seeded_store, fake_ui):
        return TestClient(create_app(replace(settings, ui_dir=fake_ui)))

    def test_the_chat_needs_a_model_first(self, client):
        r = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]})
        assert r.status_code == 409

    def test_save_then_chat_through_a_real_http_call(self, client, fake_model):
        saved = client.put("/api/assistant/config", json={
            "provider": "custom", "base_url": fake_model["url"], "model": "m", "api_key": "sk-test-key"})
        assert saved.status_code == 200 and saved.json()["configured"] and "sk-test-key" not in saved.text
        fake_model["replies"] = [
            (200, {"choices": [{"message": {"tool_calls": [
                {"id": "t", "type": "function", "function": {"name": "overview", "arguments": "{}"}}]}}]}),
            (200, {"choices": [{"message": {"content": "You have data."}}]}),
        ]
        r = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "what do I have?"}]})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["answer"] == "You have data." and body["tools_used"][0]["tool"] == "overview"
        assert body["leaves_machine"] is False
        # The tool ran against real (seeded) data and its result went to the model.
        second = fake_model["requests"][1]["body"]["messages"][-1]
        assert second["role"] == "tool" and "by_sport" in second["content"]

    def test_a_model_error_is_a_502_with_its_reason(self, client, fake_model):
        client.put("/api/assistant/config", json={
            "provider": "custom", "base_url": fake_model["url"], "model": "m", "api_key": "sk-test-key"})
        fake_model["replies"] = [(401, {"error": {"message": "no"}})]
        r = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "x"}]})
        assert r.status_code == 502 and "check the key" in r.json()["detail"]

    def test_a_bad_setting_is_a_422(self, client):
        r = client.put("/api/assistant/config", json={"provider": "custom", "base_url": "http://example.com", "model": "m"})
        assert r.status_code == 422

    def test_the_demo_has_no_assistant(self, settings, seeded_store, fake_ui):
        demo = TestClient(create_app(replace(settings, ui_dir=fake_ui, demo=True)))
        assert demo.get("/api/assistant/config").json()["configured"] is False
        body = {"messages": [{"role": "user", "content": "x"}]}
        assert demo.post("/api/assistant/chat", json=body).status_code == 403
        assert demo.put("/api/assistant/config", json={"provider": "openai", "model": "m"}).status_code == 403
