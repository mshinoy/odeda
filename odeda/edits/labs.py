"""Lab results: blood tests and the like, as the athlete's own record.

Numbers and ranges only. Nothing here diagnoses or advises: "above range" means above the
range the lab printed, and nothing more. Results come from a CSV or a short form, never from
reading a report; the report itself can be kept beside its date.

A test is its name (case and spacing ignored) and there is one result per test per day, so
loading the same file twice changes nothing. The reference range is kept as the lab wrote it
and read when needed, so a range this code cannot read is still shown.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Iterable, Mapping

from ..db.store import Store, utcnow

MAX_CSV_CHARS = 1_000_000
MAX_REPORT_BYTES = 15 * 1024 * 1024
TARGET_KINDS = ("max", "min")  # "max" is "under this", "min" is "over this"

_REQUIRED = ("date", "test", "value")
_COLUMNS = (*_REQUIRED, "unit", "reference", "source")
_NUMBER = r"[-+]?\d+(?:\.\d+)?"
_THOUSANDS = re.compile(r"(?<!\d)\d{1,3}(?:,\d{3})+(?!\d)")
_BETWEEN = re.compile(rf"^({_NUMBER})\s*(?:-|–|—|to)\s*({_NUMBER})$")
_BOUND = re.compile(rf"^(<=|>=|<|>|≤|≥|up to)\s*({_NUMBER})$", re.IGNORECASE)


class LabError(ValueError):
    """Something the person can put right, said in their words."""


@dataclass(frozen=True)
class Range:
    low: float | None = None
    high: float | None = None
    #: Whether the bound itself is inside: "<200" leaves 200 out, "70-100" keeps both.
    low_in: bool = True
    high_in: bool = True


def _plain(text: str) -> str:
    return _THOUSANDS.sub(lambda m: m.group(0).replace(",", ""), text.strip())


def parse_reference(text: str | None) -> Range | None:
    """The range a lab printed, or None when it is blank or written some other way."""
    plain = _plain(text or "")
    if m := _BETWEEN.match(plain):
        low, high = float(m[1]), float(m[2])
        return Range(low, high) if low <= high else None
    if m := _BOUND.match(plain):
        sign, number = m[1].lower(), float(m[2])
        if sign in ("<", "<=", "≤", "up to"):
            return Range(high=number, high_in=sign != "<")
        return Range(low=number, low_in=sign != ">")
    return None


def parse_value(text: str) -> float | None:
    """The number in a result, or None for "Negative", "<0.1" and other words."""
    plain = _plain(text)
    if not re.fullmatch(_NUMBER, plain):
        return None
    number = float(plain)
    return number if math.isfinite(number) else None


def status_of(value: float | None, reference: str | None) -> str | None:
    """"low", "in" or "high" against the lab's range; None when that cannot be said."""
    bounds = parse_reference(reference)
    if value is None or bounds is None:
        return None
    if bounds.low is not None and (value < bounds.low or (value == bounds.low and not bounds.low_in)):
        return "low"
    if bounds.high is not None and (value > bounds.high or (value == bounds.high and not bounds.high_in)):
        return "high"
    return "in"


def _name(text: str) -> str:
    return " ".join((text or "").split())


def _day(text: str) -> str:
    try:
        day = date.fromisoformat((text or "").strip())
    except ValueError:
        raise LabError(f"{text!r} is not a date like 2026-05-31") from None
    # A day of slack: the server's clock can be a time zone behind the person's.
    if day > date.today() + timedelta(days=1):
        raise LabError(f"{day.isoformat()} is in the future")
    return day.isoformat()


def _clean(row: Mapping[str, str]) -> dict[str, Any]:
    """One result, checked. Raises `LabError` saying what is wrong with it."""
    test, value_text = _name(row.get("test", "")), (row.get("value") or "").strip()
    if not test:
        raise LabError("the test has no name")
    if not value_text:
        raise LabError(f"{test} has no value")
    if len(test) > 120 or len(value_text) > 60:
        raise LabError("the test name or value is too long")
    return {
        "day": _day(row.get("date", "")),
        "test": test,
        "value_text": value_text,
        "value": parse_value(value_text),
        "unit": (row.get("unit") or "").strip()[:40],
        "reference": (row.get("reference") or "").strip()[:80],
        "source": (row.get("source") or "").strip()[:200],
    }


_STORED = ("value_text", "value", "unit", "reference", "source")


