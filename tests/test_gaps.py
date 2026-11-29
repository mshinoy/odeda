"""Recording gaps (`analytics/gaps.py`): where the watch paused and resumed elsewhere,
and a guess at the path ridden in between, from the rider's own history."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from odeda.analytics import gaps as G
from odeda.api.server import create_app

A = (25.3173, 51.4965)
B = (25.2837, 51.5590)
M1 = (25.3100, 51.5100)
M2 = (25.3000, 51.5300)
M3 = (25.2900, 51.5450)


def _add(store, activity_id: str, activity_type: str, samples) -> None:
    """`samples`: (elapsed_s, distance_m, lat, lon)."""
    with store.tx():
        store.upsert("activities", ["activity_id"], {
            "activity_id": activity_id, "day": "2026-10-24",
            "start_time_local": "2026-10-24T05:00:00", "activity_type": activity_type,
            "activity_name": f"Ride {activity_id}",
        })
        store.conn.executemany(
            "INSERT INTO activity_samples (activity_id, elapsed_s, distance_m, lat, lon) "
            "VALUES (?, ?, ?, ?, ?)",
            [(activity_id, e, d, la, lo) for e, d, la, lo in samples],
        )


def _gappy_ride(store, activity_id: str = "gappy", activity_type: str = "cycling") -> None:
    """Recorded to A, paused 28 minutes, resumed at B. The device's own distance did not
    move across the gap."""
    _add(store, activity_id, activity_type, [
        (0.0, 0.0, 25.3200, 51.4900), (100.0, 600.0, 25.3185, 51.4940),
        (764.0, 4000.0, *A),
        (2471.0, 4010.0, *B), (2571.0, 4500.0, 25.2830, 51.5600),
    ])


def _past_ride(store, activity_id: str = "past", activity_type: str = "cycling", reverse: bool = False) -> None:
    """A ride on another day that went A, M1, M2, M3, B."""
    way = [A, M1, M2, M3, B]
    if reverse:
        way = way[::-1]
    _add(store, activity_id, activity_type,
         [(float(i * 200), float(i * 2000), la, lo) for i, (la, lo) in enumerate(way)])


class TestFindGaps:
    def test_finds_the_one_gap_with_its_two_ends(self, store):
        _gappy_ride(store)
        gaps = G.find_gaps([
            (0.0, 0.0, 25.3200, 51.4900), (764.0, 4000.0, *A), (2471.0, 4010.0, *B),
            (2571.0, 4500.0, 25.2830, 51.5600),
        ])
        assert len(gaps) == 1
        gap = gaps[0]
        assert gap["seconds"] == pytest.approx(1707.0)
        assert gap["straight_m"] == pytest.approx(7_300, abs=300)
        assert (gap["before"]["lat"], gap["after"]["lat"]) == (A[0], B[0])

    def test_a_ride_with_no_gap_has_none(self):
        samples = [(float(i), float(i * 5), 25.0 + i * 1e-4, 51.0) for i in range(10)]
        assert G.find_gaps(samples) == []


class TestEstimate:
    def test_borrows_the_path_another_ride_took_between_the_two_ends(self, store):
        _gappy_ride(store)
        _past_ride(store)
        [gap] = G.activity_gaps(store, "gappy")
        est = gap["estimate"]
        assert est is not None
        assert est["source_activity_id"] == "past"
        assert est["path"][0] == A and est["path"][-1] == B
        assert M2 in est["path"]
        assert est["length_m"] > gap["straight_m"]

    def test_the_speed_is_the_length_over_the_time_the_gap_took(self, store):
        _gappy_ride(store)
        _past_ride(store)
        [gap] = G.activity_gaps(store, "gappy")
        est = gap["estimate"]
        assert est["avg_speed_mps"] == pytest.approx(est["length_m"] / 1707.0)
        assert est["avg_speed_mps"] < G.MAX_SPEED_MPS["wheels"]

    def test_the_source_is_named_so_the_guess_can_be_checked(self, store):
        _gappy_ride(store)
        _past_ride(store)
        [gap] = G.activity_gaps(store, "gappy")
        assert gap["estimate"]["source_day"] == "2026-10-24"
        assert gap["estimate"]["source_name"] == "Ride past"

    def test_nothing_else_in_the_history_means_no_estimate(self, store):
        _gappy_ride(store)
        [gap] = G.activity_gaps(store, "gappy")
        assert gap["estimate"] is None

    def test_the_other_way_round_is_the_other_carriageway_and_is_not_used(self, store):
        _gappy_ride(store)
        _past_ride(store, reverse=True)
        [gap] = G.activity_gaps(store, "gappy")
        assert gap["estimate"] is None

    def test_a_run_does_not_fill_a_ride(self, store):
        _gappy_ride(store)
        _past_ride(store, activity_type="running")
        [gap] = G.activity_gaps(store, "gappy")
        assert gap["estimate"] is None

    def test_a_path_too_fast_for_the_time_is_not_what_happened(self, store):
        """Eight kilometres of path in 70 seconds is not a ride that took 28 minutes."""
        _gappy_ride(store)
        _past_ride(store)
        gap = G.find_gaps([(764.0, 4000.0, *A), (834.0, 4010.0, *B)])[0]
        assert G.estimate_fill(store, "gappy", "cycling", gap) is None

    def test_the_shortest_of_several_rides_wins(self, store):
        _gappy_ride(store)
        _past_ride(store, "long")
        # A second ride that cut straight across.
        _add(store, "short", "cycling", [(0.0, 0.0, *A), (400.0, 7400.0, *B)])
        [gap] = G.activity_gaps(store, "gappy")
        assert gap["estimate"]["source_activity_id"] == "short"

    def test_an_unknown_activity_has_no_gaps(self, store):
        assert G.activity_gaps(store, "nope") == []

    def test_the_activity_itself_is_never_its_own_source(self, store):
        _gappy_ride(store)
        [gap] = G.activity_gaps(store, "gappy")
        assert gap["estimate"] is None


class TestEndpoint:
    @pytest.fixture
    def client(self, settings):
        return TestClient(create_app(settings))

    def test_the_gaps_of_an_activity_with_an_estimate(self, client, store):
        _gappy_ride(store)
        _past_ride(store)
        body = client.get("/api/activities/gappy/gaps").json()
        assert body["activity_id"] == "gappy"
        [gap] = body["gaps"]
        est = gap["estimate"]
        assert est["lat"][0] == A[0] and est["lon"][-1] == B[1]
        assert len(est["lat"]) == len(est["lon"])
        assert est["source_activity_id"] == "past"

    def test_an_activity_with_no_gap_has_an_empty_list(self, client, store):
        _past_ride(store)
        assert client.get("/api/activities/past/gaps").json()["gaps"] == []

    def test_an_unknown_activity_is_a_404(self, client):
        assert client.get("/api/activities/nope/gaps").status_code == 404


class TestDrawnPath:
    """The owner's own path across a gap (T87), in place of the estimate."""

    WAYPOINTS = [[25.3100, 51.5100], [25.3000, 51.5300]]

    def test_a_drawn_path_replaces_the_estimate_and_is_marked(self, store):
        _gappy_ride(store)
        _past_ride(store)
        [gap] = G.activity_gaps(store, "gappy")
        assert gap["estimate"]["source_activity_id"] == "past"
        assert G.set_drawn_path(store, "gappy", gap["before"]["elapsed_s"], self.WAYPOINTS)
        [drawn] = G.activity_gaps(store, "gappy")
        est = drawn["estimate"]
        assert est["drawn"] is True and est["source_activity_id"] == "gappy"
        # The two recorded ends bracket the owner's waypoints, in order.
        assert est["path"][0] == A and est["path"][-1] == B
        assert est["path"][1:3] == [tuple(p) for p in self.WAYPOINTS]

    def test_the_length_and_speed_come_from_the_drawing(self, store):
        _gappy_ride(store)
        G.set_drawn_path(store, "gappy", 764.0, self.WAYPOINTS)
        [gap] = G.activity_gaps(store, "gappy")
        path = gap["estimate"]["path"]
        length = sum(G.metres_between(p, q) for p, q in zip(path, path[1:]))
        assert gap["estimate"]["length_m"] == pytest.approx(length)
        # The gap took 2471 - 764 = 1707 s.
        assert gap["estimate"]["avg_speed_mps"] == pytest.approx(length / 1707.0)

    def test_a_gap_nothing_else_covers_can_still_be_drawn(self, store):
        _gappy_ride(store)  # no other ride: no estimate
        assert G.activity_gaps(store, "gappy")[0]["estimate"] is None
        G.set_drawn_path(store, "gappy", 764.0, self.WAYPOINTS)
        assert G.activity_gaps(store, "gappy")[0]["estimate"]["drawn"] is True

    def test_clearing_brings_back_the_estimate(self, store):
        _gappy_ride(store)
        _past_ride(store)
        G.set_drawn_path(store, "gappy", 764.0, self.WAYPOINTS)
        assert G.clear_drawn_path(store, "gappy", 764.0) is True
        assert G.activity_gaps(store, "gappy")[0]["estimate"]["source_activity_id"] == "past"
        assert G.clear_drawn_path(store, "gappy", 764.0) is False

    def test_a_gap_that_is_not_there_is_refused(self, store):
        _gappy_ride(store)
        assert G.set_drawn_path(store, "gappy", 50.0, self.WAYPOINTS) is False

    @pytest.mark.parametrize("points", [[], [[91.0, 51.0]], [[25.0, 181.0]]])
    def test_bad_waypoints_are_refused(self, store, points):
        _gappy_ride(store)
        with pytest.raises(ValueError):
            G.set_drawn_path(store, "gappy", 764.0, points)

    def test_too_many_points_are_refused(self, store):
        _gappy_ride(store)
        with pytest.raises(ValueError):
            G.set_drawn_path(store, "gappy", 764.0, [[25.3, 51.5]] * (G.MAX_DRAWN_POINTS + 1))

    def test_the_drawing_is_not_in_the_totals(self, store):
        _gappy_ride(store)
        before = store.conn.execute(
            "SELECT distance_m FROM activities WHERE activity_id = 'gappy'"
        ).fetchone()
        G.set_drawn_path(store, "gappy", 764.0, self.WAYPOINTS)
        after = store.conn.execute(
            "SELECT distance_m FROM activities WHERE activity_id = 'gappy'"
        ).fetchone()
        assert tuple(before) == tuple(after)


