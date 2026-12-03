"""Which watch recorded what, and where the history changes hands."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from odeda.analytics import devices as D
from odeda.api.server import create_app
from odeda.assistant import activity_tools as T
from odeda.ingest import devices as I

OLD, NEW = 3375774872, 3532433755


def _act(store, aid, day, device, kind="running"):
    store.upsert("activities", ["activity_id"], {
        "activity_id": aid, "day": day, "start_time_local": f"{day}T06:00:00", "start_time_utc": f"{day}T03:00:00",
        "activity_type": kind, "activity_name": "R", "distance_m": 5000.0, "duration_s": 1800.0,
        "moving_time_s": 1800.0, "avg_hr": 140.0})
    I.store_device(store, {"activityId": aid, "deviceId": device})


def _history(store, n_old=12, n_new=3):
    for i in range(n_old):
        _act(store, f"o{i}", f"2026-10-{1 + i:02d}", OLD)
    for i in range(n_new):
        _act(store, f"n{i}", f"2026-12-{1 + i:02d}", NEW)
    store.upsert("devices", ["device_id"], {"device_id": NEW, "name": "fenix 8 - 43mm, AMOLED", "model": "fenix843mm"})
    store.conn.commit()


class TestIngest:
    def test_names_from_the_registration_list(self):
        rows = I.names([{"deviceId": 7, "productDisplayName": "fenix 8", "applicationKey": "fenix8"}, {"x": 1}, "y"])
        assert rows == [{"device_id": 7, "name": "fenix 8", "model": "fenix8"}] and I.names(None) == []

    def test_a_failed_name_request_is_not_fatal(self, store):
        def boom(path):
            raise RuntimeError("no")

        assert I.refresh_names(store, boom) == 0
        assert I.refresh_names(store, lambda p: [{"deviceId": 7, "productDisplayName": "fenix 8"}]) == 1
        assert store.scalar("SELECT name FROM devices WHERE device_id = 7") == "fenix 8"

    def test_reparse_reads_the_archive(self, store):
        store.upsert("activities", ["activity_id"], {"activity_id": "a", "day": "2026-12-01",
                     "start_time_local": "2026-12-01T06:00:00", "activity_type": "running", "activity_name": "R"})
        store.store_raw("connect", "activities", "a", {"activityId": "a", "deviceId": NEW})
        store.store_raw("connect", "activities", "gone", {"activityId": "gone", "deviceId": NEW})
        store.conn.commit()
        assert I.reparse(store) == 1
        assert store.scalar("SELECT device_id FROM activity_devices WHERE activity_id = 'a'") == NEW


class TestAnalytics:
    def test_watches_in_order_with_their_span(self, store):
        _history(store)
        ws = D.watches(store)
        assert [w["device_id"] for w in ws] == [OLD, NEW]
        assert (ws[0]["first_day"], ws[0]["last_day"], ws[0]["activities"]) == ("2026-10-01", "2026-10-12", 12)
        assert ws[1]["name"] == "fenix 8 - 43mm, AMOLED" and ws[0]["name"] is None

    def test_a_switch_is_where_the_second_watch_starts(self, store):
        _history(store)
        assert D.switches(store) == [{"day": "2026-12-01", "device_id": NEW, "name": "fenix 8 - 43mm, AMOLED"}]

    def test_a_watch_bought_yesterday_is_a_switch_with_one_run(self, store):
        _history(store, n_new=1)
        assert [s["day"] for s in D.switches(store)] == ["2026-12-01"]

    def test_a_watch_borrowed_for_a_week_is_not_a_switch(self, store):
        _history(store, n_new=0)
        for i in range(5):
            _act(store, f"b{i}", f"2026-10-{20 + i:02d}", 999)
        _act(store, "back", "2026-11-05", OLD)
        store.conn.commit()
        assert D.switches(store) == []

    def test_one_watch_has_no_switch_and_no_note(self, store):
        _history(store, n_new=0)
        assert D.switches(store) == [] and D.note_for_range(store, None, None) is None

    def test_the_note_only_when_the_range_spans_it(self, store):
        _history(store)
        note = D.note_for_range(store, "2026-11-01", "2026-12-03")
        assert "from 2026-12-01" in note and "fenix 8" in note and "instrument" in note
        assert D.note_for_range(store, "2026-12-02", "2026-12-05") is None
        assert D.note_for_range(store, "2026-10-01", "2026-11-30") is None


class TestSurfaces:
    def test_api(self, settings, store):
        _history(store)
        c = TestClient(create_app(settings))
        body = c.get("/api/watches").json()
        assert len(body["watches"]) == 2 and body["switches"][0]["day"] == "2026-12-01"
        assert c.get("/api/activities/n0").json()["watch"] == {"device_id": NEW, "name": "fenix 8 - 43mm, AMOLED"}
        assert c.get("/api/activities/o0").json()["watch"] == {"device_id": OLD, "name": None}

    def test_the_assistant_says_when_a_trend_crosses_the_switch(self, store):
        _history(store)
        out = T.activity_series(store, {"by": "month"})
        assert out["watch_note"] and "fenix 8" in out["watch_note"]
        assert T.activity_series(store, {"by": "month", "start": "2026-12-01"})["watch_note"] is None
