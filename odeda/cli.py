"""Command line: login | sync | fitbit | plan | import-zip | import-fit | seed | serve | backup | doctor | report.

Credential handling rule, enforced here: the password is read with `getpass` from a tty
and passed straight to the Garmin client. It is never an argument, never an environment variable
read by this program, never echoed, and never written anywhere.

Fitbit never asks for a password at all: `fitbit connect` prints a consent URL, the
owner approves it in their own browser, and pastes back a code that is single-use and
expires in ten minutes. The app's own client id and secret are read from the
environment at the point of use.

The training calendar's iCal address is a credential too — it grants read access to the
whole calendar to anyone holding it — so `plan` prints it only masked, and never logs it.
"""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .config import load_settings

log = logging.getLogger("odeda")

GREEN, YELLOW, RED, DIM, BOLD, RESET = (
    "\033[32m", "\033[33m", "\033[31m", "\033[2m", "\033[1m", "\033[0m"
)
STATUS_COLOUR = {"ok": GREEN, "warn": YELLOW, "fail": RED}


def _colour(text: str, code: str, enabled: bool) -> str:
    return f"{code}{text}{RESET}" if enabled else text


def _store():
    from .db.store import Store

    return Store.open(load_settings())


def _emit(data: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, default=str))


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_login(args: argparse.Namespace) -> int:
    from .ingest import connect

    settings = load_settings()

    if args.signin_url:
        print(connect.SIGNIN_URL)
        return 0

    if args.ticket is not None:
        ticket = args.ticket or input("Paste the redirect URL or the ST-… ticket: ")
        try:
            user = connect.login_with_ticket(ticket, settings.token_dir)
        except connect.ConnectError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"Logged in as {user}. Token cache written to {settings.token_dir} (mode 0600).")
        print("Next: odeda backfill --detail-limit 50")
        return 0

    email = args.email or input("Garmin Connect email: ").strip()
    if not sys.stdin.isatty() and not args.allow_non_tty:
        print(
            "Refusing to read a password from a non-tty. Run this in a terminal.",
            file=sys.stderr,
        )
        return 2
    password = getpass.getpass("Garmin Connect password (not stored, not echoed): ")
    try:
        connect.login(email, password, settings.token_dir)
    finally:
        del password  # not a security guarantee, just not leaving it lying around
    user = connect.resume(settings.token_dir)
    print(f"Logged in as {user}. Token cache written to {settings.token_dir} (mode 0600).")
    print("Next: odeda sync --days 540")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    from .ingest import connect

    settings = load_settings()
    end = date.fromisoformat(args.end) if args.end else date.today()
    with _store() as st:
        try:
            user = connect.resume(settings.token_dir)
        except connect.NotAuthenticated as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(f"Syncing as {user}, through {end}. Ctrl-C is safe: every write is committed "
              f"per endpoint.")

        def progress(endpoint: str, detail: str) -> None:
            print(f"  {endpoint:<20} {detail}", end="\r", flush=True)

        results = connect.sync(
            st,
            settings,
            days=args.days,
            end=end,
            endpoints=args.endpoints.split(",") if args.endpoints else None,
            include_activities=not args.no_activities,
            user=user,
            on_progress=progress if not args.quiet else None,
            ignore_watermark=args.full,
        )
        print()
        for r in results:
            print(f"  {r['endpoint']:<20} fetched={r.get('fetched', '-'):<6} "
                  f"written={r.get('written', r.get('zones', 0))}")
        if not args.no_best_efforts:
            from .analytics import performance

            n = performance.rebuild_best_efforts(st)
            print(f"  best efforts rebuilt: {n}")
    _emit(results, args.json)
    return 0


#: Tables `renormalize` rewrites: what `--dry-run` compares before and after.
RENORMALIZE_TABLES = (
    "sleep", "hrv_daily", "daily_wellness", "fitness", "body_composition", "activities",
    "activity_hr_zones", "activity_samples", "activity_laps", "activity_workout_steps",
    "activity_run_walk", "activity_running_summary", "activity_devices", "best_efforts",
    "garmin_scores", "body_battery_events", "hr_zone_settings",
)


def _table_counts(st) -> dict[str, int]:
    have = {r["name"] for r in st.query("SELECT name FROM sqlite_master WHERE type = 'table'")}
    return {t: st.scalar(f"SELECT COUNT(*) FROM {t}") for t in RENORMALIZE_TABLES if t in have}


