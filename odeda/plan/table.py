"""A plan from a pasted table: weeks down the side, the seven weekdays across.

This is the other half of "bring your own plan". The calendar says when and where; a plan
says how much. The owner pastes the table of a plan they follow (Hal Higdon's, for one),
and this module reads it, decides which of the owner's days each session lands on, and
says plainly what it could not read.

Nothing here touches the database. `build` takes text and a few choices and returns what
the plan would be: the sessions with their days, the weekday map, and every cell it was
unsure of. The caller previews that to the owner and, if it is accepted, writes it.

**Three rules carried over from the calendar parser.**

* *A distance needs a unit.* `4.8 km run`, `3 mi run`, not `4.8 run`. A bare number is
  unreadable here, on purpose, since a guess would put a wrong number into every week.
* *An unreadable cell is a hole, not a guess.* It is listed, and the plan is only accepted
  if holes are few.
* *Rest is the absence of a session.* A rest cell stores nothing, so the plan never
  claims a day on which the owner might lift or ride for the calendar's sake.

**Where sessions land ("fit the plan to my week").** Each column of the plan has a role
(the long run, a run, run-or-cross, a cross session). The owner's usual week is read from
the calendar's pattern and the long run goes on their long-run day, the other runs on
their other run days in order, a cross session on a ride or swim day. What cannot be
placed is put on the nearest free day and flagged, to be fixed by hand.
"""

from __future__ import annotations

import csv
import io
import re
import statistics
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Any, Collection, Mapping, Sequence

from .. import units as units_mod

#: The plan's sports. `cross` is any endurance activity that is not a run: a ride, a swim,
#: a walk. It is the plan's word, and the matcher turns it into those.
SPORT_RUN = "running"
SPORT_CROSS = "cross"
SPORT_RIDE = "cycling"
SPORT_SWIM = "swimming"
SPORT_WALK = "walking"
SPORT_GYM = "strength"

WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_WEEKDAY_ALIASES = {
    "mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1, "wed": 2, "wednesday": 2,
    "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "fri": 4, "friday": 4,
    "sat": 5, "saturday": 5, "sun": 6, "sunday": 6,
}

HALF_MARATHON_M = 21097.5
MARATHON_M = 42195.0
MILE_M = units_mod.METRES_PER_MILE

#: A plan is a few dozen weeks of seven cells. Anything near this is not a plan.
MAX_WEEKS = 60
MAX_CELL_CHARS = 200
#: More unreadable cells than this share and the plan is refused, not just flagged.
MAX_UNREADABLE_SHARE = 0.25
#: A run longer than this, or a session longer than this, is a mistake in the table.
SANE_RUN_M = 60_000.0
SANE_DURATION_S = 8 * 3600.0


class PlanTableError(ValueError):
    """The text cannot be used as a plan. The message is for the owner."""


@dataclass(frozen=True)
class Cell:
    """What one cell of the table asks for."""

    text: str
    sport: str
    kind: str | None = None
    min_m: float | None = None
    max_m: float | None = None
    duration_s: float | None = None
    optional: bool = False
    #: A cross session counts in place of a run ("3.2 km run or cross").
    alt_cross: bool = False

    @property
    def distance_m(self) -> float | None:
        if self.min_m is None:
            return None
        return self.min_m if self.max_m is None else (self.min_m + self.max_m) / 2.0


@dataclass(frozen=True)
class Unreadable:
    week: int
    weekday: int
    text: str
    why: str


@dataclass
class Grid:
    """The table as read: a cell per (week, weekday) that holds a session, and the holes."""

    weeks: int
    cells: dict[tuple[int, int], Cell]
    unreadable: list[Unreadable] = field(default_factory=list)
    #: Further sessions on the same day (a swim and a run; a bike then a run), in order.
    extra: dict[tuple[int, int], list[Cell]] = field(default_factory=dict)
    #: Set when the table carries real dates: the plan then keeps its own days, and the
    #: race date does not move the weeks.
    week1_monday: date | None = None

    def all_cells(self) -> list[tuple[int, int, int, Cell]]:
        """Every session as (week, weekday, order in the day, cell)."""
        out = [(w, wd, 0, c) for (w, wd), c in self.cells.items()]
        out += [(w, wd, i, c) for (w, wd), cs in self.extra.items() for i, c in enumerate(cs, 1)]
        return sorted(out, key=lambda t: t[:3])


# ---------------------------------------------------------------------------
# Reading the paste
# ---------------------------------------------------------------------------


def _split(line: str) -> list[str]:
    """A row of the paste as cells: tabs first (a table copied from a page), then commas."""
    if "\t" in line:
        return [c.strip() for c in line.split("\t")]
    if "," in line:
        return [c.strip().strip('"') for c in line.split(",")]
    return [c.strip() for c in re.split(r"\s{2,}", line)]


_WEEK_ROW = re.compile(r"^\s*(?:week\s*)?(\d{1,2})\b", re.IGNORECASE)