def _save(store: Store, result: Mapping[str, Any]) -> str:
    """Add or replace the result for its test and day; says which happened."""
    old = store.conn.execute(
        f"SELECT id, {', '.join(_STORED)} FROM lab_results WHERE day = ? AND test = ?",
        (result["day"], result["test"]),
    ).fetchone()
    now = utcnow()
    if old is None:
        columns = ("day", "test", *_STORED)
        store.conn.execute(
            f"INSERT INTO lab_results ({', '.join(columns)}, created_at, updated_at) "
            f"VALUES ({', '.join('?' for _ in columns)}, ?, ?)",
            (*(result[c] for c in columns), now, now),
        )
        return "added"
    if all(old[c] == result[c] for c in _STORED):
        return "unchanged"
    store.conn.execute(
        f"UPDATE lab_results SET {', '.join(f'{c} = ?' for c in _STORED)}, updated_at = ? WHERE id = ?",
        (*(result[c] for c in _STORED), now, old["id"]),
    )
    return "updated"


def import_csv(store: Store, content: str) -> dict[str, int]:
    """Load a CSV with the columns date, test, value and optionally unit, reference, source.

    All or nothing: one bad line and no line is saved, so a half-loaded file never has to be
    worked out afterwards."""
    if len(content) > MAX_CSV_CHARS:
        raise LabError("that file is too large to be a list of lab results")
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    headers = {(h or "").strip().lower(): h for h in reader.fieldnames or []}
    missing = [c for c in _REQUIRED if c not in headers]
    if missing:
        raise LabError(f"the first line must name the columns; missing: {', '.join(missing)}")

    results: list[dict[str, Any]] = []
    seen: dict[tuple[str, str], int] = {}
    try:
        for row in reader:
            cells = {c: row.get(headers[c]) or "" for c in _COLUMNS if c in headers}
            if not any(v.strip() for v in cells.values()):
                continue
            try:
                result = _clean(cells)
                key = (result["day"], result["test"].casefold())
                if key in seen:
                    raise LabError(f"{result['test']} on {result['day']} is also on line {seen[key]}")
            except LabError as exc:
                raise LabError(f"line {reader.line_num}: {exc}") from None
            seen[key] = reader.line_num
            results.append(result)
    except csv.Error as exc:
        raise LabError(f"line {reader.line_num}: {exc}") from None
    if not results:
        raise LabError("the file has no results in it")

    counts = {"added": 0, "updated": 0, "unchanged": 0}
    with store.tx():
        for result in results:
            counts[_save(store, result)] += 1
    return counts


def add_result(store: Store, row: Mapping[str, str]) -> str:
    result = _clean(row)
    with store.tx():
        return _save(store, result)


def delete_result(store: Store, result_id: int) -> None:
    with store.tx() as conn:
        if not conn.execute("DELETE FROM lab_results WHERE id = ?", (result_id,)).rowcount:
            raise LookupError("no such result")


def set_target(store: Store, test: str, kind: str, value: float) -> None:
    """The athlete's own line for a test, in the unit of its latest result."""
    test = _name(test)
    if kind not in TARGET_KINDS:
        raise LabError("a target is either 'max' (under) or 'min' (over)")
    if not math.isfinite(value):
        raise LabError("the target must be a number")
    latest = store.query(
        "SELECT test, unit FROM lab_results WHERE test = ? ORDER BY day DESC LIMIT 1", (test,)
    )
    if not latest:
        raise LookupError(f"there are no results for {test}")
    with store.tx():
        store.upsert("lab_targets", ["test"], {
            "test": latest[0]["test"], "kind": kind, "value": value,
            "unit": latest[0]["unit"], "updated_at": utcnow(),
        })


def clear_target(store: Store, test: str) -> None:
    with store.tx() as conn:
        conn.execute("DELETE FROM lab_targets WHERE test = ?", (_name(test),))


