"""scripts/demo-stats.py: counts people, not bots, scanners or map tiles."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

_spec = importlib.util.spec_from_file_location("demo_stats", Path(__file__).parent.parent / "scripts/demo-stats.py")
ds = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ds)

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
CHROME = "Mozilla/5.0 (Windows NT 10.0) Chrome/122.0 Safari/537.36"


def line(ip, path, *, status=200, agent=CHROME, ref="-", country="QA", method="GET", t="2026-12-04T10:00:00+00:00"):
    return "\t".join([t, ip, country, method, path, str(status), "100", ref, agent])


def run(tmp_path, lines, **kw):
    f = tmp_path / "access.log"
    f.write_text("\n".join(lines) + "\n")
    return ds.summarise(ds.read([f]), 14, set(kw.get("exclude", ())), kw.get("explorer", 3), now=NOW)


def test_counts_a_visitor_and_who_explored(tmp_path):
    lines = [line("1.1.1.1", "/", ref="https://news.ycombinator.com/item?id=1"), line("2.2.2.2", "/")]
    lines += [line("1.1.1.1", f"/api/{p}") for p in ("overview", "activities", "health/trend")]
    s = run(tmp_path, lines)
    day = s["days"][0]
    assert (day["visitors"], day["loads"], day["explored"]) == (2, 2, 1)
    assert s["referrers"] == [("news.ycombinator.com", 1)]


def test_leaves_out_bots_scanners_misses_and_own_address(tmp_path):
    lines = [
        line("3.3.3.3", "/", agent="Googlebot/2.1"),
        line("4.4.4.4", "/wp-admin/install.php", agent=CHROME),
        line("5.5.5.5", "/", status=404),
        line("6.6.6.6", "/", agent="python-requests/2.31"),
        line("7.7.7.7", "/"),
    ]
    assert run(tmp_path, lines, exclude={"7.7.7.7"})["visitors_total"] == 0


def test_ids_are_folded_so_endpoints_group(tmp_path):
    lines = [line("1.1.1.1", "/"), line("1.1.1.1", "/api/activities/123"), line("1.1.1.1", "/api/activities/456")]
    assert run(tmp_path, lines)["views"] == [("/api/activities/:id", 2)]


def test_old_lines_and_short_lines_are_ignored(tmp_path):
    lines = [line("1.1.1.1", "/", t="2026-10-01T10:00:00+00:00"), "garbage"]
    assert run(tmp_path, lines)["visitors_total"] == 0