def read_grid(text: str) -> Grid:
    """Read the weeks of a pasted table.

    The header row (`Week Mon Tue ...`) is optional. A week row starts with its number
    and holds seven cells, Monday to Sunday. Reading **stops at the first line that is
    not the next week**, since a pasted web page carries its menu and its links after the
    table, and nothing there is a plan.
    """
    if len(text) > 200_000:
        raise PlanTableError("that is too much text to be a training plan")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise PlanTableError("paste the plan's table first")

    columns = list(range(7))
    cells: dict[tuple[int, int], Cell] = {}
    extra: dict[tuple[int, int], list[Cell]] = {}
    unreadable: list[Unreadable] = []
    expected = 1
    started = False
    for line in lines:
        parts = _split(line)
        header = [_WEEKDAY_ALIASES.get(p.lower().rstrip(".")) for p in parts]
        if not started and sum(h is not None for h in header) >= 5:
            # The header names the weekday order; Monday first is the usual one.
            named = [h for h in header if h is not None]
            columns = named[:7]
            continue
        m = _WEEK_ROW.match(parts[0]) if parts else None
        if m is None or int(m.group(1)) != expected:
            if started:
                break  # the table is over; what follows is the page around it
            continue
        week = int(m.group(1))
        raw = parts[1:8]
        if len(raw) < 7:
            raise PlanTableError(
                f"week {week} has {len(raw)} days; a week has seven, Monday to Sunday"
            )
        for weekday, text_cell in zip(columns, raw):
            _put(cells, extra, unreadable, week, weekday, text_cell)
        started = True
        expected += 1
        if week > MAX_WEEKS:
            raise PlanTableError(f"a plan is under {MAX_WEEKS} weeks")
    if not started:
        raise PlanTableError(
            "no weeks found: each row should start with the week number, then seven days"
        )
    return Grid(weeks=expected - 1, cells=cells, unreadable=unreadable, extra=extra)


#: Where one cell holds several sessions: "Swim 1200 m + Run 35 min", "Bike 90 min then run 20 min".
_PARTS = re.compile(r"\s\+\s|\s*;\s*|\bthen\b|\bfollowed by\b", re.IGNORECASE)


def parse_sessions(text: str) -> list[Cell] | str | None:
    """The sessions of one cell: none for a rest day, a list, or why it cannot be read.

    One unreadable part makes the whole cell unreadable: a brick read as only its bike
    would quietly lose the run.
    """
    raw = " ".join(text.split())
    if len(raw) > MAX_CELL_CHARS:
        return "that cell is far too long to be one session"
    pieces = [p.strip() for p in _PARTS.split(raw) if p.strip()]
    if len(pieces) > 4:
        return "that is more than four sessions in a day; check it"
    out: list[Cell] = []
    for piece in pieces or [raw]:
        parsed = parse_cell(piece)
        if parsed is None:
            continue
        if isinstance(parsed, str):
            return parsed if len(pieces) < 2 else f"{parsed} (in \"{piece}\")"
        out.append(parsed)
    return out or None


def _put(
    cells: dict[tuple[int, int], Cell], extra: dict[tuple[int, int], list[Cell]],
    unreadable: list[Unreadable], week: int, weekday: int, text: str,
) -> None:
    parsed = parse_sessions(text)
    if parsed is None:
        return
    if isinstance(parsed, str):
        unreadable.append(Unreadable(week, weekday, text, parsed))
        return
    key = (week, weekday)
    for cell in parsed:
        if key not in cells:
            cells[key] = cell
        else:
            extra.setdefault(key, []).append(cell)


# ---------------------------------------------------------------------------
# Reading a file: one row per session, or one row per dated workout
# ---------------------------------------------------------------------------

def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


_WEEK_COLS = {"week"}
_DAY_COLS = {"day", "weekday", "dayofweek"}
_DATE_COLS = {"date", "startdatelocal", "startdate", "workoutday", "plannedstartdate", "day"}
_TEXT_COLS = ("session", "workout", "text", "title", "name", "workouttitle", "summary")
_NOTE_COLS = ("description", "workoutdescription", "notes", "note", "comments")
_SPORT_COLS = ("sport", "type", "workouttype", "category", "activitytype")
#: A measure column says its unit in its name: a bare "duration" could be minutes or seconds,
#: and a guess would put a wrong number into every week.
_MEASURES: tuple[tuple[str, float, str], ...] = (
    ("durationmin", 60.0, "d"), ("durationminutes", 60.0, "d"), ("minutes", 60.0, "d"),
    ("durations", 1.0, "d"), ("durationsec", 1.0, "d"), ("movingtime", 1.0, "d"),
    ("durationh", 3600.0, "d"), ("hours", 3600.0, "d"), ("plannedduration", 3600.0, "d"),
    ("distancem", 1.0, "m"),
    ("planneddistanceinmeters", 1.0, "m"), ("distancekm", 1000.0, "m"),
    ("distancemi", MILE_M, "m"),
)


