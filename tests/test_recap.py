"""`GET /api/recap` (`api/preview.py`): a year's activities and route shapes, to share."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from odeda.api.server import create_app
from odeda.db.store import Store
from odeda.seed.synthetic import seed_database


@pytest.fixture
def client(settings):
    st = Store.open(settings)
    seed_database(st, end=date(2026, 2, 15), months=3, reset=True)
    st.close()
    return TestClient(create_app(settings))


def test_defaults_to_the_latest_year(client):
    body = client.get("/api/recap").json()
    assert body["year"] == 2026
    assert body["years"] == [2026, 2025]
    days = [a["day"] for a in body["activities"]]
    assert days == sorted(days)
    assert all(d.startswith("2026-") for d in days)


def test_an_asked_for_year(client):
    body = client.get("/api/recap?year=2025").json()
    assert body["year"] == 2025
    assert all(a["day"].startswith("2025-") for a in body["activities"])


def test_shapes_only_where_there_is_gps(client):
    activities = client.get("/api/recap").json()["activities"]
    by_type = {a["activity_type"]: a["shape"] for a in activities}
    assert by_type["running"]
    assert by_type.get("treadmill_running", "") == ""
    assert set(activities[0]) == {
        "day", "activity_type", "distance_m", "moving_s", "elevation_gain_m", "shape",
    }


@pytest.mark.parametrize("field", ["private", "excluded_from_stats"])
def test_leaves_out_private_and_excluded(client, field):
    before = client.get("/api/recap").json()["activities"]
    aid = client.get("/api/activities?type=running&limit=1").json()["rows"][0]["activity_id"]
    assert client.patch(f"/api/activities/{aid}", json={field: True}).status_code == 200
    assert len(client.get("/api/recap").json()["activities"]) == len(before) - 1
