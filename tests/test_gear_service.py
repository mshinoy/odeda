"""Bike maintenance: service items, the log, due-ness and the API (T179).

The bike used throughout starts with 500 km on it and carries three 100 km rides
(2026-12-01, -08, -15), so its odometer is 600 km after the first ride, 700 after the
second, 800 now. "Today" is fixed at 2026-12-21. Every expectation below is worked from
those numbers by hand.
"""

from __future__ import annotations

from datetime import date

import pytest

from odeda.edits import gear as G
from odeda.edits import service as S

TODAY = date(2026, 12, 21)
KM = 1000.0


def _ride(store, aid, day, gear_id, distance_m=100_000.0):
    store.upsert("activities", ["activity_id"], {
        "activity_id": aid, "day": day, "start_time_local": f"{day}T06:00:00",
        "activity_type": "cycling", "activity_name": "Ride", "distance_m": distance_m,
        "duration_s": 12_000.0, "moving_time_s": 12_000.0, "elevation_gain_m": 100.0,
    })
    store.conn.commit()
    G.assign(store, aid, gear_id)


@pytest.fixture
def bike(store):
    g = G.create(store, kind="bike", nickname="Roady", initial_distance_m=500 * KM)
    for aid, day in (("r1", "2026-12-01"), ("r2", "2026-12-08"), ("r3", "2026-12-15")):
        _ride(store, aid, day, g["gear_id"])
    return g["gear_id"]


def _item(store, bike, **kw):
    kw.setdefault("name", "Thing")
    kw.setdefault("base_on", "2026-12-01")
    return S.create_item(store, bike, **kw)


def _status(store, item_id):
    return S.get_item(store, item_id, TODAY)


class TestOdometer:
    def test_odometer_is_start_plus_rides_up_to_the_day(self, store, bike):
        assert S.odometer_m(store, bike) == 800 * KM
        assert S.odometer_m(store, bike, "2026-12-08") == 700 * KM
        assert S.odometer_m(store, bike, "2026-11-30") == 500 * KM

    def test_an_excluded_ride_adds_no_kilometres(self, store, bike):
        store.conn.execute("DELETE FROM activity_gear WHERE activity_id = 'r3'")
        store.conn.commit()
        assert S.odometer_m(store, bike) == 700 * KM


class TestDueness:
    def test_a_new_item_counts_from_its_base(self, store, bike):
        # base 2026-12-01 -> odometer then 600 km; now 800 -> 200 km used
        i = _status(store, _item(store, bike, interval_km=2500)["item_id"])
        assert i["base_odometer_m"] == 600 * KM
        assert i["since_m"] == 200 * KM
        assert i["km_left"] == 2300.0
        assert i["status"] == "ok"
        assert i["last_done_logged"] is False

    def test_overdue_at_and_past_the_interval(self, store, bike):
        at = _status(store, _item(store, bike, interval_km=200)["item_id"])
        past = _status(store, _item(store, bike, interval_km=150)["item_id"])
        assert (at["status"], at["km_left"]) == ("overdue", 0.0)
        assert (past["status"], past["km_left"]) == ("overdue", -50.0)
        assert "50 km past" in past["reason"]

    def test_soon_inside_fifteen_percent(self, store, bike):
        # 200 of 230 km used = 87 %; 15 % of 230 is 34.5, 30 km left is inside it
        near = _status(store, _item(store, bike, interval_km=230)["item_id"])
        far = _status(store, _item(store, bike, interval_km=300)["item_id"])
        assert near["status"] == "soon"
        assert far["status"] == "ok"  # 100 km left of 300 is above 45

    def test_time_interval(self, store, bike):
        # base 2025-12-25 is 361 days ago: 4 left of 365 -> soon; 2025-12-20: 366 -> overdue
        soon = _status(store, _item(store, bike, interval_days=365, base_on="2025-12-25")["item_id"])
        over = _status(store, _item(store, bike, interval_days=365, base_on="2025-12-20")["item_id"])
        ok = _status(store, _item(store, bike, interval_days=365, base_on="2026-01-10")["item_id"])
        assert (soon["status"], soon["days_left"]) == ("soon", 4)
        assert (over["status"], over["days_left"]) == ("overdue", -1)
        assert (ok["status"], ok["days_left"]) == ("ok", 20)
        assert soon["due_on"] == "2026-12-25"

    def test_whichever_comes_first_wins(self, store, bike):
        i = _status(store, _item(store, bike, interval_km=5000, interval_days=10)["item_id"])
        assert i["status"] == "overdue" and "day interval" in i["reason"]

    def test_an_item_needs_an_interval_and_a_name(self, store, bike):
        with pytest.raises(S.ServiceError):
            _item(store, bike)
        with pytest.raises(S.ServiceError):
            S.create_item(store, bike, name=" ", interval_km=100)
        with pytest.raises(S.ServiceError):
            _item(store, bike, interval_km=-1)
        with pytest.raises(LookupError):
            S.create_item(store, 999, name="x", interval_km=100)

    def test_distance_only_item_gets_an_estimated_due_date(self, store, bike):
        # 3 rides over 15 days -> 300 km / (15/7 weeks) = 140 km a week; 2300 km left
        # at that pace is 16.4 weeks = 115 days
        i = _status(store, _item(store, bike, interval_km=2500)["item_id"])
        assert i["due_on"] == "2027-04-15"