def _rows(text: str) -> list[list[str]]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    delimiter = "\t" if "\t" in lines[0] else ";" if lines[0].count(";") > lines[0].count(",") else ","
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter)]


def _header_index(first: Sequence[str]) -> dict[str, int]:
    return {_key(c): i for i, c in enumerate(first) if c.strip()}


def looks_like_rows(text: str) -> bool:
    """A file with a header row of session columns, rather than a Higdon-style grid."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return False
    cols = set(_header_index(_rows(lines[0])[0]))
    weekday_cols = {"mon", "tue", "wed", "thu", "fri", "sat", "sun", "monday", "tuesday"}
    if len(cols & weekday_cols) >= 3:
        return False
    has_when = bool(cols & _WEEK_COLS and cols & _DAY_COLS) or bool(cols & (_DATE_COLS - {"day"}))
    has_what = bool(cols & set(_TEXT_COLS) or cols & set(_NOTE_COLS) or cols & {"sport", "unit"})
    return has_when and has_what


def _weekday_of(text: str) -> int | None:
    t = text.strip().lower().rstrip(".")
    if t.isdigit() and 1 <= int(t) <= 7:
        return int(t) - 1  # 1 = Monday, as in ISO
    return _WEEKDAY_ALIASES.get(t)


def _iso_date(text: str) -> date | None:
    m = re.match(r"\s*(\d{4}-\d{2}-\d{2})", text)
    if m is None:
        return None
    try:
        return date.fromisoformat(m.group(1))
    except ValueError:
        return None


def _measure_text(row: Sequence[str], index: Mapping[str, int]) -> str:
    """The row's measure columns as text a cell can read ("35 min", "1200 m"), or ''."""
    for name, factor, kind in _MEASURES:
        i = index.get(name)
        if i is None or i >= len(row) or not row[i].strip():
            continue
        try:
            value = float(row[i].replace(",", "."))
        except ValueError:
            continue
        if value <= 0:
            continue
        if kind == "d":
            return f"{value * factor / 60.0:g} min"
        return f"{value * factor:g} m"
    return ""


def read_rows(text: str) -> Grid:
    """Read a file with one row per session.

    Either `week, day, session` (the week number, the weekday as Mon..Sun or 1..7, and the
    workout as it would be written in a cell), or dated rows (`date, title, ...`) as a
    training-site export has them. Optional `sport`, `unit` and measure columns
    (`duration_min`, `distance_m`, ...) are read too; several rows on one day are several
    sessions. Rows that cannot be read are listed, never guessed.
    """
    if len(text) > 400_000:
        raise PlanTableError("that is too much text to be a training plan")
    rows = _rows(text)
    index = _header_index(rows[0])
    dated = not (index.keys() & _WEEK_COLS and index.keys() & _DAY_COLS)
    date_col = next((index[c] for c in _DATE_COLS - {"day"} if c in index), None)
    if dated and date_col is None:
        date_col = index.get("day")
    text_cols = [index[c] for c in _TEXT_COLS if c in index]
    note_cols = [index[c] for c in _NOTE_COLS if c in index]
    sport_col = next((index[c] for c in _SPORT_COLS if c in index), None)
    amount_col, unit_col = index.get("amount"), index.get("unit")

    def cell_at(row: Sequence[str], i: int | None) -> str:
        return row[i].strip() if i is not None and i < len(row) else ""

    parsed: list[tuple[int | date, int | None, str, str]] = []
    unreadable: list[Unreadable] = []
    for n, row in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in row):
            continue
        what = " ".join(cell_at(row, i) for i in text_cols[:1]).strip()
        if not what:
            what = " ".join(cell_at(row, i) for i in note_cols[:1]).strip()
        if sport_col is not None and what and _sport_of(what) is None:
            what = f"{cell_at(row, sport_col)} {what}"
        elif sport_col is not None and not what:
            what = cell_at(row, sport_col)
        if amount_col is not None and cell_at(row, amount_col):
            if not cell_at(row, unit_col):
                unreadable.append(Unreadable(0, 0, " ".join(row), f"row {n}: an amount needs a unit"))
                continue
            what = f"{what} {cell_at(row, amount_col)} {cell_at(row, unit_col)}".strip()
        elif _REST.match(what) is None and find_distance_m(what)[0] is None and find_duration_s(what) is None:
            measure = _measure_text(row, index)
            if measure:
                what = f"{what} {measure}"
        if dated:
            day = _iso_date(cell_at(row, date_col))
            if day is None:
                unreadable.append(Unreadable(0, 0, " ".join(row), f"row {n}: the date must be written 2026-12-01"))
                continue
            parsed.append((day, None, what, " ".join(row)))
        else:
            week_text = cell_at(row, index["week"])
            weekday = _weekday_of(cell_at(row, next(index[c] for c in _DAY_COLS if c in index)))
            if not week_text.isdigit() or weekday is None:
                unreadable.append(Unreadable(0, 0, " ".join(row), f"row {n}: the week must be a number and the day Mon to Sun"))
                continue
            parsed.append((int(week_text), weekday, what, " ".join(row)))
    if not parsed:
        raise PlanTableError("no sessions found in the file")

    cells: dict[tuple[int, int], Cell] = {}
    extra: dict[tuple[int, int], list[Cell]] = {}
    first_monday: date | None = None
    if dated:
        first_monday = min(monday_of(p[0]) for p in parsed if isinstance(p[0], date))
    top = 0
    for when, weekday, what, original in parsed:
        if isinstance(when, date):
            week = (monday_of(when) - first_monday).days // 7 + 1  # type: ignore[operator]
            wd = when.weekday()
        else:
            week, wd = when, int(weekday)  # type: ignore[arg-type]
        if not 1 <= week <= MAX_WEEKS:
            raise PlanTableError(f"a plan is under {MAX_WEEKS} weeks")
        top = max(top, week)
        _put(cells, extra, unreadable, week, wd, what)
    return Grid(weeks=top, cells=cells, unreadable=unreadable, extra=extra, week1_monday=first_monday)


