"""Talking to a model: one small interface, two wire formats.

`step` sends the conversation so far and the tools, and returns what the model said: some
text, some tool calls, or both. The conversation is kept in a neutral shape and converted
for each provider here, so nothing else cares which one is in use. Standard library only.

A key is sent only in the request header and removed from any error text before it is
raised, so it cannot reach a log or the page through a failure message.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol, Sequence

from .config import KIND_ANTHROPIC, AssistantConfig

TIMEOUT_S = 120
MAX_TOKENS = 2048
ANTHROPIC_VERSION = "2023-06-01"


class LLMError(RuntimeError):
    """The model could not be reached or refused. The message is for the owner."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]


@dataclass
class Turn:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


class Adapter(Protocol):
    def step(
        self, system: str, messages: Sequence[dict[str, Any]], tools: Sequence[dict[str, Any]]
    ) -> Turn: ...


# The neutral conversation: {"role": "user"|"assistant"|"tool", ...}
#   user       {"role": "user", "content": str}
#   assistant  {"role": "assistant", "content": str, "tool_calls": [ToolCall]}
#   tool       {"role": "tool", "tool_call_id": str, "name": str, "content": str}


def _post(url: str, headers: dict[str, str], body: dict[str, Any], secret: str) -> dict[str, Any]:
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "odeda", **headers},
    )

    def clean(text: str) -> str:
        return text.replace(secret, "[key]") if secret else text

    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310 (owner's address)
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            payload = json.loads(exc.read().decode("utf-8", "replace"))
            error = payload.get("error", payload) if isinstance(payload, dict) else payload
            detail = error.get("message", "") if isinstance(error, dict) else str(error)
        except (ValueError, AttributeError):
            pass
        hint = {401: " (check the key)", 403: " (the key may not be allowed to use this model)",
                404: " (check the model name and the address)", 429: " (rate limited or out of credit)"}
        raise LLMError(clean(f"the model said {exc.code}{hint.get(exc.code, '')}: {detail}".strip(": "))) from None
    except urllib.error.URLError as exc:
        raise LLMError(clean(f"could not reach the model: {exc.reason}")) from None
    except (TimeoutError, OSError):
        raise LLMError("the model took too long to answer") from None
    except ValueError:
        raise LLMError("the model sent something that is not JSON") from None


class OpenAIStyle:
    """The OpenAI chat API, which OpenAI, Gemini, OpenRouter, Ollama and LM Studio all speak."""

    def __init__(self, config: AssistantConfig):
        self.config = config

    def _wire(self, system: str, messages: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "assistant":
                item: dict[str, Any] = {"role": "assistant", "content": m.get("content") or None}
                if m.get("tool_calls"):
                    item["tool_calls"] = [
                        {"id": c.id, "type": "function",
                         "function": {"name": c.name, "arguments": json.dumps(c.args)}}
                        for c in m["tool_calls"]
                    ]
                out.append(item)
            elif m["role"] == "tool":
                out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
            else:
                out.append({"role": "user", "content": m["content"]})
        return out

    def step(self, system, messages, tools) -> Turn:
        headers = {"Authorization": f"Bearer {self.config.api_key}"} if self.config.api_key else {}
        body: dict[str, Any] = {
            "model": self.config.model, "messages": self._wire(system, messages),
            "max_tokens": MAX_TOKENS,
        }
        if tools:
            body["tools"] = [
                {"type": "function", "function": {
                    "name": t["name"], "description": t["description"], "parameters": t["parameters"]}}
                for t in tools
            ]
        data = _post(f"{self.config.base_url}/chat/completions", headers, body, self.config.api_key)
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            raise LLMError("the model's reply was not in the expected shape") from None
        calls = []
        for c in message.get("tool_calls") or []:
            try:
                raw = c["function"]["arguments"]
                args = json.loads(raw) if isinstance(raw, str) and raw.strip() else (raw or {})
                calls.append(ToolCall(str(c.get("id") or c["function"]["name"]), c["function"]["name"],
                                      args if isinstance(args, dict) else {}))
            except (KeyError, ValueError, TypeError):
                raise LLMError("the model asked for a tool in a shape I could not read") from None
        return Turn(str(message.get("content") or ""), calls)


class AnthropicStyle:
    """Anthropic's messages API."""

    def __init__(self, config: AssistantConfig):
        self.config = config

    def _wire(self, messages: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for m in messages:
            if m["role"] == "assistant":
                blocks: list[dict[str, Any]] = []
                if m.get("content"):
                    blocks.append({"type": "text", "text": m["content"]})
                for c in m.get("tool_calls") or []:
                    blocks.append({"type": "tool_use", "id": c.id, "name": c.name, "input": c.args})
                out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "."}]})
            elif m["role"] == "tool":
                block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
                # All of a turn's tool results go back together in one user message.
                if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list) \
                        and out[-1]["content"] and out[-1]["content"][0].get("type") == "tool_result":
                    out[-1]["content"].append(block)
                else:
                    out.append({"role": "user", "content": [block]})
            else:
                out.append({"role": "user", "content": m["content"]})
        return out

    def step(self, system, messages, tools) -> Turn:
        headers = {"x-api-key": self.config.api_key, "anthropic-version": ANTHROPIC_VERSION}
        body: dict[str, Any] = {
            "model": self.config.model, "max_tokens": MAX_TOKENS, "system": system,
            "messages": self._wire(messages),
        }
        if tools:
            body["tools"] = [
                {"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
                for t in tools
            ]
        data = _post(f"{self.config.base_url}/v1/messages", headers, body, self.config.api_key)
        text, calls = [], []
        for block in data.get("content") or []:
            if block.get("type") == "text":
                text.append(str(block.get("text") or ""))
            elif block.get("type") == "tool_use":
                args = block.get("input")
                calls.append(ToolCall(str(block["id"]), str(block["name"]),
                                      args if isinstance(args, dict) else {}))
        return Turn("".join(text), calls)


def adapter_for(config: AssistantConfig) -> Adapter:
    return AnthropicStyle(config) if config.kind == KIND_ANTHROPIC else OpenAIStyle(config)
