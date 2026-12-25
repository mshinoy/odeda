#!/usr/bin/env python3
"""Who visits odeda.run: a plain summary of the edge's visit log. Nothing leaves this machine.

    python3 scripts/demo-stats.py                  # last 14 days, from deploy/demo/logs/
    python3 scripts/demo-stats.py --days 30
    python3 scripts/demo-stats.py --exclude-ip 203.0.113.7 --exclude-ip 2001:db8::1   # your own
    python3 scripts/demo-stats.py --logs /path/to/dir-or-file ...

Reads the tab-separated `visits` log that deploy/demo/nginx.conf.template writes (time, address,
country, method, path, status, bytes, referrer, user agent). Counts only real-looking people:
bots (by user agent), scanners (probes for wp-admin and the like, anything answered 404) and
requests for static files are left out (map requests are not logged at all). A **visitor** is a distinct address that loaded
the app; one who then opened at least `--explorer` different data endpoints **explored** it.
Addresses are counted, not stored anywhere new: the log already holds them, for 90 days.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

BOT = re.compile(
    r"bot|crawl|spider|slurp|curl|wget|python|go-http|java/|okhttp|libwww|scan|monitor|uptime|"
    r"headless|preview|fetch|check|probe|httpclient|axios|node-fetch|facebookexternalhit|"
    r"cloudflare|lighthouse|pingdom|phantom",
    re.IGNORECASE,
)
SCANNER = re.compile(
    r"wp-|wordpress|xmlrpc|\.php|\.env|\.git|phpmyadmin|admin|cgi-bin|/vendor/|/actuator|"
    r"\.aspx?|\.cfg|\.ya?ml|\.sql|\.bak|/login|/setup|/shell|boaform|/\.", re.IGNORECASE)
STATIC = re.compile(r"^/(assets/|mapbox/)|\.(js|css|map|png|jpe?g|svg|ico|woff2?|webp|gif|txt|json|webmanifest)$")
ID = re.compile(r"/[0-9a-f]{8,}(?=/|$)|/\d+(?=/|$)|/[0-9]{4}-[0-9]{2}-[0-9]{2}(?=/|$)")


class Hit:
    __slots__ = ("when", "ip", "country", "method", "path", "status", "referrer", "agent")

    def __init__(self, f: list[str]):
        self.when = datetime.fromisoformat(f[0])
        self.ip, self.country, self.method, self.path = f[1] or "-", f[2] or "-", f[3], f[4]
        self.status = int(f[5])
        self.referrer, self.agent = f[7], f[8]


def read(paths: list[Path]):
    files: list[Path] = []
    for p in paths:
        files += sorted(p.glob("access.log*")) if p.is_dir() else [p]
    for fp in files:
        with open(fp, errors="replace") as fh:
            for line in fh:
                f = line.rstrip("\n").split("\t")
                if len(f) < 9:
                    continue
                try:
                    yield Hit(f)
                except ValueError:
                    continue


def keep(h: Hit, exclude: set[str]) -> bool:
    return (
        h.ip not in exclude
        and h.status < 400
        and h.agent not in ("", "-")
        and not BOT.search(h.agent)
        and not SCANNER.search(h.path)
    )


def endpoint(path: str) -> str:
    return ID.sub("/:id", path)


def summarise(hits, days: int, exclude: set[str], explorer: int, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    visitors: dict[str, set[str]] = defaultdict(set)      # day -> addresses that loaded the app
    explored: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    loads: Counter[str] = Counter()
    countries: Counter[str] = Counter()
    referrers: Counter[str] = Counter()
    views: Counter[str] = Counter()
    seen_ip: dict[str, str] = {}
    for h in hits:
        if h.when < since or not keep(h, exclude):
            continue
        day = h.when.astimezone().date().isoformat()
        if h.method == "GET" and h.path == "/":
            visitors[day].add(h.ip)
            loads[day] += 1
            if h.ip not in seen_ip:
                seen_ip[h.ip] = h.country
                countries[h.country] += 1
            ref = re.sub(r"^https?://", "", h.referrer).split("/")[0].lower()
            if ref and ref != "-" and "odeda.run" not in ref:
                referrers[ref] += 1
        elif h.path.startswith("/api/") and h.path != "/api/config" and not STATIC.search(h.path):
            ep = endpoint(h.path)
            explored[day][h.ip].add(ep)
            views[ep] += 1
    rows = []
    for day in sorted(set(visitors) | set(explored)):
        v = visitors.get(day, set())
        e = {ip for ip, eps in explored.get(day, {}).items() if len(eps) >= explorer}
        rows.append({"day": day, "visitors": len(v), "loads": loads[day], "explored": len(e & v) if v else len(e)})
    return {
        "days": rows, "countries": countries.most_common(8), "referrers": referrers.most_common(8),
        "views": views.most_common(10),
        "visitors_total": len(set().union(*visitors.values())) if visitors else 0,
    }


def render(s: dict, days: int) -> str:
    out = [f"odeda.run, last {days} days (bots and scanners left out)", ""]
    out.append(f"{'day':<12}{'visitors':>9}{'page loads':>12}{'explored':>10}")
    for r in s["days"]:
        out.append(f"{r['day']:<12}{r['visitors']:>9}{r['loads']:>12}{r['explored']:>10}")
    out.append(f"\nDistinct visitors in the period: {s['visitors_total']}")
    for title, key in (("Countries (by first visit)", "countries"), ("Came from", "referrers"),
                       ("Most opened data (what people looked at)", "views")):
        out.append(f"\n{title}")
        out += [f"  {n:>5}  {k}" for k, n in s[key]] or ["  none yet"]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--logs", type=Path, nargs="*", default=[Path(__file__).resolve().parent.parent / "deploy/demo/logs"])
    ap.add_argument("--exclude-ip", action="append", default=[], help="an address to leave out (yours)")
    ap.add_argument("--explorer", type=int, default=5, help="data endpoints opened to count as exploring")
    a = ap.parse_args(argv)
    if not any(p.exists() for p in a.logs):
        print("No visit log yet. Start the edge with the log mount (deploy/demo/README.md).", file=sys.stderr)
        return 1
    print(render(summarise(read(a.logs), a.days, set(a.exclude_ip), a.explorer), a.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