def read_plan(text: str) -> Grid:
    """Read a pasted or uploaded plan, whichever shape it has."""
    if text.strip() and looks_like_rows(text):
        return read_rows(text)
    return read_grid(text)


# ---------------------------------------------------------------------------
# Reading a cell
# ---------------------------------------------------------------------------

_REST = re.compile(r"^(?:rest|off|day off|-+|–|—)?$", re.IGNORECASE)
_RACE_K = re.compile(r"(\d+(?:\.\d+)?)\s*-?\s*k\b\s*(?:race|run)?", re.IGNORECASE)
_DISTANCE = re.compile(
    r"(?P<lo>\d+(?:\.\d+)?)\s*(?:[-–—]\s*(?P<hi>\d+(?:\.\d+)?))?\s*"
    r"(?P<unit>km|kilometres?|kilometers?|k|miles?|mi|m)\b(?![a-z])",
    re.IGNORECASE,
)
_DURATION_H = re.compile(r"(\d+)\s*h(?:ours?|rs?)?\s*(?:(\d+)\s*(?:min|m|')?)?", re.IGNORECASE)
_DURATION_MIN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:min(?:ute)?s?|')", re.IGNORECASE)

_SPORT_WORDS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"\b{w}\b", re.IGNORECASE), sport)
    for w, sport in (
        ("run", SPORT_RUN), ("jog", SPORT_RUN), ("cross(?:[- ]?training)?", SPORT_CROSS),
        ("xt", SPORT_CROSS), ("bike", SPORT_RIDE), ("ride", SPORT_RIDE),
        ("cycle", SPORT_RIDE), ("spin", SPORT_RIDE), ("swim", SPORT_SWIM),
        ("walk", SPORT_WALK), ("strength", SPORT_GYM), ("gym", SPORT_GYM),
    )
)


def _metres(value: float, unit: str) -> float:
    u = unit.lower()
    if u in ("km", "k") or u.startswith("kilomet"):
        return value * 1000.0
    if u in ("mi",) or u.startswith("mile"):
        return value * MILE_M
    return value


def find_distance_m(text: str) -> tuple[float | None, float | None]:
    """A distance with its unit, as a range in metres, or (None, None)."""
    m = _DISTANCE.search(text)
    if m is None:
        return None, None
    lo = _metres(float(m.group("lo")), m.group("unit"))
    hi = None if m.group("hi") is None else _metres(float(m.group("hi")), m.group("unit"))
    return lo, hi


def find_duration_s(text: str) -> float | None:
    h = _DURATION_H.search(text)
    if h is not None and re.search(r"\bh(?:ours?|rs?)?\b", text, re.IGNORECASE):
        return int(h.group(1)) * 3600.0 + int(h.group(2) or 0) * 60.0
    m = _DURATION_MIN.search(text)
    return None if m is None else float(m.group(1)) * 60.0


def _sport_of(text: str) -> str | None:
    best: tuple[int, str] | None = None
    for pattern, sport in _SPORT_WORDS:
        found = pattern.search(text)
        if found and (best is None or found.start() < best[0]):
            best = (found.start(), sport)
    return None if best is None else best[1]