class TestLog:
    def test_marking_done_restarts_the_count_at_that_days_odometer(self, store, bike):
        it = _item(store, bike, interval_km=150)
        out = S.mark_done(store, it["item_id"], done_on="2026-12-15", cost=12.5, note="new lube")
        assert out["entry"]["odometer_m"] == 800 * KM
        assert out["entry"]["cost"] == 12.5
        item = _status(store, it["item_id"])
        assert item["status"] == "ok"
        assert item["last_done_on"] == "2026-12-15" and item["since_m"] == 0.0

    def test_a_backdated_service_uses_that_days_odometer(self, store, bike):
        it = _item(store, bike, interval_km=150)
        S.mark_done(store, it["item_id"], done_on="2026-12-08")
        item = _status(store, it["item_id"])
        assert item["last_done_odometer_m"] == 700 * KM and item["since_m"] == 100 * KM

    def test_a_given_odometer_wins(self, store, bike):
        it = _item(store, bike, interval_km=150)
        S.mark_done(store, it["item_id"], done_on="2026-12-15", odometer_m_=780 * KM)
        assert _status(store, it["item_id"])["since_m"] == 20 * KM

    def test_deleting_the_entry_goes_back_to_the_base(self, store, bike):
        it = _item(store, bike, interval_km=150)
        entry = S.mark_done(store, it["item_id"], done_on="2026-12-15")["entry"]
        assert S.delete_log(store, entry["log_id"]) is True
        item = _status(store, it["item_id"])
        assert item["last_done_logged"] is False and item["status"] == "overdue"

    def test_deleting_an_item_keeps_its_history(self, store, bike):
        it = _item(store, bike, interval_km=150)
        S.mark_done(store, it["item_id"], done_on="2026-12-15")
        S.delete_item(store, it["item_id"])
        log = S.list_log(store, bike)
        assert len(log) == 1 and log[0]["item_id"] is None

    def test_free_entry_and_validation(self, store, bike):
        e = S.log_entry(store, bike, kind="note", name="Replaced rear spoke", part="wheels",
                        done_on="2026-12-19", cost=20)
        assert e["odometer_m"] == 800 * KM and e["kind"] == "note"
        with pytest.raises(S.ServiceError):
            S.log_entry(store, bike, kind="note")  # says nothing
        with pytest.raises(S.ServiceError):
            S.log_entry(store, bike, name="x", done_on="2999-01-01")
        with pytest.raises(S.ServiceError):
            S.log_entry(store, bike, kind="measurement", name="chain")  # no value

    def test_an_item_of_another_bike_is_refused(self, store, bike):
        other = G.create(store, kind="bike", nickname="Other")["gear_id"]
        it = _item(store, other, interval_km=100)
        with pytest.raises(S.ServiceError):
            S.log_entry(store, bike, item_id=it["item_id"])


