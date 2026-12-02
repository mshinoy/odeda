"""Which model the in-app assistant talks to, and the key for it.

Kept in a file under the token directory (mode 0600), not in the database: the database is
what a backup copies, and a backup is meant to be safe in a cloud folder, so a key must not
ride along. It is never logged and never sent to the page; the page only learns whether one
is set. The model's address is checked so Settings can say plainly whether the questions
leave the machine.
"""

from __future__ import annotations

import ipaddress
import json
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

FILE_NAME = "assistant.json"

KIND_OPENAI = "openai"        # the OpenAI-style chat API (OpenAI, Gemini, OpenRouter, Ollama, ...)
KIND_ANTHROPIC = "anthropic"  # Anthropic's own messages API


@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    kind: str
    base_url: str
    needs_key: bool
    note: str = ""


PRESETS: tuple[Preset, ...] = (
    Preset("anthropic", "Anthropic (Claude)", KIND_ANTHROPIC, "https://api.anthropic.com", True,
           "An API key from the Claude Platform; a Claude subscription is not an API key."),
    Preset("openai", "OpenAI", KIND_OPENAI, "https://api.openai.com/v1", True,
           "An API key from the OpenAI platform; a ChatGPT subscription is not an API key."),
    Preset("gemini", "Google Gemini", KIND_OPENAI,
           "https://generativelanguage.googleapis.com/v1beta/openai", True,
           "An API key from Google AI Studio, through Gemini's OpenAI-compatible endpoint."),
    Preset("openrouter", "OpenRouter", KIND_OPENAI, "https://openrouter.ai/api/v1", True),
    Preset("ollama", "Ollama (on this machine)", KIND_OPENAI, "http://localhost:11434/v1", False,
           "A model running on your own machine: nothing leaves it."),
    Preset("custom", "Another OpenAI-style server", KIND_OPENAI, "", False,
           "LM Studio, llama.cpp, vLLM or any server that speaks the OpenAI chat API."),
)
_BY_ID = {p.id: p for p in PRESETS}


@dataclass(frozen=True)
class AssistantConfig:
    provider: str = ""
    base_url: str = ""
    model: str = ""
    api_key: str = ""

    @property
    def kind(self) -> str:
        preset = _BY_ID.get(self.provider)
        return preset.kind if preset else KIND_OPENAI

    @property
    def configured(self) -> bool:
        preset = _BY_ID.get(self.provider)
        if preset is None or not self.base_url or not self.model:
            return False
        return bool(self.api_key) or not preset.needs_key


def leaves_machine(base_url: str) -> bool:
    """Whether a request to this address goes off this machine's own network."""
    host = (urlparse(base_url).hostname or "").lower()
    if not host:
        return True
    if host == "localhost" or host.endswith(".local") or host.endswith(".localhost"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True  # a name: assume the internet
    # Not a public address: this machine, a home or office network, or a tailnet (100.64.0.0/10).
    return ip.is_global


def _path(token_dir: Path) -> Path:
    return Path(token_dir) / FILE_NAME


def load(token_dir: Path) -> AssistantConfig:
    try:
        data = json.loads(_path(token_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return AssistantConfig()
    if not isinstance(data, dict):
        return AssistantConfig()
    return AssistantConfig(*(str(data.get(k) or "") for k in ("provider", "base_url", "model", "api_key")))


class ConfigError(ValueError):
    """The settings cannot be saved. The message is for the owner."""


def save(
    token_dir: Path, *, provider: str, base_url: str | None, model: str, api_key: str | None,
) -> AssistantConfig:
    """Write the settings. `api_key` None keeps the one already saved; "" clears it."""
    preset = _BY_ID.get(provider)
    if preset is None:
        raise ConfigError("choose a provider from the list")
    url = (base_url or "").strip() or preset.base_url
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ConfigError("the address must start with http:// or https://")
    if parsed.scheme == "http" and leaves_machine(url):
        raise ConfigError("a model on the internet must use https://, so the key is not sent in the clear")
    model = model.strip()
    if not model:
        raise ConfigError("name the model, as the provider calls it")
    old = load(token_dir)
    key = old.api_key if api_key is None else api_key.strip()
    if provider != old.provider and api_key is None:
        key = ""  # a key belongs to one provider; never hand it to another
    config = AssistantConfig(provider, url.rstrip("/"), model, key)
    token_dir = Path(token_dir)
    token_dir.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"provider": config.provider, "base_url": config.base_url,
                       "model": config.model, "api_key": config.api_key})
    fd = os.open(_path(token_dir), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(body)
    os.chmod(_path(token_dir), 0o600)
    return config


def public(config: AssistantConfig) -> dict[str, Any]:
    """What the page may see: everything but the key."""
    return {
        "configured": config.configured, "provider": config.provider, "base_url": config.base_url,
        "model": config.model, "has_key": bool(config.api_key), "kind": config.kind,
        "leaves_machine": bool(config.base_url) and leaves_machine(config.base_url),
        "presets": [
            {"id": p.id, "label": p.label, "kind": p.kind, "base_url": p.base_url,
             "needs_key": p.needs_key, "note": p.note}
            for p in PRESETS
        ],
    }


class HourlyLimit:
    """At most `n` calls in any rolling hour, so a stuck page cannot run up a bill."""

    def __init__(self, n: int):
        self.n = n
        self._times: list[float] = []
        self._lock = threading.Lock()

    def allow(self) -> bool:
        now = time.monotonic()
        with self._lock:
            self._times = [t for t in self._times if now - t < 3600.0]
            if len(self._times) >= self.n:
                return False
            self._times.append(now)
            return True