def parse_cell(text: str) -> Cell | str | None:
    """None for a rest day, a `Cell` for a session, or a string saying why it is unreadable."""
    raw = " ".join(text.split())
    if len(raw) > MAX_CELL_CHARS:
        return "that cell is far too long to be one session"
    if _REST.match(raw):
        return None
    low = raw.lower()

    # "Rest or easy run": the run is on offer, owed nothing.
    optional = False
    if low.startswith("rest or ") or low.startswith("off or "):
        optional = True
        raw = raw.split(" or ", 1)[1]
        low = raw.lower()

    # Races: by name, so the distance is the race's and not a number read from the title.
    if "race" in low or "marathon" in low:
        return _race(raw, low, optional)

    alt_cross = bool(re.search(r"\bor\s+cross", low))
    if alt_cross:
        raw = re.split(r"\bor\s+cross", raw, flags=re.IGNORECASE)[0].strip()
        low = raw.lower()

    sport = _sport_of(raw)
    lo, hi = find_distance_m(raw)
    duration = find_duration_s(raw) if lo is None else None
    if sport is None:
        if lo is None and duration is None:
            return "no sport, distance or time found in it"
        return "it says how much but not what (a run? a ride?)"
    if lo is None and duration is None and re.search(r"\d", raw):
        # A number with no unit ("5 run"): reading it as a run of no length would lose it.
        return "it has a number but no unit (km, mi or min)"
    if lo is None and duration is None and sport not in (SPORT_RUN, SPORT_GYM):
        return "it names the sport but not how much"
    if lo is not None and lo > SANE_RUN_M and sport == SPORT_RUN:
        return f"a {lo / 1000:.0f} km ({lo / units_mod.METRES_PER_MILE:.0f} mi) run is not believable; check the unit"
    if duration is not None and duration > SANE_DURATION_S:
        return "that is more than eight hours; check the time"
    kind = None
    if "long" in low:
        kind = "long"
    elif "easy" in low or "recovery" in low:
        kind = "easy"
    elif any(w in low for w in ("tempo", "interval", "hill", "pace", "speed")):
        kind = "quality"
    elif sport == SPORT_CROSS:
        kind = "cross"
    return Cell(
        text=raw, sport=sport, kind=kind, min_m=lo, max_m=hi if hi != lo else None,
        duration_s=duration, optional=optional, alt_cross=alt_cross,
    )


def _race(raw: str, low: str, optional: bool) -> Cell | str:
    if "half" in low:
        distance = HALF_MARATHON_M
    elif "marathon" in low:
        distance = MARATHON_M
    else:
        k = _RACE_K.search(raw)
        lo, _ = find_distance_m(raw)
        if k is not None:
            distance = float(k.group(1)) * 1000.0
        elif lo is not None:
            distance = lo
        else:
            distance = None
    return Cell(text=raw, sport=SPORT_RUN, kind="race", min_m=distance, optional=optional)


# ---------------------------------------------------------------------------
# Roles, and fitting the plan to the owner's week
# ---------------------------------------------------------------------------

ROLE_LONG = "long"
ROLE_RUN = "run"
ROLE_RUN_OR_CROSS = "run-or-cross"
ROLE_CROSS = "cross"
ROLE_RACE = "race"
ROLE_GYM = "gym"
#: A column that only ever holds optional runs ("Rest or easy run"): nothing is owed on it.
ROLE_OPTIONAL = "optional-run"


def cell_role(cell: Cell) -> str:
    if cell.kind == "race":
        return ROLE_RACE
    if cell.alt_cross:
        return ROLE_RUN_OR_CROSS
    if cell.sport == SPORT_RUN:
        return ROLE_LONG if cell.kind == "long" else ROLE_RUN
    if cell.sport == SPORT_GYM:
        return ROLE_GYM
    return ROLE_CROSS


def column_roles(grid: Grid) -> dict[int, str]:
    """The role each weekday column of the plan plays, from what it usually holds.

    The long run is not marked in a table like Higdon's: it is the column that most often
    holds the week's longest run. That column then stands for the long run in every week,
    including the race weeks where it holds the race.
    """
    longest: dict[int, int] = {}
    for week in range(1, grid.weeks + 1):
        runs = {
            wd: c.distance_m
            for (w, wd), c in grid.cells.items()
            if w == week and c.sport == SPORT_RUN and c.kind != "race" and c.distance_m
        }
        if len(runs) >= 2:
            top = max(runs, key=lambda wd: runs[wd] or 0.0)
            longest[top] = longest.get(top, 0) + 1
    long_col = max(longest, key=lambda wd: longest[wd]) if longest else None

    out: dict[int, str] = {}
    for wd in range(7):
        held = [cell_role(c) for (w, d), c in sorted(grid.cells.items()) if d == wd]
        if not held:
            continue
        if wd == long_col:
            out[wd] = ROLE_LONG
            continue
        cells_here = [c for (w, d), c in grid.cells.items() if d == wd]
        if all(c.optional and c.kind != "race" for c in cells_here):
            out[wd] = ROLE_OPTIONAL
            continue
        mode = max(set(held), key=held.count)
        # A column that is mostly the race is the long column of a plan with no long run.
        out[wd] = ROLE_RUN if mode == ROLE_LONG else mode
    return out


