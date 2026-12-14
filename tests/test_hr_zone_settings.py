"""Garmin's heart-rate zone setup: parsed, kept when it changes, never duplicated."""

from __future__ import annotations

import json
from datetime import date

from fastapi.testclient import TestClient

from odeda.analytics import garmin_view as GV
from odeda.api.server import create_app
from odeda.db import store as store_mod
from odeda.ingest import connect as connect_mod
from odeda.ingest import hr_zone_settings as Z

# The account as found 2026-12-03: heart rate reserve, resting fixed at 53, unchanged since Nov 2023.
KNOWN = {"trainingMethod": "HR_RESERVE", "restingHeartRateUsed": 53, "lactateThresholdHeartRateUsed": 163,
         "maxHeartRateUsed": 188, "zone1Floor": 121, "zone2Floor": 134, "zone3Floor": 148,
         "zone4Floor": 161, "zone5Floor": 175, "restingHrAutoUpdateUsed": False, "sport": "DEFAULT"}
CYCLING = {**KNOWN, "sport": "CYCLING", "trainingMethod": "PERCENT_MAX_HR", "lactateThresholdHeartRateUsed": 0}


def _ask(payload):
    return lambda path: payload if path == Z.PATH else None


class TestParse:
    def test_the_known_setup(self):
        [row] = Z.parse([KNOWN])
        assert row == {"sport": "DEFAULT", "method": "HR_RESERVE", "max_hr": 188.0, "resting_hr": 53.0,
                       "lthr_bpm": 163.0, "zone1_floor": 121.0, "zone2_floor": 134.0, "zone3_floor": 148.0,
                       "zone4_floor": 161.0, "zone5_floor": 175.0, "resting_auto": 0}

    def test_one_object_or_a_list_and_one_row_per_sport(self):
        assert [r["sport"] for r in Z.parse([KNOWN, CYCLING])] == ["DEFAULT", "CYCLING"]
        assert len(Z.parse(KNOWN)) == 1

    def test_junk_is_not_a_setup(self):
        assert Z.parse(None) == [] and Z.parse([]) == [] and Z.parse({}) == []
        assert Z.parse([{"sport": "DEFAULT", "zone1Floor": 100}, "x"]) == []  # floors missing

    def test_a_missing_sport_is_the_default(self):
        assert Z.parse({**KNOWN, "sport": None})[0]["sport"] == "DEFAULT"


class TestChangeDetection:
    def test_first_answer_is_kept_dated_today(self, store):
        out = Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))
        assert out == {"status": "ok", "added": 1}
        r = store.query("SELECT * FROM hr_zone_settings")
        assert len(r) == 1 and r[0]["since_day"] == "2026-12-14" and r[0]["zone3_floor"] == 148.0

    def test_no_new_row_when_unchanged(self, store):
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))
        out = Z.refresh(store, _ask([KNOWN]), date(2027, 3, 1))
        assert out["added"] == 0 and store.scalar("SELECT COUNT(*) FROM hr_zone_settings") == 1
        # the archive keeps the answer once too
        assert store.scalar("SELECT COUNT(*) FROM raw_documents WHERE endpoint = ?", (Z.ENDPOINT,)) == 1

    def test_a_new_row_for_each_field_that_changes(self, store):
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))
        changes = {"lactateThresholdHeartRateUsed": 166, "maxHeartRateUsed": 189, "restingHeartRateUsed": 51,
                   "zone2Floor": 135, "trainingMethod": "PERCENT_MAX_HR", "restingHrAutoUpdateUsed": True}
        for n, (key, value) in enumerate(changes.items(), start=1):
            payload = {**KNOWN, key: value}
            assert Z.refresh(store, _ask([payload]), date(2027, n, 1))["added"] == 1, key
            Z.refresh(store, _ask([KNOWN]), date(2027, n, 15))  # and back again is a change too
        # 6 changes, each reverted
        assert store.scalar("SELECT COUNT(*) FROM hr_zone_settings") == 1 + 12

    def test_moves_are_reported_against_the_row_before(self, store):
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))
        Z.refresh(store, _ask([{**KNOWN, "lactateThresholdHeartRateUsed": 166}]), date(2027, 2, 1))
        view = GV.hr_zones_view(store)
        assert [h["lthr_change"] for h in view["history"]] == [None, 3.0]
        assert view["current"]["lthr_bpm"] == 166.0 and view["current"]["since_day"] == "2027-02-01"

    def test_a_second_change_the_same_day_replaces_the_row(self, store):
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))
        Z.refresh(store, _ask([{**KNOWN, "maxHeartRateUsed": 190}]), date(2026, 12, 15))
        Z.refresh(store, _ask([{**KNOWN, "maxHeartRateUsed": 191}]), date(2026, 12, 15))
        assert [r["max_hr"] for r in store.query("SELECT max_hr FROM hr_zone_settings ORDER BY since_day")] == [188.0, 191.0]

    def test_sports_are_kept_apart(self, store):
        Z.refresh(store, _ask([KNOWN, CYCLING]), date(2026, 12, 14))
        Z.refresh(store, _ask([KNOWN, {**CYCLING, "maxHeartRateUsed": 185}]), date(2026, 12, 20))
        got = store.query("SELECT sport, COUNT(*) AS n FROM hr_zone_settings GROUP BY sport ORDER BY sport")
        assert [(r["sport"], r["n"]) for r in got] == [("CYCLING", 2), ("DEFAULT", 1)]