def cmd_renormalize(args: argparse.Namespace) -> int:
    from .ingest import connect

    if args.dry_run:
        return _renormalize_on_copy(args)
    with _store() as st:
        counts = connect.renormalize(st)
    for k, v in counts.items():
        print(f"  {k:<28} {v}")
    _emit(counts, args.json)
    return 0


def _renormalize_on_copy(args: argparse.Namespace) -> int:
    """Run the whole rebuild on a throwaway copy of the database and report what changed.

    The real database is only read. Nothing is written back and the copy is deleted.
    """
    import dataclasses
    import tempfile
    from pathlib import Path

    from . import backup as backup_mod
    from .db.store import Store
    from .ingest import connect

    settings = load_settings()
    with tempfile.TemporaryDirectory(prefix="odeda-renormalize-") as tmp:
        copy = Path(tmp) / "garmin.db"
        backup_mod._snapshot(settings.db_path, copy)
        trial = dataclasses.replace(settings, db_path=copy)
        with Store.open(trial) as st:
            before = _table_counts(st)
            counts = connect.renormalize(st)
            after = _table_counts(st)
    print("Dry run on a copy; the database was not changed.")
    for k, v in counts.items():
        print(f"  {k:<28} {v}")
    print("Rows before -> after:")
    for t, n in before.items():
        mark = "" if n == after[t] else "   <- changed"
        print(f"  {t:<28} {n} -> {after[t]}{mark}")
    _emit({"counts": counts, "before": before, "after": after}, args.json)
    return 0


def cmd_laps(args: argparse.Namespace) -> int:
    """Fetch the watch's laps for activities that have none, newest first. Resumable."""
    from .ingest import connect
    from .ingest import laps as laps_mod

    settings = load_settings()
    with _store() as st:
        if args.reparse:
            counts = laps_mod.reparse_laps(st)
            print(f"Re-parsed laps for {counts['activities']} activities ({counts['laps']} laps, "
                  f"{counts['workout_steps']} workout steps).")
            _emit(counts, args.json)
            return 0
        try:
            connect.resume(settings.token_dir)
        except connect.NotAuthenticated as exc:
            print(str(exc), file=sys.stderr)
            return 2
        queue = laps_mod.activities_missing_laps(st, args.limit)
        print(f"Fetching laps for {len(queue)} activities. Ctrl-C is safe: each is committed.")
        done = failed = laps = 0
        for i, aid in enumerate(queue, 1):
            try:
                laps += laps_mod.sync_activity_laps(st, aid, connect.fetch)["laps"]
                done += 1
            except connect.ConnectError as exc:
                failed += 1
                print(f"\n  {aid}: {exc}", file=sys.stderr)
            print(f"  {i}/{len(queue)}  {laps} laps", end="\r", flush=True)
        plans = laps_mod.activities_missing_workout(st, args.limit)
        if plans:
            print(f"\nFetching the workout plan for {len(plans)} earlier activities.")
        for i, aid in enumerate(plans, 1):
            try:
                laps_mod.sync_activity_workout(st, aid, connect.fetch)
            except connect.ConnectError as exc:
                failed += 1
                print(f"\n  {aid}: {exc}", file=sys.stderr)
            print(f"  {i}/{len(plans)}", end="\r", flush=True)
    print()
    result = {"activities": done, "laps": laps, "plans": len(plans), "failed": failed}
    print(f"Laps for {done} activities ({laps} laps), {len(plans)} earlier plans, "
          f"{failed} failed.")
    _emit(result, args.json)
    return 0 if not failed else 1


def cmd_import_zip(args: argparse.Namespace) -> int:
    from .ingest import export_zip

    with _store() as st:
        result = export_zip.import_zip(st, args.path)
        from .analytics import performance

        performance.rebuild_best_efforts(st)
    print(f"Scanned {result['members_scanned']} JSON members from {result['zip']}")
    for k, v in sorted(result["written"].items()):
        print(f"  {k:<20} {v}")
    if result["unrecognised_count"]:
        print(f"  {result['unrecognised_count']} documents archived raw but not recognised "
              f"(they are still in raw_documents)")
    _emit(result, args.json)
    return 0