def _weekday_profile(rows: Sequence[Mapping[str, Any]]) -> dict[int, dict[str, Any]]:
    """What the calendar holds on each weekday, counted by the distinct days it happened on.

    Counting days (not rows) matters: a Monday with a run and a gym session on it is one
    Monday that holds both, and the earlier reading picked one of the two by whatever order
    a set happened to iterate in, so the same calendar gave different weeks in different
    processes. A sport counts as part of the routine when it is on at least half of that
    weekday's days, which also drops a one-off (a single 40 km ride on one Friday).
    """
    days: dict[int, set[str]] = {i: set() for i in range(7)}
    sports: dict[int, dict[str, set[str]]] = {i: {} for i in range(7)}
    longs: dict[int, set[str]] = {i: set() for i in range(7)}
    lengths: dict[int, list[float]] = {i: [] for i in range(7)}
    for r in rows:
        sport = r.get("sport")
        if not sport or sport == "rest":
            continue
        day = str(r["day"])
        wd = date.fromisoformat(day).weekday()
        days[wd].add(day)
        sports[wd].setdefault(sport, set()).add(day)
        if sport == SPORT_RUN:
            lengths[wd].append(float(r.get("planned_min_m") or 0))
            if r.get("kind") == "long":
                longs[wd].add(day)
    out: dict[int, dict[str, Any]] = {}
    for wd in range(7):
        n = len(days[wd])
        if n == 0:
            continue
        present = {sp for sp, d in sports[wd].items() if len(d) * 2 >= n}
        out[wd] = {
            "present": present,
            "long": len(longs[wd]) * 2 >= n and SPORT_RUN in present,
            "length": statistics.mean(lengths[wd]) if lengths[wd] else 0.0,
        }
    return out


def baseline_roles(rows: Sequence[Mapping[str, Any]]) -> dict[int, str]:
    """The owner's usual week from the calendar's sessions: weekday -> role.

    A weekday that holds a run is a run day whatever else is on it, and the long run when
    the calendar says `long` or when it is the weekday with the longest runs. Then a ride
    or swim (a cross day), then the gym. The order is fixed, so the result never depends on
    which row came first.
    """
    out: dict[int, str] = {}
    run_len: dict[int, float] = {}
    for wd, prof in _weekday_profile(rows).items():
        present = prof["present"]
        if SPORT_RUN in present:
            run_len[wd] = prof["length"]
            out[wd] = ROLE_LONG if prof["long"] else ROLE_RUN
        elif present - {SPORT_GYM}:
            out[wd] = ROLE_CROSS
        elif SPORT_GYM in present:
            out[wd] = ROLE_GYM
    if run_len and ROLE_LONG not in out.values():
        out[max(run_len, key=lambda wd: (run_len[wd], -wd))] = ROLE_LONG
    return out


def baseline_gym_days(rows: Sequence[Mapping[str, Any]]) -> set[int]:
    """The weekdays the owner lifts on, even when a run is on them too: a day to avoid when
    something has to be placed on a day of its own."""
    return {
        wd for wd, prof in _weekday_profile(rows).items() if SPORT_GYM in prof["present"]
    }


def fit_layout(
    roles: Mapping[int, str],
    baseline: Mapping[int, str],
    gym_days: Collection[int] = (),
) -> tuple[dict[int, int], dict[int, str]]:
    """Which of the owner's weekdays each plan column lands on, and why where it is a guess.

    Returns `(layout, notes)`: `layout` maps the plan's weekday to the owner's, and `notes`
    holds a short reason for each column that could not be placed on a matching day.
    """
    free = set(range(7))
    layout: dict[int, int] = {}
    notes: dict[int, str] = {}
    avoid = set(gym_days) | {w for w, r in baseline.items() if r == ROLE_GYM}

    def take(columns: list[int], wanted: tuple[str, ...]) -> None:
        for want in wanted:
            slots = sorted(w for w in free if baseline.get(w) == want)
            for col in list(columns):
                if not slots:
                    break
                slot = slots.pop(0)
                layout[col] = slot
                free.discard(slot)
                columns.remove(col)

    cols = sorted(roles)
    take([c for c in cols if roles[c] == ROLE_LONG], (ROLE_LONG, ROLE_RUN))
    take([c for c in cols if roles[c] == ROLE_RUN], (ROLE_RUN,))
    take([c for c in cols if roles[c] == ROLE_RUN_OR_CROSS], (ROLE_CROSS, ROLE_RUN))
    take([c for c in cols if roles[c] == ROLE_CROSS], (ROLE_CROSS,))
    take([c for c in cols if roles[c] == ROLE_GYM], (ROLE_GYM,))

    for col in cols:
        if col in layout:
            continue
        # Nearest free day to where the plan put it, avoiding the owner's gym days.
        pool = sorted(free, key=lambda w: (w in avoid, abs(w - col), w))
        if not pool:
            pool = sorted(range(7), key=lambda w: abs(w - col))
        layout[col] = pool[0]
        free.discard(pool[0])
        what = "optional run" if roles[col] == ROLE_OPTIONAL else f"{roles[col]} day"
        notes[col] = (
            f"no {what} in your week for the plan's "
            f"{WEEKDAY_NAMES[col]}; put on {WEEKDAY_NAMES[pool[0]]}"
        )
    return layout, notes


# ---------------------------------------------------------------------------
# Building the plan
# ---------------------------------------------------------------------------


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