class TestWear:
    def _chain(self, store, bike):
        return _item(store, bike, part="chain", name="Chain", interval_km=2500,
                     wear_warn=0.5, wear_limit=0.75)

    def test_a_reading_at_the_warning_or_limit_moves_the_status(self, store, bike):
        c = self._chain(store, bike)
        S.log_measurement(store, bike, "chain", 0.3, done_on="2026-12-10")
        assert _status(store, c["item_id"])["status"] == "ok"
        S.log_measurement(store, bike, "chain", 0.5, done_on="2026-12-12")
        assert _status(store, c["item_id"])["status"] == "soon"
        S.log_measurement(store, bike, "chain", 0.75, done_on="2026-12-14")
        i = _status(store, c["item_id"])
        assert i["status"] == "overdue" and i["wear_value"] == 0.75

    def test_a_reading_from_before_a_replacement_is_ignored(self, store, bike):
        c = self._chain(store, bike)
        S.log_measurement(store, bike, "chain", 0.8, done_on="2026-12-10")
        S.mark_done(store, c["item_id"], done_on="2026-12-12")
        i = _status(store, c["item_id"])
        assert i["status"] == "ok" and i["wear_value"] is None

    def test_a_reading_ticks_off_the_check_reminder(self, store, bike):
        chk = _item(store, bike, part="chain_check", name="Chain wear check",
                    action="check", interval_km=150)
        assert _status(store, chk["item_id"])["status"] == "overdue"
        S.log_measurement(store, bike, "chain", 0.3, done_on="2026-12-18")
        assert _status(store, chk["item_id"])["status"] == "ok"

    def test_wear_thresholds_must_be_ordered(self, store, bike):
        with pytest.raises(S.ServiceError):
            _item(store, bike, interval_km=100, wear_warn=0.9, wear_limit=0.5)


class TestOverviewAndTemplates:
    def test_template_creates_once_and_skips_what_exists(self, store, bike):
        first = S.apply_template(store, bike, "road_bike", base_on="2026-12-01")
        assert len(first["created"]) == len(S.ROAD_BIKE) and first["skipped"] == []
        second = S.apply_template(store, bike, "road_bike")
        assert second["created"] == [] and len(second["skipped"]) == len(S.ROAD_BIKE)
        with pytest.raises(S.ServiceError):
            S.apply_template(store, bike, "unicycle")

    def test_overview_orders_worst_first_and_counts(self, store, bike):
        S.apply_template(store, bike, "road_bike", base_on="2026-12-01")
        ov = S.service_overview(store, bike, TODAY)
        # 200 km used: lube (150) is overdue; nothing else is near; cables/ wheels by days: ok
        assert ov["items"][0]["part"] == "lube" and ov["items"][0]["status"] == "overdue"
        assert (ov["overdue"], ov["soon"]) == (1, 0)
        assert ov["templates"] == ["road_bike"]
        assert ov["odometer_m"] == 800 * KM

    def test_due_items_skip_retired_gear_and_inactive_items(self, store, bike):
        it = _item(store, bike, interval_km=150)
        assert [i["item_id"] for i in S.due_items(store, TODAY)] == [it["item_id"]]
        S.update_item(store, it["item_id"], active=False)
        assert S.due_items(store, TODAY) == []
        S.update_item(store, it["item_id"], active=True)
        G.retire(store, bike)
        assert S.due_items(store, TODAY) == []

    def test_deleting_the_gear_deletes_its_items_and_log(self, store, bike):
        it = _item(store, bike, interval_km=150)
        S.mark_done(store, it["item_id"])
        G.delete(store, bike)
        assert store.scalar("SELECT COUNT(*) FROM gear_service_items") == 0
        assert store.scalar("SELECT COUNT(*) FROM gear_service_log") == 0