class TestRefusedOrEmpty:
    def test_a_refusal_loses_nothing_and_says_so(self, store):
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))

        def refused(path):
            raise connect_mod.ConnectError("403 forbidden")

        assert Z.refresh(store, refused, date(2026, 12, 15)) == {"status": "refused", "added": 0}
        assert store.scalar("SELECT COUNT(*) FROM hr_zone_settings") == 1

    def test_an_empty_answer_adds_nothing(self, store):
        assert Z.refresh(store, lambda p: None, date(2026, 12, 14)) == {"status": "empty", "added": 0}
        assert Z.refresh(store, _ask({"unrelated": 1}), date(2026, 12, 14))["status"] == "empty"
        assert store.scalar("SELECT COUNT(*) FROM hr_zone_settings") == 0


class TestArchive:
    def test_rebuild_needs_no_request_and_matches_the_live_history(self, store):
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))
        Z.refresh(store, _ask([{**KNOWN, "lactateThresholdHeartRateUsed": 166}]), date(2027, 2, 1))
        live = [dict(r) for r in store.query("SELECT * FROM hr_zone_settings ORDER BY since_day")]
        store.conn.execute("DELETE FROM hr_zone_settings")
        # a real archive dates each answer by when it was fetched
        for n, (day,) in enumerate([("2026-12-14",), ("2027-02-01",)], start=1):
            store.conn.execute("UPDATE raw_documents SET fetched_at = ? WHERE id = (SELECT id FROM raw_documents "
                               "WHERE endpoint = ? ORDER BY id LIMIT 1 OFFSET ?)", (day + "T06:00:00", Z.ENDPOINT, n - 1))
        store.conn.commit()
        assert Z.from_archive(store) == 2
        assert Z.from_archive(store) == 0  # idempotent
        rebuilt = [dict(r) for r in store.query("SELECT * FROM hr_zone_settings ORDER BY since_day")]
        assert rebuilt == live


class TestSetupInForce:
    def test_the_setup_of_a_day_and_the_assumption_before_the_first(self, store):
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))
        Z.refresh(store, _ask([{**KNOWN, "lactateThresholdHeartRateUsed": 166}]), date(2027, 2, 1))
        before = GV.setup_for_activity(store, "2026-06-01")
        assert before["lthr_bpm"] == 163.0 and before["assumed"] is True
        mid = GV.setup_for_activity(store, "2027-01-15")
        assert mid["lthr_bpm"] == 163.0 and mid["assumed"] is False
        assert GV.setup_for_activity(store, "2027-02-01")["lthr_bpm"] == 166.0
        assert GV.setup_for_activity(store, None) is None

    def test_none_without_a_row(self, store):
        assert GV.setup_for_activity(store, "2026-12-01") is None
        assert GV.hr_zones_view(store) == {"current": None, "history": []}