@dataclass(frozen=True)
class Session:
    week: int
    plan_weekday: int
    day: str
    cell: Cell
    role: str
    #: `mapped` (the layout), `nearest` (no matching day) or `race-date` (moved to the race).
    placed: str = "mapped"
    #: 0 for the first session of the day, 1 for the second, and so on.
    order: int = 0


@dataclass
class Built:
    name: str
    weeks: int
    week1_monday: str
    effective_day: str
    sessions: list[Session]
    skipped_before: int
    roles: dict[int, str]
    layout: dict[int, int]
    layout_notes: dict[int, str]
    unreadable: list[Unreadable]
    warnings: list[str]
    goal: dict[str, Any] | None
    refused: str | None = None

    @property
    def sports(self) -> list[str]:
        found = {s.cell.sport for s in self.sessions}
        if SPORT_CROSS in found or any(s.cell.alt_cross for s in self.sessions):
            found.add(SPORT_CROSS)
        return sorted(found)

    @property
    def end_day(self) -> str:
        return max(s.day for s in self.sessions)


def build(
    text: str,
    *,
    name: str,
    effective_day: date,
    race_date: date | None = None,
    week1_monday: date | None = None,
    baseline: Mapping[int, str] | None = None,
    gym_days: Collection[int] = (),
    layout: Mapping[int, int] | None = None,
) -> Built:
    """What the pasted table would become. Writes nothing; raises `PlanTableError` for text
    that is not a plan at all, and sets `refused` for a plan too ragged to accept."""
    grid = read_plan(text)
    n = grid.weeks
    dated = grid.week1_monday is not None
    if dated:
        first = grid.week1_monday  # type: ignore[assignment]
        race_date = None  # the file's own days stand
    elif race_date is not None:
        first = monday_of(race_date) - timedelta(weeks=n - 1)
    elif week1_monday is not None:
        first = monday_of(week1_monday)
    else:
        raise PlanTableError("say when the plan ends (the race date) or when its week 1 starts")

    roles = column_roles(grid)
    notes: dict[int, str] = {}
    if layout:
        mapped = {int(k): int(v) for k, v in layout.items()}
        if any(not 0 <= v <= 6 for v in mapped.values()):
            raise PlanTableError("a weekday in the layout must be between Monday and Sunday")
        # Anything the layout does not mention keeps its own weekday.
        mapped = {wd: mapped.get(wd, wd) for wd in roles}
    elif dated:
        mapped = {wd: wd for wd in range(7)}  # real dates: every session stays on its day
    else:
        mapped, notes = fit_layout(roles, baseline or {}, gym_days)

    items = grid.all_cells()
    race_cells = sorted((wk, wd, i) for wk, wd, i, c in items if c.kind == "race")
    goal_item = race_cells[-1] if race_cells else None
    goal_key = None if goal_item is None else goal_item[:2]

    sessions: list[Session] = []
    skipped = 0
    race_moved = False
    for week, wd, order, cell in items:
        day = first + timedelta(weeks=week - 1, days=mapped.get(wd, wd))
        placed = "nearest" if wd in notes else "mapped"
        if (week, wd, order) == goal_item and race_date is not None and day != race_date:
            day, placed = race_date, "race-date"
            race_moved = True
        if cell.kind == "race" and (week, wd, order) != goal_item:
            cell = replace(cell, optional=True)  # a tune-up race is on offer, not owed
        if roles.get(wd) == ROLE_LONG and cell.sport == SPORT_RUN and cell.kind is None:
            cell = replace(cell, kind="long")  # the long column's runs are the long runs
        if day < effective_day:
            skipped += 1
            continue
        sessions.append(Session(week, wd, day.isoformat(), cell, cell_role(cell), placed, order))

    if not sessions:
        raise PlanTableError(
            f"the plan has no session on or after {effective_day.isoformat()}, so nothing would take over"
        )

    goal = None
    if goal_key is not None:
        gcell = next(c for wk, wd, i, c in items if (wk, wd, i) == goal_item)
        gday = race_date or (first + timedelta(weeks=goal_key[0] - 1, days=mapped.get(goal_key[1], goal_key[1])))
        goal = {"name": gcell.text, "date": gday.isoformat(), "distance_m": gcell.min_m}

    sessions, merged = _merge_same_sport(sessions)
    total_cells = len(items) + len(grid.unreadable)
    warnings = _warnings(grid, race_moved, goal, sessions) + merged
    refused = None
    if total_cells and len(grid.unreadable) / total_cells > MAX_UNREADABLE_SHARE:
        refused = (
            f"{len(grid.unreadable)} of {total_cells} cells could not be read, "
            "which is too many to trust the rest"
        )
    return Built(
        name=name.strip() or "Training plan", weeks=n, week1_monday=first.isoformat(),
        effective_day=effective_day.isoformat(), sessions=sessions, skipped_before=skipped,
        roles=roles, layout=mapped, layout_notes=notes, unreadable=grid.unreadable,
        warnings=warnings, goal=goal, refused=refused,
    )