class TestApi:
    @pytest.fixture
    def client(self, settings):
        from fastapi.testclient import TestClient

        from odeda.api.server import create_app

        return TestClient(create_app(settings))

    def test_the_whole_flow(self, client):
        gid = client.post("/api/gear", json={"kind": "bike", "nickname": "Roady"}).json()["gear_id"]
        assert client.get(f"/api/gear/{gid}/service").json()["templates"] == ["road_bike"]

        t = client.post(f"/api/gear/{gid}/service/template", json={"template": "road_bike"})
        assert t.status_code == 200 and len(t.json()["created"]) == len(S.ROAD_BIKE)

        made = client.post(f"/api/gear/{gid}/service/items",
                           json={"name": "Bar tape", "interval_km": 5000, "part": "bar_tape"})
        assert made.status_code == 200 and made.json()["interval_m"] == 5_000_000
        iid = made.json()["item_id"]

        done = client.post(f"/api/service/items/{iid}/done", json={"cost": 18})
        assert done.status_code == 200 and done.json()["entry"]["cost"] == 18

        m = client.post(f"/api/gear/{gid}/service/log",
                        json={"kind": "measurement", "part": "chain", "value": 0.4})
        assert m.status_code == 200 and m.json()["value"] == 0.4

        ov = client.get(f"/api/gear/{gid}/service").json()
        assert len(ov["log"]) >= 3
        listed = client.get("/api/gear").json()["gear"][0]
        assert "service_overdue" in listed and "service_soon" in listed
        assert client.get("/api/service/due").status_code == 200

        patched = client.patch(f"/api/service/items/{iid}", json={"interval_km": 4000})
        assert patched.json()["interval_m"] == 4_000_000
        assert client.delete(f"/api/service/log/{done.json()['entry']['log_id']}").json() == {"deleted": True}
        assert client.delete(f"/api/service/items/{iid}").json() == {"deleted": True}

    @pytest.mark.parametrize(
        ("method", "path", "body", "status"),
        [
            ("get", "/api/gear/999/service", None, 404),
            ("post", "/api/gear/999/service/items", {"name": "x", "interval_km": 5}, 404),
            ("post", "/api/service/items/999/done", {}, 404),
            ("patch", "/api/service/items/999", {"name": "x"}, 404),
            ("post", "/api/gear/{gid}/service/items", {"name": "x"}, 400),
            ("post", "/api/gear/{gid}/service/items", {"name": "x", "interval_km": -3}, 422),
            ("post", "/api/gear/{gid}/service/items", {"name": "x", "color": 1}, 422),
            ("post", "/api/gear/{gid}/service/template", {"template": "nope"}, 400),
            ("post", "/api/gear/{gid}/service/log", {"kind": "note"}, 400),
        ],
    )
    def test_bad_requests_are_client_errors(self, client, method, path, body, status):
        gid = client.post("/api/gear", json={"kind": "bike", "nickname": "Roady"}).json()["gear_id"]
        r = getattr(client, method)(path.replace("{gid}", str(gid)), **({} if body is None else {"json": body}))
        assert r.status_code == status


class TestAssistant:
    def test_gear_status_reports_what_is_due(self, store, bike):
        from odeda.assistant import tools

        S.apply_template(store, bike, "road_bike", base_on="2026-12-01")
        out = tools.call(store, "gear_status", {})["result"]
        bike_row = next(g for g in out["gear"] if g["name"] == "Roady")
        assert bike_row["service"]["tracked_items"] == len(S.ROAD_BIKE)
        assert bike_row["service"]["due"][0]["item"] == "Lube the chain"

        s = tools.call(store, "service_status", {"gear": "roady"})["result"]
        assert s["gear"][0]["odometer_km"] == 800.0

    def test_service_status_is_quiet_without_items(self, store):
        from odeda.assistant import tools

        out = tools.call(store, "service_status", {})["result"]
        assert out["gear"] == [] and "Gear page" in out["note"]


class TestMigration:
    def test_a_v17_database_gains_the_service_tables_and_keeps_its_gear(self, store):
        from odeda.db import store as store_mod

        g = G.create(store, kind="bike", nickname="Old")
        store.conn.execute("DROP TABLE gear_service_log")
        store.conn.execute("DROP TABLE gear_service_items")
        store.conn.execute("DELETE FROM schema_migrations WHERE version = ?", (store_mod.SCHEMA_VERSION,))
        store.conn.execute("PRAGMA user_version = 0")
        store.conn.commit()
        store_mod.migrate(store.conn)
        assert store.scalar("SELECT COUNT(*) FROM gear") == 1
        assert S.service_overview(store, g["gear_id"], TODAY)["items"] == []
        assert store.scalar("SELECT MAX(version) FROM schema_migrations") == store_mod.SCHEMA_VERSION