class TestMigration:
    def test_a_v15_database_gains_the_table_and_keeps_its_data(self, store):
        store.conn.execute("DROP TABLE hr_zone_settings")
        store.conn.execute("DELETE FROM schema_migrations WHERE version = ?", (store_mod.SCHEMA_VERSION,))
        store.conn.execute("PRAGMA user_version = 0")
        store.upsert("garmin_scores", ["day"], {"day": "2026-12-02", "lthr_bpm": 163.0})
        store.conn.commit()
        assert store_mod.SCHEMA_VERSION == 17
        store_mod.migrate(store.conn)
        cols = {r[1] for r in store.conn.execute("PRAGMA table_info(hr_zone_settings)")}
        assert {"sport", "since_day", "method", "max_hr", "resting_hr", "lthr_bpm", "zone1_floor",
                "zone5_floor", "resting_auto"} <= cols
        assert store.scalar("SELECT COUNT(*) FROM garmin_scores") == 1
        assert store.scalar("SELECT MAX(version) FROM schema_migrations") == store_mod.SCHEMA_VERSION
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))  # and it works
        assert store.scalar("SELECT COUNT(*) FROM hr_zone_settings") == 1


class TestSurfaces:
    def test_the_garmin_route_carries_the_history(self, settings, store):
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))
        body = TestClient(create_app(settings)).get("/api/garmin-scores").json()
        assert body["hr_zones"]["current"]["zone4_floor"] == 161.0
        assert body["hr_zones"]["history"][0]["lthr_change"] is None


    def test_an_activity_says_which_zones_it_used(self, seeded_db, settings):
        import sqlite3

        settings.ensure_dirs()
        src, dst = sqlite3.connect(seeded_db.db_path), sqlite3.connect(settings.db_path)
        src.backup(dst)
        src.close()
        dst.close()
        from odeda.db.store import Store

        with Store.open(settings) as st:
            aid, day = next((r["activity_id"], r["day"]) for r in st.query(
                "SELECT activity_id, day FROM activities WHERE activity_type = 'running' ORDER BY day DESC LIMIT 1"))
            Z.refresh(st, _ask([KNOWN]), date(2026, 12, 14))
            Z.refresh(st, _ask([{**KNOWN, "zone3Floor": 150}]), date(2099, 1, 1))
        client = TestClient(create_app(settings))
        setup = client.get(f"/api/activities/{aid}").json()["hr_zone_setup"]
        assert setup["zone3_floor"] == 148.0 and setup["since_day"] == "2026-12-14"
        assert setup["assumed"] is (day < "2026-12-14")
        assert setup["method"] == "HR_RESERVE" and setup["resting_auto"] == 0

    def test_an_activity_without_a_setup_says_null(self, seeded_db):
        client = TestClient(create_app(seeded_db))
        aid = client.get("/api/activities?type=running&limit=1").json()["rows"][0]["activity_id"]
        assert client.get(f"/api/activities/{aid}").json()["hr_zone_setup"] is None


class TestAssistant:
    def test_the_tool_reads_the_history(self, store):
        from odeda.assistant import body_tools as B
        from odeda.ingest import garmin_scores as G

        G.store_row(store, {"day": "2026-12-02", "race_5k_s": 1545.0})
        Z.refresh(store, _ask([KNOWN]), date(2026, 12, 14))
        Z.refresh(store, _ask([{**KNOWN, "lactateThresholdHeartRateUsed": 166}]), date(2027, 2, 1))
        out = B.garmin_scores(store, {})
        zones = out["heart_rate_zones"]
        assert zones["current"]["lthr_bpm"] == 166.0 and len(zones["history"]) == 2
        assert zones["history"][1]["lthr_change"] == 3.0 and json.dumps(out)

    def test_the_query_tool_can_read_the_table(self, store):
        from odeda.assistant import query_tools as Q

        assert "hr_zone_settings" in Q.READABLE
