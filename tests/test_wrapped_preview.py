"""The public recap page's link preview is in the HTML as sent, and only there."""

from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from odeda.api.server import create_app


def client(settings, tmp_path):
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<html><head><title>Odeda</title></head><body></body></html>")
    return TestClient(create_app(replace(settings, ui_dir=ui)))


def test_wrapped_has_the_preview_tags(settings, tmp_path):
    headers = {"host": 'odeda.test"><x', "x-forwarded-proto": "https"}
    page = client(settings, tmp_path).get("/wrapped", headers=headers).text
    assert "<title>Your year, drawn in lines</title>" in page
    assert 'property="og:image"' in page
    assert "https://odeda.test&quot;&gt;&lt;x/wrapped-og.png" in page


def test_other_pages_are_left_alone(settings, tmp_path):
    assert "og:" not in client(settings, tmp_path).get("/status").text
