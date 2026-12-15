"""`renormalize` rebuilds everything derived from the raw archive (T178, D44)."""

from __future__ import annotations

import copy
import datetime as dt

from odeda import cli
from odeda.ingest import connect, fitbit_sync
from odeda.ingest import details as details_mod
from odeda.ingest import laps as laps_mod
from odeda.ingest import zones as zones_mod

import fixtures as F
from test_fitbit_ingest import fat_sample, sample as weight_sample
from test_run_walk import _payload as runwalk_payload

AID = str(F.ACTIVITY["activityId"])

DERIVED = (
    "activity_hr_zones", "activity_samples", "activity_laps", "activity_run_walk",
    "activity_running_summary", "activity_devices", "body_composition", "best_efforts",
)


def _archive(st):
    """Store one activity and one of every archived answer, then forget the derived rows."""
    act = copy.deepcopy(F.ACTIVITY)
    act["deviceId"] = 3999
    act["avgPower"] = 250.0
    st.store_raw("connect", "activities", AID, act)
    st.store_raw("connect", "activity_hr_zones", AID, [
        {"zoneNumber": z, "secsInZone": 100.0 * z} for z in range(1, 6)])
    st.store_raw("connect", "activity_details", AID, {
        "activityDetailMetrics": [{"metrics": [float(i)]} for i in range(5)]})
    st.store_raw("connect", "activity_laps", AID, {"lapDTOs": [
        {"lapIndex": 1, "startTimeGMT": "2026-09-20T02:42:11.0", "duration": 600.0,
         "distance": 2000.0, "intensityType": "ACTIVE", "averageHR": 150}]})
    st.store_raw("connect", "activity_typed_splits", AID, runwalk_payload(2))
    st.store_raw("connect", "body", "2026-09-20", F.WEIGHT)
    fitbit_sync.write_points(
        st, [weight_sample("2026-10-01", 73.2)], [fat_sample("2026-10-01", 15.5)],
        dt.date(2026, 10, 1), dt.date(2026, 10, 2))
    connect.renormalize(st)  # first build: derived rows exist, so wiping them is a real test


def _wipe(st):
    for t in DERIVED:
        st.conn.execute(f"DELETE FROM {t}")
    st.conn.commit()


def _snapshot(st):
    return {t: [tuple(r) for r in st.conn.execute(f"SELECT * FROM {t} ORDER BY 1, 2").fetchall()]
            for t in DERIVED}


class TestRenormalizeRebuildsEverything:
    def test_every_derived_table_comes_back_from_the_archive_alone(self, store):
        _archive(store)
        before = _snapshot(store)
        for t in ("activity_hr_zones", "activity_samples", "activity_laps", "activity_run_walk",
                  "activity_devices", "body_composition"):
            assert before[t], f"{t} was not built; the fixture is wrong"
        _wipe(store)
        counts = connect.renormalize(store)         # no fetcher: no network
        after = _snapshot(store)
        for t in ("activity_hr_zones", "activity_samples", "activity_laps", "activity_run_walk",
                  "activity_devices", "body_composition"):
            assert after[t] == before[t], t
        assert counts["zones.activities"] == 1
        assert counts["samples.samples"] == 5
        assert counts["laps.laps"] == 1
        assert counts["runwalk"] == 1
        assert counts["body_sources.fitbit_sync"] == 1

    def test_running_it_twice_changes_nothing(self, store):
        _archive(store)
        first = _snapshot(store)
        connect.renormalize(store)
        assert _snapshot(store) == first

    def test_training_load_is_recomputed_from_the_rebuilt_zones(self, store):
        _archive(store)
        want = store.scalar("SELECT trimp FROM activities WHERE activity_id = ?", (AID,))
        store.conn.execute("UPDATE activities SET trimp = NULL")
        store.conn.execute("DELETE FROM activity_hr_zones")
        store.conn.commit()
        connect.renormalize(store)
        assert store.scalar("SELECT trimp FROM activities WHERE activity_id = ?", (AID,)) == want

    def test_a_zones_answer_that_parses_to_nothing_keeps_the_stored_zones(self, store):
        _archive(store)
        store.store_raw("connect", "activity_hr_zones", AID, [])
        connect.renormalize(store)
        assert store.scalar("SELECT COUNT(*) FROM activity_hr_zones WHERE activity_id = ?", (AID,)) == 5

    def test_the_weigh_in_from_the_sync_carries_its_body_fat(self, store):
        _archive(store)
        _wipe(store)
        connect.renormalize(store)
        row = store.query("SELECT * FROM body_composition WHERE day = '2026-10-01'")[0]
        assert row["weight_kg"] == 73.2 and row["body_fat_pct"] == 15.5


class TestDryRun:
    def test_it_reports_a_diff_and_leaves_the_database_alone(self, settings, capsys):
        from odeda.db.store import Store

        with Store.open(settings) as st:
            _archive(st)
            _wipe(st)
        rc = cli.main(["renormalize", "--dry-run"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "Dry run" in out and "activity_samples" in out and "<- changed" in out
        with Store.open(settings) as st:
            assert st.scalar("SELECT COUNT(*) FROM activity_samples") == 0
            assert st.scalar("SELECT COUNT(*) FROM body_composition") == 0


class TestTheLatestAnswerForADayWins:
    """A day is fetched again while it is still filling; the last archived answer is the day."""

    def test_whichever_order_the_two_snapshots_hash_in(self, store):
        def doc(grams):
            return {"dailyWeightSummaries": [{"summaryDate": "2026-09-20",
                    "allWeightMetrics": [{"weight": grams, "bmi": 23.0}]}]}

        for first, last in ((70000.0, 74000.0), (74000.0, 70000.0)):
            store.conn.execute("DELETE FROM raw_documents WHERE endpoint = 'body'")
            store.conn.execute("DELETE FROM body_composition")
            store.conn.commit()
            store.store_raw("connect", "body", "2026-09-20", doc(first))
            store.store_raw("connect", "body", "2026-09-20", doc(last))
            connect.renormalize(store)
            assert store.scalar(
                "SELECT weight_kg FROM body_composition WHERE day = '2026-09-20'") == last / 1000