def _merge_same_sport(sessions: list[Session]) -> tuple[list[Session], list[str]]:
    """Two sessions of one sport on a day are judged as one (the app matches one session per
    sport per day), so their amounts are added. A pair that cannot be added is kept apart
    and said so."""
    out: list[Session] = []
    notes: list[str] = []
    seen: dict[tuple[str, str], int] = {}
    for s in sessions:
        c = s.cell
        key = (s.day, c.sport)
        j = seen.get(key)
        if j is None or c.kind == "race":
            seen[key] = len(out)
            out.append(s)
            continue
        base = out[j].cell
        if base.min_m is not None and c.min_m is not None:
            merged = replace(base, min_m=base.min_m + c.min_m, max_m=None,
                             text=f"{base.text} + {c.text}", optional=base.optional and c.optional)
        elif base.duration_s is not None and c.duration_s is not None and base.min_m is None and c.min_m is None:
            merged = replace(base, duration_s=base.duration_s + c.duration_s,
                             text=f"{base.text} + {c.text}", optional=base.optional and c.optional)
        else:
            out.append(s)
            notes.append(f"two {c.sport} sessions on {s.day} are measured differently, so only the first is judged")
            continue
        out[j] = replace(out[j], cell=merged)
        notes.append(f"two {c.sport} sessions on {s.day} were added into one, since the app judges one per sport per day")
    return out, notes


def _warnings(
    grid: Grid, race_moved: bool, goal: dict[str, Any] | None, sessions: Sequence[Session],
) -> list[str]:
    out: list[str] = []
    if grid.weeks < 4:
        out.append(f"only {grid.weeks} weeks: is that the whole plan?")
    last_week_cells = [c for w, _, _, c in grid.all_cells() if w == grid.weeks]
    if goal is None:
        out.append("no race in the plan, so there is no goal race and no countdown")
    elif not any(c.kind == "race" for c in last_week_cells):
        out.append("the plan's last race is not in its last week: check the weeks are all there")
    if race_moved:
        out.append("the race was moved to your race date: its weekday in the plan is a different one")
    tune_ups = [s for s in sessions if s.cell.kind == "race" and s.cell.optional]
    if tune_ups:
        out.append(
            f"{len(tune_ups)} tune-up race{'s' if len(tune_ups) > 1 else ''} "
            "(" + ", ".join(f"{s.cell.text} on {s.day}" for s in tune_ups) + "): "
            "kept as optional, so skipping one is not a miss"
        )
    if grid.unreadable:
        out.append(f"{len(grid.unreadable)} cell{'s' if len(grid.unreadable) > 1 else ''} not read")
    return out


# ---------------------------------------------------------------------------
# What the owner is shown
# ---------------------------------------------------------------------------


def weekly_summary(built: Built) -> list[dict[str, Any]]:
    weeks: dict[int, dict[str, Any]] = {}
    for s in built.sessions:
        w = weeks.setdefault(
            s.week,
            {"week": s.week, "start": (date.fromisoformat(built.week1_monday)
                                       + timedelta(weeks=s.week - 1)).isoformat(),
             "run_km": 0.0, "cross_min": 0.0, "swim_m": 0, "sessions": 0},
        )
        w["sessions"] += 1
        if s.cell.sport == SPORT_RUN and s.cell.distance_m and s.cell.kind != "race":
            w["run_km"] += s.cell.distance_m / 1000.0
        if s.cell.sport == SPORT_SWIM and s.cell.distance_m:
            w["swim_m"] += s.cell.distance_m
        elif s.cell.sport != SPORT_RUN and s.cell.duration_s:
            w["cross_min"] += s.cell.duration_s / 60.0
    out = sorted(weeks.values(), key=lambda w: w["week"])
    for w in out:
        w["run_km"] = round(w["run_km"], 1)
        w["cross_min"] = round(w["cross_min"])
        w["swim_m"] = round(w["swim_m"])
    return out


def describe(cell: Cell, units=None) -> str:
    """The session as a short line: "Easy run 6.4 km", "Cross 40 min", "Race 21.1 km" (miles
    for someone who chose them: "Easy run 4 mi")."""
    parts = []
    parts.append({"race": "Race", "long": "Long run", "easy": "Easy run"}.get(cell.kind or "", "")
                 or {SPORT_RUN: "Run", SPORT_CROSS: "Cross", SPORT_RIDE: "Ride",
                     SPORT_SWIM: "Swim", SPORT_WALK: "Walk", SPORT_GYM: "Gym"}.get(cell.sport, cell.sport))
    if cell.distance_m:
        shown = units_mod.metres_to_unit(cell.distance_m, units)
        parts.append(f"{shown:.1f}".rstrip("0").rstrip(".") + f" {units_mod.distance_unit(units)}")
    elif cell.duration_s:
        parts.append(f"{cell.duration_s / 60:g} min")
    line = " ".join(parts)
    if cell.alt_cross:
        line += " (or cross)"
    if cell.optional:
        line += " (optional)"
    return line
