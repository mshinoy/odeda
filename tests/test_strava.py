"""The pass-through for "Connect with Strava" (`api/strava.py`)."""

from __future__ import annotations

import json
from io import BytesIO
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient

from odeda.api import strava as strava_mod
from odeda.api.server import create_app


@pytest.fixture
def app_keys(monkeypatch):
    monkeypatch.setenv("STRAVA_CLIENT_ID", "123")
    monkeypatch.setenv("STRAVA_CLIENT_SECRET", "s3cret")


@pytest.fixture
def client(settings, monkeypatch):
    monkeypatch.delenv("STRAVA_CLIENT_ID", raising=False)
    monkeypatch.delenv("STRAVA_CLIENT_SECRET", raising=False)
    return TestClient(create_app(settings))


def answer(monkeypatch, status, body):
    seen = []

    def urlopen(request, timeout):
        seen.append(request)
        if status >= 400:
            raise HTTPError(request.full_url, status, "no", {}, None)
        return BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(strava_mod, "urlopen", urlopen)
    return seen


def test_off_without_an_app(client):
    assert client.get("/api/strava/config").json() == {"client_id": None}
    assert client.post("/api/strava/token", json={"code": "c"}).status_code == 502


def test_swaps_a_code_and_never_shows_the_secret(client, app_keys, monkeypatch):
    seen = answer(monkeypatch, 200, {"access_token": "t", "refresh_token": "r"})
    config = client.get("/api/strava/config")
    assert config.json() == {"client_id": "123"}
    response = client.post("/api/strava/token", json={"code": "c"})
    assert response.json() == {"access_token": "t"}
    assert b"client_secret=s3cret" in seen[0].data
    assert "s3cret" not in config.text + response.text


def test_a_refusal_is_a_502_without_details(client, app_keys, monkeypatch):
    answer(monkeypatch, 400, {"message": "Bad Request"})
    response = client.post("/api/strava/token", json={"code": "used"})
    assert response.status_code == 502
    assert "used" not in response.text


def test_gives_the_access_back(client, app_keys, monkeypatch):
    seen = answer(monkeypatch, 200, {})
    assert client.post("/api/strava/revoke", json={"token": "t"}).status_code == 204
    assert seen[0].full_url == strava_mod.REVOKE_URL


def test_open_on_a_read_only_demo(settings, app_keys, monkeypatch):
    from dataclasses import replace

    answer(monkeypatch, 200, {"access_token": "t"})
    demo = TestClient(create_app(replace(settings, demo=True)))
    assert demo.post("/api/strava/token", json={"code": "c"}).status_code == 200