def cmd_import_fit(args: argparse.Namespace) -> int:
    from .ingest import fitfile

    paths: list[Path] = []
    for raw in args.paths:
        p = Path(raw)
        paths.extend(sorted(p.rglob("*.fit")) if p.is_dir() else [p])
    if not paths:
        print("No .fit files found.", file=sys.stderr)
        return 1

    results = []
    with _store() as st:
        for p in paths:
            try:
                results.append(fitfile.import_fit_file(st, p, args.tz_offset))
            except Exception as exc:  # one bad file must not abort a bulk import
                results.append({"file": p.name, "imported": False, "reason": str(exc)})
    ok = sum(1 for r in results if r.get("imported"))
    print(f"Imported {ok}/{len(results)} FIT files")
    for r in results:
        if not r.get("imported"):
            print(f"  skipped {r['file']}: {r.get('reason')}")
    _emit(results, args.json)
    return 0 if ok else 1


def cmd_fitbit(args: argparse.Namespace) -> int:
    """Connect the Fitbit account and pull the weigh-ins the Aria scale writes.

    `connect` is deliberately two steps with a human in the middle: this process opens
    nothing and captures nothing. It prints a URL, the owner approves in a browser they
    already trust, and pastes the address bar back. The authorization code is single-use
    and lives ten minutes, so there is nothing here worth intercepting — and no reason
    for this program to ever see a Fitbit password.
    """
    from .ingest import fitbit as fitbit_mod

    try:
        return _run_fitbit(args)
    except fitbit_mod.FitbitError as exc:
        # Every one of these already says what to do about it. A traceback on top of
        # "your credentials are not set" helps nobody.
        print(str(exc), file=sys.stderr)
        return 1


def _run_fitbit(args: argparse.Namespace) -> int:
    from .ingest import fitbit as fitbit_mod
    from .ingest import fitbit_sync

    settings = load_settings()
    token_dir = settings.token_dir

    if args.action == "status":
        with _store() as st:
            state = fitbit_sync.status(st, token_dir)
        print(f"  credentials configured  {'yes' if state['credentials_configured'] else 'no'}")
        print(f"  connected               {'yes' if state['connected'] else 'no'}"
              + (f"  (user {state['user_id']})" if state["user_id"] else ""))
        print(f"  last synced day         {state['last_synced_day'] or '—'}")
        print(f"  weigh-ins stored        {state['weigh_ins']}"
              + (f"  ({state['first_day']} → {state['last_day']})" if state["weigh_ins"] else ""))
        _emit(state, args.json)
        return 0

    if args.action == "disconnect":
        removed = fitbit_mod.forget_tokens(token_dir)
        print("Fitbit disconnected." if removed else "Fitbit was not connected.")
        _emit({"removed": removed}, args.json)
        return 0

    if args.action == "connect":
        creds = fitbit_mod.Credentials.from_env()
        pending = fitbit_mod.begin_authorization(creds.client_id, args.redirect)
        print("Open this and approve the `weight` permission:\n")
        print(f"  {pending.url}\n")
        pasted = args.code or input("Then paste the address bar you land on: ")
        code = fitbit_mod.extract_code(pasted, pending.state)
        tokens = fitbit_mod.exchange_code(creds, pending, code, fitbit_mod.UrllibTransport())
        fitbit_mod.save_tokens(tokens, token_dir)
        client = fitbit_mod.FitbitClient(creds, tokens, token_dir)
        print(f"Connected as {client.display_name() or tokens.user_id}.")
        _emit({"connected": True, "user_id": tokens.user_id}, args.json)
        return 0

    # sync
    client = fitbit_mod.FitbitClient.resume(token_dir)
    start = date.fromisoformat(args.since) if args.since else None
    end = date.fromisoformat(args.end) if args.end else None
    with _store() as st:
        result = fitbit_sync.sync_body(
            st, client, start=start, end=end,
            echo=None if args.quiet else print,
        )
    print(
        f"{result['state']}: {result['days_written']} weigh-ins from "
        f"{result['weight_points']} weight and {result['body_fat_points']} body-fat "
        f"reading(s), {result['start_day']} → {result['end_day']}"
    )
    if result["state"] == "rate_limited":
        print(f"  Google's per-minute budget is spent. Re-run in {result['retry_after_s']} s; "
              f"it resumes from the watermark.")
    _emit(result, args.json)
    return 0


