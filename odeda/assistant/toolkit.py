"""Shared pieces of the assistant's functions: the `Tool` shape, schemas and small helpers.

Kept apart from the functions so each group of them (`tools`, `activity_tools`, `body_tools`,
`query_tools`) can use these without importing one another.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable, Mapping

from ..analytics import performance as perf

#: Every list a tool returns is capped here, and says when it cut.
MAX_ROWS = 60
RUN_TYPES = ("running", "treadmill_running", "trail_running")
SPORT_TYPES: dict[str, tuple[str, ...]] = {
    "running": RUN_TYPES,
    "cycling": ("cycling", "indoor_cycling"),
    "swimming": ("swimming", "lap_swimming", "open_water_swimming"),
    "walking": ("walking",),
    "strength": ("strength_training", "strength"),
}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    run: Callable[[Any, Mapping[str, Any]], dict[str, Any]]

    def spec(self) -> dict[str, Any]:
        """The tool as a model is told about it (the common JSON-Schema shape)."""
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


def _schema(properties: dict[str, Any], required: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(required),
            "additionalProperties": False}


_DATE = {"type": "string", "description": "A date as 2026-11-30."}
_SPORT = {"type": "string", "enum": sorted(SPORT_TYPES), "description": "The sport."}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(float(value), digits)


def _avg(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _day(text: Any, what: str) -> str:
    try:
        return date.fromisoformat(str(text)).isoformat()
    except ValueError:
        raise ValueError(f"{what} must be a date written 2026-11-30") from None


def _types(sport: str) -> tuple[str, ...]:
    if sport not in SPORT_TYPES:
        raise ValueError(f"sport must be one of {', '.join(sorted(SPORT_TYPES))}")
    return SPORT_TYPES[sport]


def _in(types: tuple[str, ...]) -> str:
    return ", ".join("?" for _ in types)


def _capped(rows: list[Any]) -> tuple[list[Any], bool]:
    return rows[:MAX_ROWS], len(rows) > MAX_ROWS


def _pace(seconds: float | None, metres: float | None) -> float | None:
    if not seconds or not metres:
        return None
    return round(seconds / (metres / 1000.0), 1)


def _clock(seconds: float | None) -> str | None:
    return None if seconds is None else perf.hms(seconds)


