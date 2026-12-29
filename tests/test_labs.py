"""Lab results (T196). Every value here is made up."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest
from fastapi.testclient import TestClient

from odeda.api.server import create_app
from odeda.edits import labs as L

CSV = """\ufeffdate,test,value,unit,reference,source
2026-01-10,Zeta marker,142,mg/dL,<130,made-up.pdf
2026-07-10,Zeta marker,118,mg/dL,<130,made-up.pdf
2026-07-10,Omega count,4.25,10^9/uL,4.0-11.0,made-up.pdf
2026-07-10,ECG made-up QT,400,ms,,made-up.jpg
2026-07-10,Kappa screen,Negative,,,"a note, with a comma"
"""
PDF = b"%PDF-1.4\n% made-up\n"


@pytest.fixture
def client(settings, fake_ui):
    return TestClient(create_app(replace(settings, ui_dir=fake_ui)))


def by_name(store):
    return {t["test"]: t for t in L.tests(store)}


@pytest.mark.parametrize(
    "reference, value, status",
    [
        ("70-100", 70, "in"), ("70 – 100", 100, "in"), ("70-100", 69.9, "low"),
        ("70-100", 101, "high"), ("<200", 199, "in"), ("<200", 200, "high"),
        ("<=200", 200, "in"), (">40", 40, "low"), ("≥ 40", 40, "in"),
        ("150,000-450,000", 200000, "in"), ("", 5, None), ("see note", 5, None),
        ("100-70", 80, None),
    ],
)
def test_status_against_the_labs_range(reference, value, status):
    assert L.status_of(value, reference) == status


def test_import_reads_the_columns_and_is_safe_to_repeat(store):
    assert L.import_csv(store, CSV) == {"added": 5, "updated": 0, "unchanged": 0}
    assert L.import_csv(store, CSV) == {"added": 0, "updated": 0, "unchanged": 5}
    assert L.import_csv(store, CSV.replace("118", "119")) == {"added": 0, "updated": 1, "unchanged": 4}


def test_latest_previous_change_and_range(store):
    L.import_csv(store, CSV)
    zeta = by_name(store)["Zeta marker"]
    assert (zeta["latest"]["value"], zeta["previous"]["value"]) == (118, 142)
    assert zeta["change"] == -24  # 118 - 142
    assert zeta["latest"]["status"] == "in" and zeta["previous"]["status"] == "high"
    assert zeta["latest"]["ref_high"] == 130 and zeta["latest"]["ref_low"] is None


def test_words_are_kept_and_ecg_is_not_charted(store):
    L.import_csv(store, CSV)
    found = by_name(store)
    kappa = found["Kappa screen"]["latest"]
    assert kappa["value"] is None and kappa["value_text"] == "Negative" and kappa["status"] is None
    assert found["Kappa screen"]["charted"] is False
    assert found["ECG made-up QT"]["charted"] is False and found["Zeta marker"]["charted"] is True


def test_no_change_across_units(store):
    L.import_csv(store, "date,test,value,unit\n2026-01-01,Zeta,5,mmol/L\n2026-02-01,Zeta,90,mg/dL\n")
    assert by_name(store)["Zeta"]["change"] is None


@pytest.mark.parametrize(
    "content, message",
    [
        ("day,name\n", "missing: date, test, value"),
        ("date,test,value\n2026-01-01,Zeta,1\n01/02/2026,Zeta,2\n", "line 3"),
        ("date,test,value\n2026-01-01,Zeta,1\n2026-01-01, zeta ,2\n", "also on line 2"),
        ("date,test,value\n2026-01-01,Zeta,\n", "has no value"),
        ("date,test,value\n2999-01-01,Zeta,1\n", "in the future"),
        ("date,test,value\n", "no results"),
    ],
)
def test_a_bad_file_saves_nothing(store, content, message):
    with pytest.raises(L.LabError, match=message):
        L.import_csv(store, content)
    assert L.tests(store) == []


def test_a_target_follows_the_tests_unit(store):
    L.import_csv(store, CSV)
    L.set_target(store, "zeta MARKER", "max", 100)
    assert by_name(store)["Zeta marker"]["target"] == {"kind": "max", "value": 100, "unit": "mg/dL"}
    L.add_result(store, {"date": "2026-08-01", "test": "Zeta marker", "value": "3", "unit": "mmol/L"})
    assert by_name(store)["Zeta marker"]["target"] is None
    with pytest.raises(LookupError):
        L.set_target(store, "Nothing", "max", 1)
    with pytest.raises(L.LabError):
        L.set_target(store, "Zeta marker", "max", float("nan"))


def test_api_round_trip(client):
    assert client.post("/api/labs/import", json={"content": CSV}).json()["added"] == 5
    assert client.post("/api/labs/results", json={
        "date": "2026-08-01", "test": "Zeta marker", "value": "99", "unit": "mg/dL", "reference": "<130",
    }).json() == {"saved": "added"}
    assert client.put("/api/labs/targets", json={"test": "Zeta marker", "kind": "max", "value": 100}).status_code == 200
    zeta = next(t for t in client.get("/api/labs").json()["tests"] if t["test"] == "Zeta marker")
    assert zeta["change"] == -19 and zeta["target"]["value"] == 100
    assert client.delete("/api/labs/targets", params={"test": "Zeta marker"}).status_code == 200
    assert client.delete(f"/api/labs/results/{zeta['latest']['id']}").status_code == 200
    assert client.delete("/api/labs/results/999999").status_code == 404
    assert client.post("/api/labs/results", json={"date": "x", "test": "Z", "value": "1"}).status_code == 422


def test_reports_are_kept_beside_their_date(client):
    put = lambda body, name: client.put(
        "/api/labs/reports", params={"day": "2026-07-10", "filename": name}, content=body)
    first = put(PDF, "made up.pdf").json()["id"]
    assert put(PDF, "again.pdf").json()["id"] == first
    assert put(b"<html><script>1</script>", "x.pdf").status_code == 422
    listed = client.get("/api/labs").json()["reports"]
    assert [(r["day"], r["filename"], r["size"]) for r in listed] == [("2026-07-10", "made up.pdf", len(PDF))]
    got = client.get(f"/api/labs/reports/{first}")
    assert got.content == PDF and got.headers["content-type"] == "application/pdf"
    assert got.headers["x-content-type-options"] == "nosniff"
    assert client.delete(f"/api/labs/reports/{first}").status_code == 200
    assert client.get(f"/api/labs/reports/{first}").status_code == 404


def test_an_oversized_report_is_refused(client, monkeypatch):
    monkeypatch.setattr(L, "MAX_REPORT_BYTES", 8)
    res = client.put("/api/labs/reports", params={"day": "2026-07-10"}, content=PDF)
    assert res.status_code == 413


def test_the_demo_refuses_every_lab_change(settings, fake_ui):
    demo = TestClient(create_app(replace(settings, ui_dir=fake_ui, demo=True)))
    assert demo.post("/api/labs/import", json={"content": CSV}).status_code == 403
    assert demo.put("/api/labs/reports", params={"day": "2026-07-10"}, content=PDF).status_code == 403
    assert demo.get("/api/labs").json() == {"tests": [], "reports": []}


def test_the_demo_seed_is_made_up_and_never_lands_beside_real_results(store):
    assert L.seed_demo(store, date(2026, 6, 30)) > 0
    assert all(r["source"] == "Made-up demo data" for t in L.tests(store) for r in t["results"])
    store.conn.execute("DELETE FROM lab_results")
    L.add_result(store, {"date": "2026-01-01", "test": "Zeta", "value": "1"})
    assert L.seed_demo(store, date(2026, 6, 30)) == 0


def test_lab_results_stay_out_of_recaps_and_the_digest(client):
    client.post("/api/labs/import", json={"content": CSV})
    for path in ("/api/recap", "/api/digest", "/api/reports", "/api/summary"):
        body = client.get(path).text
        assert "Zeta" not in body and "Omega" not in body, path


def test_the_assistant_reads_results_but_not_report_files(store):
    from odeda.assistant import tools as A

    L.import_csv(store, CSV)
    L.add_report(store, "2026-07-10", "made-up.pdf", PDF)
    one = A.call(store, "lab_results", {"test": "zeta"})["result"]["tests"][0]
    assert one["change"] == -24 and [p["value"] for p in one["history"]] == ["142", "118"]
    everything = A.call(store, "lab_results")["result"]["tests"]
    assert len(everything) == 4 and "history" not in everything[0]
    assert "Zeta marker" in A.call(store, "lab_results", {"test": "nope"})["result"]["names_on_record"]
    assert A.call(store, "run_query", {"sql": "SELECT test, value FROM lab_results"})["result"]["row_count"] == 5
    assert "error" in A.call(store, "run_query", {"sql": "SELECT data FROM lab_reports"})