def cmd_import_fitbit(args: argparse.Namespace) -> int:
    """Load a Fitbit export ZIP. No credential, no rate limit, no network."""
    from .ingest import fitbit_export

    with _store() as st:
        result = fitbit_export.import_fitbit_export(st, args.path)
    print(f"Scanned {result['members_scanned']} members from {result['zip']}")
    print(f"  weigh-ins written   {result['written']}")
    if result["units_found"]:
        print(f"  units in the export {', '.join(result['units_found'])}")
    if result["unrecognised_count"]:
        print(f"  {result['unrecognised_count']} members held no weight data")
    _emit(result, args.json)
    return 0


def cmd_weather(args: argparse.Namespace) -> int:
    """Look up the weather of every outdoor activity that has none, from Open-Meteo."""
    from .ingest import weather as weather_mod

    with _store() as st:
        result = weather_mod.sync_weather(st, cap=args.limit)
    print(result["message"])
    _emit(result, args.json)
    return 0 if result["state"] == "done" else 1


def cmd_race_weather(args: argparse.Namespace) -> int:
    """Fetch the goal race's weather now: typical conditions, and the forecast when in reach."""
    from .analytics import race_weather as race_weather_mod

    with _store() as st:
        result = race_weather_mod.refresh(st)
        shown = race_weather_mod.compute_race_weather(st)
    print(result["message"])
    _emit(shown if args.json else result, args.json)
    return 0 if result["state"] != "error" else 1


def cmd_plan(args: argparse.Namespace) -> int:
    """Subscribe to the training calendar, and read what it prescribes.

    The address is a secret — a Google private iCal URL is read access to the whole
    calendar with no further authentication — so it is only ever echoed masked, and
    `subscribe` takes it as an argument rather than printing it back.
    """
    from .ingest import plan_ics

    try:
        return _run_plan(args)
    except plan_ics.PlanFeedError as exc:
        print(str(exc), file=sys.stderr)
        return 1


def _run_plan(args: argparse.Namespace) -> int:
    from .ingest import plan_ics

    with _store() as st:
        if args.action == "subscribe":
            if not args.url:
                print("pass the calendar's secret iCal address with --url", file=sys.stderr)
                return 2
            plan_ics.set_source(st, args.url, label=args.label)
            source = plan_ics.get_source(st)
            print(f"Subscribed to {plan_ics.mask_url(source['url'])}")
            print("  run `plan sync` to read it")
            _emit({"subscribed": plan_ics.mask_url(source["url"])}, args.json)
            return 0

        if args.action == "unsubscribe":
            plan_ics.clear_source(st)
            print("Calendar removed. The sessions it prescribed are kept.")
            return 0

        source = plan_ics.get_source(st)

        if args.action == "sync":
            result = plan_ics.sync_plan(st)
            if result["status"] == "skipped":
                print("No calendar subscribed. Use `plan subscribe --url …`.")
                return 0
            if result["status"] == "unchanged":
                print("The calendar has not changed since the last run.")
                _emit(result, args.json)
                return 0
            print(f"Read {result['sessions']} prescribed sessions")
            if result["withdrawn"]:
                print(f"  {result['withdrawn']} no longer in the calendar, kept and stamped")
            if result["unsupported"]:
                print(f"  {result['unsupported']} with a recurrence rule this build cannot read")
            _emit(result, args.json)
            return 0

        # status
        if source is None:
            print("No calendar subscribed.")
            return 0
        rows = plan_ics.sessions(st, start_day=args.since)
        print(f"  calendar        {plan_ics.mask_url(source['url'])}")
        print(f"  last looked     {source['last_fetch_at'] or '—'}")
        print(f"  last error      {source['last_error'] or 'none'}")
        print(f"  sessions        {len(rows)}"
              + (f"  ({rows[0]['day']} → {rows[-1]['day']})" if rows else ""))
        withdrawn = st.scalar(
            "SELECT COUNT(*) FROM plan_sessions WHERE withdrawn_at IS NOT NULL"
        )
        print(f"  withdrawn       {withdrawn}")
        for row in rows[: args.limit]:
            when = (row["start_local"] or row["day"]).replace("T", " ")
            print(f"    {when}  {row['title']}")
        _emit({"sessions": rows}, args.json)
        return 0