def _same_unit(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


def _decimals(text: str) -> int:
    _, _, fraction = _plain(text).partition(".")
    return len(fraction)


def _change(latest: Mapping[str, Any], previous: Mapping[str, Any] | None) -> float | None:
    """Latest less previous, only when both are numbers in one unit."""
    if previous is None or latest["value"] is None or previous["value"] is None:
        return None
    if not _same_unit(latest["unit"], previous["unit"]):
        return None
    digits = max(_decimals(latest["value_text"]), _decimals(previous["value_text"]))
    return round(latest["value"] - previous["value"], digits)


def _shaped(row: Mapping[str, Any]) -> dict[str, Any]:
    bounds = parse_reference(row["reference"])
    return {
        "id": row["id"], "day": row["day"], "value": row["value"], "value_text": row["value_text"],
        "unit": row["unit"], "reference": row["reference"], "source": row["source"],
        "ref_low": bounds.low if bounds else None, "ref_high": bounds.high if bounds else None,
        "status": status_of(row["value"], row["reference"]),
    }


def tests(store: Store) -> list[dict[str, Any]]:
    """Every test with its history (oldest first), latest, previous, change and target."""
    targets = {r["test"].casefold(): r for r in store.query("SELECT * FROM lab_targets")}
    grouped: dict[str, list[dict[str, Any]]] = {}
    names: dict[str, str] = {}
    for row in store.query("SELECT * FROM lab_results ORDER BY day, id"):
        key = row["test"].casefold()
        names[key] = row["test"]  # the newest spelling wins
        grouped.setdefault(key, []).append(row)

    out = []
    for key in sorted(grouped):
        history = [_shaped(r) for r in grouped[key]]
        latest = history[-1]
        previous = history[-2] if len(history) > 1 else None
        target = targets.get(key)
        out.append({
            "test": names[key],
            "latest": latest,
            "previous": previous,
            "change": _change(latest, previous),
            # A target set in another unit would draw a line that means nothing.
            "target": {"kind": target["kind"], "value": target["value"], "unit": target["unit"]}
            if target and _same_unit(target["unit"], latest["unit"]) else None,
            # ECG readings are kept and listed; they are not charted yet.
            "charted": not key.startswith("ecg") and any(r["value"] is not None for r in history),
            "results": history,
        })
    return out


# -- reports ----------------------------------------------------------------------------------


def _content_type(data: bytes) -> str | None:
    """What the file is by its first bytes, whatever it is called."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"mif1", b"heif"):
        return "image/heic"
    return None


def add_report(store: Store, day: str, filename: str, data: bytes) -> int:
    """Keep a report file beside its date. The same file on the same date is kept once."""
    day = _day(day)
    if len(data) > MAX_REPORT_BYTES:
        raise LabError("that file is larger than 15 MB")
    content_type = _content_type(data)
    if content_type is None:
        raise LabError("a report is a PDF or a picture (PNG, JPEG, WEBP or HEIC)")
    name = re.sub(r'[\x00-\x1f"\\/]', "_", filename.strip())[-120:] or "report"
    digest = hashlib.sha256(data).hexdigest()
    with store.tx() as conn:
        conn.execute(
            "INSERT INTO lab_reports (day, filename, content_type, size, sha256, data, added_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (day, sha256) DO NOTHING",
            (day, name, content_type, len(data), digest, data, utcnow()),
        )
        row = conn.execute(
            "SELECT id FROM lab_reports WHERE day = ? AND sha256 = ?", (day, digest)
        ).fetchone()
    return int(row["id"])


def reports(store: Store) -> list[dict[str, Any]]:
    return store.query(
        "SELECT id, day, filename, content_type, size FROM lab_reports ORDER BY day DESC, filename"
    )


def report_file(store: Store, report_id: int) -> tuple[str, str, bytes]:
    rows = store.query(
        "SELECT filename, content_type, data FROM lab_reports WHERE id = ?", (report_id,)
    )
    if not rows:
        raise LookupError("no such report")
    return rows[0]["filename"], rows[0]["content_type"], bytes(rows[0]["data"])


def delete_report(store: Store, report_id: int) -> None:
    with store.tx() as conn:
        if not conn.execute("DELETE FROM lab_reports WHERE id = ?", (report_id,)).rowcount:
            raise LookupError("no such report")


# -- made-up results, for the demo ------------------------------------------------------------

#: (test, unit, reference, values oldest first). Invented; nobody's blood.
_DEMO = (
    ("LDL cholesterol", "mg/dL", "<130", (128, 121, 108, 96)),
    ("HDL cholesterol", "mg/dL", "40-60", (44, 47, 52, 55)),
    ("Total cholesterol", "mg/dL", "<200", (206, 198, 186, 172)),
    ("Triglycerides", "mg/dL", "<150", (160, 132, 118, 101)),
    ("Haemoglobin", "g/dL", "13.0-17.0", (14.9, 14.6, 14.2, 14.8)),
    ("Ferritin", "ng/mL", "30-400", (58, 41, 27, 46)),
    ("Vitamin D", "ng/mL", "30-100", (19, 26, 34, 38)),
    ("Fasting glucose", "mg/dL", "70-100", (97, 94, 92, 90)),
)


def seed_demo(store: Store, end: date) -> int:
    """Four made-up reports, six months apart. Does nothing beside results already there."""
    if store.scalar("SELECT COUNT(*) FROM lab_results"):
        return 0
    days = [(end - timedelta(days=183 * back + 20)).isoformat() for back in (3, 2, 1, 0)]
    rows: Iterable[dict[str, str]] = [
        {"date": day, "test": test, "value": str(value), "unit": unit,
         "reference": reference, "source": "Made-up demo data"}
        for test, unit, reference, values in _DEMO
        for day, value in zip(days, values)
    ]
    with store.tx():
        for row in rows:
            _save(store, _clean(row))
        _save(store, _clean({
            "date": days[-1], "test": "ECG heart rate", "value": "52", "unit": "bpm",
            "source": "Made-up demo data",
        }))
    set_target(store, "LDL cholesterol", "max", 100)
    set_target(store, "Vitamin D", "min", 40)
    return len(_DEMO) + 1
