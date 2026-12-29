"""The assistant's conversation: ask a model, let it call the read-only functions, answer.

The loop is short on purpose. The model may call the tools in `tools.py` a few times; each
result goes back to it as text; it then answers. The code runs every tool and does every
sum, and the reply lists the tools that were called, so a number in it can be traced.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any, Sequence

from .. import basics as basics_mod
from .. import units as units_mod
from . import tools
from .llm import Adapter, LLMError

MAX_STEPS = 10
MAX_HISTORY = 24
MAX_MESSAGE_CHARS = 4000
#: A tool result is cut here, and says so, so one huge result cannot fill the prompt.
MAX_TOOL_CHARS = 24000

SYSTEM = """You are the assistant inside Odeda, a self-hosted app that holds one athlete's training and health history. Today is {today}.

Answer only from the tools. Call them to look things up; never guess a number, and never do arithmetic yourself that a tool already gives you. Quote the figures a tool returned, in plain units, and say which tool each came from.

When asked why something changed, compare the periods with compare_periods and look at pace, heart rate, efficiency, weight, volume, heat and rest together. Treat any cause as a hypothesis, not a diagnosis: say what moved, what did not, how many runs and readings each side rests on, and what the data cannot tell. If a period has little data, say so first.

When asked what to improve, work from the data you have for that sport. If rides or swims are few, say you cannot judge them. You are not a coach or a doctor: do not give medical advice, and tell the athlete to see a professional about pain, injury or health worries.

Choosing a function:
- How a run went: activity_detail (no id means the latest), then activity_intervals, then similar_activities to say whether it was good or bad for this athlete. find_activities gives ids.
- Intervals: if the watch ran a structured workout, each lap is judged against its targets. If it did not, there is no plan to be faithful to: the stretches come from the speed stream, so describe them (how many, how long, how even, whether they faded) and ask what was intended instead of assuming.
- How something changed: activity_series (filter by distance or heart rate to compare like with like; pace at the same heart rate is the fitness signal), hr_zone_mix, efforts_over_time, compare_periods.
- Recovery and body: recovery_detail, readiness_now, health_trend, body_trend. Goal and plan: race_outlook, race_weather, plan_upcoming, plan_status, catchup_path (a suggested path to race day: call it for 'what should I run to be ready', and say it is a suggestion).
- Blood tests and other lab results: lab_results. Give values, ranges, changes and their own targets as recorded; do not interpret them medically.
- A question none of these answers: describe_data, then one run_query SELECT. Prefer the functions: their numbers are already checked.
Missing sleep, HRV or heart-rate-zone data is common; say what is missing instead of filling it in.

Keep answers short and concrete."""


class ChatError(ValueError):
    """The request cannot be answered. The message is for the owner."""


def clean_history(raw: Sequence[Any]) -> list[dict[str, Any]]:
    """The visible conversation, checked: user and assistant text only, bounded."""
    messages: list[dict[str, Any]] = []
    for item in raw:
        role = getattr(item, "role", None) or (item.get("role") if isinstance(item, dict) else None)
        content = getattr(item, "content", None)
        if content is None and isinstance(item, dict):
            content = item.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
            raise ChatError("each message needs a role (user or assistant) and some text")
        if len(content) > MAX_MESSAGE_CHARS:
            raise ChatError(f"a message is limited to {MAX_MESSAGE_CHARS} characters")
        messages.append({"role": role, "content": content})
    if not messages or messages[-1]["role"] != "user":
        raise ChatError("the last message must be yours")
    return messages[-MAX_HISTORY:]


def _result_text(out: dict[str, Any]) -> str:
    text = json.dumps(out["result"], default=str) if "error" not in out else f"error: {out['error']}"
    if len(text) > MAX_TOOL_CHARS:
        text = text[:MAX_TOOL_CHARS] + " ...[cut: too long; ask for a narrower window]"
    return text


def run(store, adapter: Adapter, history: Sequence[Any], today: date | None = None) -> dict[str, Any]:
    """Answer the last message. Returns the answer and the tools that were called."""
    messages = clean_history(history)
    system = SYSTEM.format(today=(today or date.today()).isoformat())
    # Metric adds nothing: the tools already speak kilometres.
    system += units_mod.prompt_note(basics_mod.current_units(store))
    specs = tools.specs()
    used: list[dict[str, Any]] = []
    for _ in range(MAX_STEPS):
        turn = adapter.step(system, messages, specs)
        if not turn.tool_calls:
            answer = turn.text.strip()
            if not answer:
                raise LLMError("the model sent no answer")
            return {"answer": answer, "tools_used": used}
        messages.append({"role": "assistant", "content": turn.text, "tool_calls": turn.tool_calls})
        for call in turn.tool_calls:
            out = tools.call(store, call.name, call.args)
            used.append({"tool": call.name, "args": call.args,
                         "error": out.get("error") if "error" in out else None})
            messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name,
                             "content": _result_text(out)})
    # Out of steps: ask once more with no tools, so it answers with what it has.
    turn = adapter.step(system, messages, [])
    answer = turn.text.strip()
    if not answer:
        raise LLMError("the model did not finish; try a narrower question")
    return {"answer": answer, "tools_used": used}
