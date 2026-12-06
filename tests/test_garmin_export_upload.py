"""Uploading Garmin's "Export Your Data" ZIP through the app: PUT the file, poll the progress."""
import io
import json
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

import fixtures as F
from odeda.api.server import create_app


def _zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("DI_CONNECT/DI-Connect-Fitness/user_0_summarizedActivities.json",
                    json.dumps([{"summarizedActivitiesExport": [F.EXPORT_ACTIVITY]}]))
        zf.writestr("DI_CONNECT/DI-Connect-Wellness/user_2026-09-16_2026-09-17_sleepData.json",
                    json.dumps(F.EXPORT_SLEEP))
        zf.writestr("DI_CONNECT/README.txt", "not json")
    return buf.getvalue()


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


def _wait(client):
    for _ in range(200):
        s = client.get("/api/import/garmin-export/status").json()
        if s["state"] != "running":
            return s
        time.sleep(0.05)
    raise AssertionError("the import did not finish")


def test_upload_reads_the_export_and_reports_what_it_found(client, settings):
    r = client.put("/api/import/garmin-export?filename=export.zip", content=_zip_bytes())
    assert r.status_code == 202 and r.json()["filename"] == "export.zip"
    s = _wait(client)
    assert s["state"] == "done", s
    assert s["result"]["written"]["activities"] == 1
    assert s["done"] == s["total"] == 2          # two JSON documents; the README is not one
    assert client.get("/api/activities").status_code == 200
    assert not list((settings.data_dir / "imports").glob("*.zip"))   # the upload is not kept


def test_reading_the_same_export_twice_adds_nothing(client, store):
    for _ in range(2):
        client.put("/api/import/garmin-export", content=_zip_bytes())
        assert _wait(client)["state"] == "done"
    assert store.scalar("SELECT COUNT(*) FROM activities") == 1


def test_a_file_that_is_not_a_zip_is_refused_and_not_kept(client, settings):
    r = client.put("/api/import/garmin-export", content=b"this is a csv, not a zip" * 5)
    assert r.status_code == 400 and "ZIP" in r.json()["detail"]
    assert not list((settings.data_dir / "imports").glob("*"))
    assert client.get("/api/import/garmin-export/status").json()["state"] == "idle"


def test_a_demo_refuses_uploads(settings, monkeypatch):
    monkeypatch.setenv("GA_DEMO", "1")
    from odeda.config import load_settings
    demo = TestClient(create_app(load_settings()))
    assert demo.put("/api/import/garmin-export", content=_zip_bytes()).status_code == 403