def cmd_seed(args: argparse.Namespace) -> int:
    from .seed.synthetic import DEFAULT_MONTHS, seed_database

    settings = load_settings()
    end = date.fromisoformat(args.end) if args.end else date.today()
    months = args.months or DEFAULT_MONTHS
    with _store() as st:
        if not args.reset and st.scalar("SELECT COUNT(*) FROM activities"):
            print(
                "Database already holds activities. Re-run with --reset to wipe and reseed, "
                "or point GA_DB at a scratch file.",
                file=sys.stderr,
            )
            return 1
        print(f"Seeding {months} months of synthetic data ending {end} into "
              f"{settings.db_path} ...")
        counts = seed_database(st, end=end, months=months, reset=args.reset)
    print(
        f"  days={counts['days']}  activities={counts['activities']}  "
        f"samples={counts['samples']}  raw_documents={counts['raw']}  "
        f"best_efforts={counts['best_efforts']}  routes={counts.get('routes', 0)}  "
        f"gear={counts.get('gear', 0)}"
    )
    print("  This data is SYNTHETIC. `doctor` and /api/health both say so.")
    _emit(counts, args.json)
    return 0


def cmd_backfill(args: argparse.Namespace) -> int:
    """Pull the entire history. Interruptible: re-running resumes where it stopped."""
    from .ingest import backfill as backfill_mod

    settings = load_settings()
    with _store() as st:
        if args.estimate:
            est = backfill_mod.estimate(st)
            print(f"History: {est['first_day']} → {est['last_day']}  ({est['days']} days)")
            print(f"Activity streams still to fetch: {est['activities_pending_details']}")
            print(f"Estimated requests: {est['estimated_requests']}")
            print(f"Estimated time: {est['estimated_low']} – {est['estimated_high']}")
            _emit(est, args.json)
            return 0

        phases = (
            [p.strip() for p in args.phases.split(",")]
            if args.phases
            else list(backfill_mod.PHASES)
        )
        unknown = [p for p in phases if p not in backfill_mod.PHASES]
        if unknown:
            print(f"unknown phase(s): {', '.join(unknown)}; "
                  f"valid: {', '.join(backfill_mod.PHASES)}", file=sys.stderr)
            return 2

        result = backfill_mod.run(
            st,
            settings,
            end=date.fromisoformat(args.end) if args.end else None,
            since=date.fromisoformat(args.since) if args.since else None,
            phases=phases,
            detail_limit=args.detail_limit,
            echo=print,
        )
    _emit(result, args.json)
    return 0 if result.get("state") == "done" else 1


def cmd_cluster(args: argparse.Namespace) -> int:
    """Group GPS activities into routes. Pinned routes are left alone."""
    from .analytics import routes as routes_mod

    with _store() as st:
        kwargs = {} if args.threshold is None else {"threshold": args.threshold}
        result = routes_mod.cluster_all(st, progress=print, fresh=args.fresh, **kwargs)
    print(
        f"  {result['activities']} activities → {result['routes']} routes "
        f"({result['created']} new, {result['joined']} matched, "
        f"{result['no_gps']} without GPS, {result['kept_manual']} left alone)"
    )
    _emit(result, args.json)
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    settings = load_settings()
    if not settings.db_path.exists():
        # A fresh install with demo seeding off has no database yet, and that is the
        # documented path to real data. Refusing to start here left the container
        # crash-looping before anyone could run `login` and a backfill, the only way to
        # give it data. Create the schema and serve empty.
        _store().close()
        print(f"No database yet — created an empty one at {settings.db_path}.")
        print("Connect a Garmin account with `odeda login`, then run a backfill.")
    print(f"Dashboard: http://{args.host}:{args.port}/   (db: {settings.db_path})")
    uvicorn.run(
        "odeda.api.server:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level=args.log_level,
    )
    return 0


def cmd_backup(args: argparse.Namespace) -> int:
    from .backup import backup_filename, make_backup

    settings = load_settings()
    dest = Path(args.path) if args.path else Path(backup_filename())
    if dest.is_dir():
        dest = dest / backup_filename()
    try:
        manifest = make_backup(settings, dest)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.json:
        _emit({"path": str(dest), **manifest}, True)
    else:
        print(
            f"Wrote {dest} ({dest.stat().st_size / 1e6:.0f} MB). "
            "Sign-in tokens are not in it; sign in to Garmin again after restoring."
        )
    return 0