class TestDrawnEndpoint:
    @pytest.fixture
    def client(self, settings):
        return TestClient(create_app(settings))

    BODY = {"before_elapsed_s": 764.0, "points": [[25.31, 51.51], [25.30, 51.53]]}

    def test_put_then_delete(self, client, store):
        _gappy_ride(store)
        got = client.put("/api/activities/gappy/gaps/path", json=self.BODY)
        assert got.status_code == 200
        est = got.json()["gaps"][0]["estimate"]
        assert est["drawn"] is True and est["lat"][0] == A[0] and est["lon"][-1] == B[1]
        cleared = client.delete(
            "/api/activities/gappy/gaps/path", params={"before_elapsed_s": 764.0}
        )
        assert cleared.status_code == 200 and cleared.json()["gaps"][0]["estimate"] is None

    def test_a_missing_gap_or_activity_is_a_404(self, client, store):
        _gappy_ride(store)
        bad = {**self.BODY, "before_elapsed_s": 5.0}
        assert client.put("/api/activities/gappy/gaps/path", json=bad).status_code == 404
        assert client.put("/api/activities/nope/gaps/path", json=self.BODY).status_code == 404

    def test_bad_points_are_a_422(self, client, store):
        _gappy_ride(store)
        bad = {**self.BODY, "points": []}
        assert client.put("/api/activities/gappy/gaps/path", json=bad).status_code == 422
        bad = {**self.BODY, "points": [[95.0, 51.5]]}
        assert client.put("/api/activities/gappy/gaps/path", json=bad).status_code == 422

    def test_the_demo_refuses_to_draw(self, settings, store):
        _gappy_ride(store)
        demo = TestClient(create_app(replace(settings, demo=True)))
        assert demo.put("/api/activities/gappy/gaps/path", json=self.BODY).status_code == 403