def cmd_digest(args: argparse.Namespace) -> int:
    from .analytics.digest import compute_digest

    with _store() as st:
        digest = compute_digest(st)
    if args.json:
        _emit(digest, True)
    else:
        print(f"Week {digest['week']} ({digest['start']} to {digest['end']})")
        for line in digest["lines"]:
            print(f"  {line}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from .diagnostics import run_doctor

    result = run_doctor(load_settings())
    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0 if result["overall"] != "fail" else 1

    colour = sys.stdout.isatty()
    print(_colour(f"odeda {result['version']} — doctor", BOLD, colour))
    for c in result["checks"]:
        mark = {"ok": "ok  ", "warn": "warn", "fail": "FAIL"}[c["status"]]
        print(f"  [{_colour(mark, STATUS_COLOUR[c['status']], colour)}] "
              f"{c['check']:<18} {c['detail']}")
    print(f"\noverall: {_colour(result['overall'], STATUS_COLOUR[result['overall']], colour)}")
    return 0 if result["overall"] != "fail" else 1


def cmd_report(args: argparse.Namespace) -> int:
    """Print the things you'd actually want in a terminal, without opening a browser."""
    from .analytics import load as load_mod
    from .analytics import readiness as ready_mod
    from .analytics import reports as reports_mod

    with _store() as st:
        rd = ready_mod.compute_readiness(st)
        ld = load_mod.compute_load(st)
        race = ready_mod.compute_race(st)
        rep = reports_mod.compute_reports(st)

    if args.json:
        print(json.dumps(
            {"readiness": rd, "load": ld.get("current"), "race": race, "reports": rep},
            indent=2, default=str,
        ))
        return 0

    colour = sys.stdout.isatty()

    if rd["day"] is None:
        # Fresh install, nothing synced yet. Printing "None readiness None (None)"
        # reads like a bug; say what is actually true and what to do about it.
        print(_colour("\nNo data yet.", BOLD, colour))
        print("    Connect your Garmin account and run a sync:")
        print("      odeda login   # then: odeda backfill")
        print("    Or explore the app first:  odeda seed")
        return 0

    print(_colour(f"\n{rd['day']}  readiness {rd['score']} ({rd['band']})", BOLD, colour))
    for reason in rd["reasons"]:
        print(f"    · {reason}")
    print(f"    → {rd['recommendation']}")

    cur = ld.get("current") or {}
    print(_colour("\ntraining load", BOLD, colour))
    print(f"    CTL {cur.get('ctl')}   ATL {cur.get('atl')}   TSB {cur.get('tsb')}  "
          f"({cur.get('form')})")
    print(f"    CTL ramp {ld.get('ramp_pct')}%/wk"
          + ("  ** above the 10% flag **" if ld.get("ramp_flag") else ""))

    # The race comes from the calendar now (T57), so there may not be one.
    if race["race"] is None:
        print(_colour("\nNo race in the calendar", BOLD, colour))
    else:
        print(_colour(f"\n{race['race']['name']}", BOLD, colour))
        print(f"    {race['race']['date']} — {race['days_to_go']} days to go")
    if race["projection"]:
        p = race["projection"]
        print(f"    projected {p['projected_time']} ({p['projected_pace']}) "
              f"from {p['from_label']} {p['from_time']} on {p['from_day']}")
    for note in race["notes"]:
        mark = "·" if note["level"] == "good" else "!"
        print(f"    {mark} {note['text']}")

    print(_colour("\nlast 4 weeks", BOLD, colour))
    print(f"    {'week':<10}{'runs':>5}{'km':>8}{'trimp':>8}{'rhr':>7}{'hrv':>7}{'sleep':>7}")
    for w in rep["weekly"][-4:]:
        print(f"    {w['week']:<10}{w['runs']:>5}{w['run_km']:>8}{w['trimp']:>8}"
              f"{w['rhr'] or '-':>7}{w['hrv'] or '-':>7}{w['sleep_h'] or '-':>7}")
    print()
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    """Serve the assistant's read-only functions over a pipe, for an AI app to call (MCP)."""
    from .assistant import mcp

    try:
        store = mcp.open_readonly()
    except Exception as exc:  # no database yet, or a path that is not one
        print(f"cannot open the database read-only: {exc}", file=sys.stderr)
        return 2
    try:
        mcp.serve(store)
    finally:
        store.close()
    return 0


def cmd_plan_check(args: argparse.Namespace) -> int:
    """Read a plan file the way the app would, and say what it makes of it. Touches nothing:
    no database, no network. For checking a plan converted from a PDF before it is pasted."""
    from datetime import date as _date

    from .plan import table as T

    try:
        text = Path(args.file).read_text(encoding="utf-8-sig")
    except OSError as exc:
        print(f"cannot read {args.file}: {exc}", file=sys.stderr)
        return 2
    grid_text = text
    try:
        week1 = _date.fromisoformat(args.week1_monday) if args.week1_monday else None
        race = _date.fromisoformat(args.race_date) if args.race_date else None
        built = T.build(
            grid_text, name=args.name, effective_day=_date(2000, 1, 1),
            race_date=race, week1_monday=week1 or (None if race else _date(2000, 1, 3)),
            layout={wd: wd for wd in range(7)},
        )
    except (T.PlanTableError, ValueError) as exc:
        print(f"not a plan: {exc}", file=sys.stderr)
        return 1
    weekly = T.weekly_summary(built)
    result = {
        "weeks": built.weeks, "sessions": len(built.sessions), "sports": built.sports,
        "weekly": weekly, "warnings": built.warnings, "refused": built.refused,
        "unreadable": [
            {"week": u.week, "day": T.WEEKDAY_NAMES[u.weekday], "text": u.text, "why": u.why}
            for u in built.unreadable
        ],
    }
    if args.json:
        _emit(result, True)
    else:
        print(f"{built.weeks} weeks, {len(built.sessions)} sessions ({', '.join(built.sports)})")
        print(f"  {'week':<6}{'run km':>8}{'cross min':>11}{'swim m':>8}")
        for w in weekly:
            print(f"  {w['week']:<6}{w['run_km']:>8}{w['cross_min']:>11}{w['swim_m']:>8}")
        for w in built.warnings:
            print(f"  note: {w}")
        for u in result["unreadable"]:
            print(f"  NOT READ week {u['week']} {u['day']}: {u['text']!r} ({u['why']})")
        if built.refused:
            print(f"  REFUSED: {built.refused}")
    return 1 if built.refused or built.unreadable else 0


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="odeda",
        description="Personal analytics over Garmin Connect data.",
    )
    p.add_argument("--version", action="version", version=f"odeda {__version__}")
    p.add_argument("--verbose", "-v", action="store_true", help="debug logging")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name: str, fn, help_: str) -> argparse.ArgumentParser:
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("--json", action="store_true", help="machine-readable output")
        sp.set_defaults(func=fn)
        return sp

    sp = add("login", cmd_login, "authenticate with Garmin Connect (once)")
    sp.add_argument("--email")
    sp.add_argument("--allow-non-tty", action="store_true",
                    help="permit a piped password (you probably do not want this)")
    sp.add_argument("--ticket", nargs="?", const="", default=None, metavar="ST-…",
                    help="exchange a sign-in ticket from your browser instead of a "
                         "password; pass the redirect URL or the ticket, or omit the "
                         "value to be prompted")
    sp.add_argument("--signin-url", action="store_true",
                    help="print the Garmin sign-in URL to open in your browser")

    sp = add("sync", cmd_sync, "incremental pull from Garmin Connect")
    sp.add_argument("--days", type=int, default=540,
                    help="how far back to go on a first sync (default 540)")
    sp.add_argument("--full", action="store_true",
                    help="re-walk the whole --days window instead of resuming from the "
                         "last sync. Use this when a short sync has moved the resume "
                         "point past history you never actually fetched")
    sp.add_argument("--end", help="last day to sync, ISO date (default today)")
    sp.add_argument("--endpoints", help="comma-separated subset, e.g. sleep,hrv")
    sp.add_argument("--no-activities", action="store_true")
    sp.add_argument("--no-best-efforts", action="store_true")
    sp.add_argument("--quiet", action="store_true")

    add("mcp", cmd_mcp, "serve the assistant's read-only data functions over a pipe (MCP)")

    sp = add("plan-check", cmd_plan_check,
             "read a plan file (a table, or one row per session) and say what it makes of it")
    sp.add_argument("file", help="the plan as text or CSV")
    sp.add_argument("--name", default="Plan check")
    sp.add_argument("--race-date", help="ISO date of the plan's last day; counts the weeks back from it")
    sp.add_argument("--week1-monday", help="ISO date of the Monday week 1 starts on")

    sp = add("renormalize", cmd_renormalize,
             "rebuild everything derived from the raw archive (no network)")
    sp.add_argument("--dry-run", action="store_true",
                    help="run it on a temporary copy of the database and report what would change")

    sp = add("laps", cmd_laps,
             "fetch the watch's laps and the workout plans they followed, newest first")
    sp.add_argument("--limit", type=int, default=None, help="stop after this many activities")
    sp.add_argument("--reparse", action="store_true",
                    help="rebuild laps from what is already archived (no network)")

    sp = add("weather", cmd_weather,
             "look up the weather of every outdoor activity that has none (Open-Meteo)")
    sp.add_argument("--limit", type=int, default=None, help="stop after this many activities")

    add("race-weather", cmd_race_weather,
        "fetch the goal race's weather now: typical for the date, or the forecast when in reach")

    sp = add("import-zip", cmd_import_zip, "load Garmin's official data-export ZIP")
    sp.add_argument("path")

    sp = add("import-fit", cmd_import_fit, "load .fit files or a directory of them")
    sp.add_argument("paths", nargs="+")
    sp.add_argument("--tz-offset", type=float, default=None,
                    help="local hours ahead of UTC (default: the goal race's time zone, "
                         "from its calendar event or Settings)")

    sp = add("backfill", cmd_backfill,
             "pull EVERYTHING back to the start of the account (resumable)")
    sp.add_argument("--phases", help="comma-separated subset of: "
                    "activities,details,laps,scores,wellness,derive")
    sp.add_argument("--detail-limit", type=int,
                    help="stop after this many activity streams (for a trial run)")
    sp.add_argument("--since", help="earliest day for wellness, ISO date")
    sp.add_argument("--end", help="last day, ISO date (default today)")
    sp.add_argument("--estimate", action="store_true",
                    help="report the size of the job and exit without fetching")

    sp = add("import-fitbit", cmd_import_fitbit,
             "load a Fitbit data export from Google Takeout (no credential needed)")
    sp.add_argument("path")

    sp = add("fitbit", cmd_fitbit, "connect Fitbit and pull the scale's weigh-ins")
    sp.add_argument("action", choices=("connect", "sync", "status", "disconnect"))
    sp.add_argument("--code", help="the redirect URL you landed on, instead of being "
                                   "prompted for it (connect)")
    sp.add_argument("--redirect", help="override the registered redirect URI (connect)")
    sp.add_argument("--since", help="earliest day to pull, ISO date (sync)")
    sp.add_argument("--end", help="last day to pull, ISO date, default today (sync)")
    sp.add_argument("--quiet", action="store_true")

    sp = add("plan", cmd_plan, "subscribe to the training calendar and read it")
    sp.add_argument("action", choices=("subscribe", "sync", "status", "unsubscribe"))
    sp.add_argument("--url", help="the calendar's secret iCal address (subscribe)")
    sp.add_argument("--label", help="what to call it in the UI (subscribe)")
    sp.add_argument("--since", help="earliest day to list, ISO date (status)")
    sp.add_argument("--limit", type=int, default=20, help="sessions to list (status)")

    sp = add("cluster", cmd_cluster, "(re)group GPS activities into routes")
    sp.add_argument("--threshold", type=float, default=None,
                    help="path-overlap needed to call two tracks the same route")
    sp.add_argument("--fresh", action="store_true",
                    help="rebuild every route nobody has edited, instead of matching "
                         "against the existing ones")

    sp = add("seed", cmd_seed, "generate synthetic data for demos and tests")
    sp.add_argument("--months", type=int, default=None)
    sp.add_argument("--end", help="last day, ISO date (default today)")
    sp.add_argument("--reset", action="store_true", help="wipe existing rows first")

    sp = add("serve", cmd_serve, "run the API and the web UI")
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8808)
    sp.add_argument("--reload", action="store_true")
    sp.add_argument("--log-level", default="info")

    add("digest", cmd_digest, "print last week against the plan, in a few lines")
    sp = add("backup", cmd_backup, "write one zip with the database and course files")
    sp.add_argument("path", nargs="?", help="file or folder to write to (default: here)")
    add("doctor", cmd_doctor, "report environment and data status")
    add("report", cmd_report, "print today's readiness, load and race outlook")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        return int(args.func(args) or 0)
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
