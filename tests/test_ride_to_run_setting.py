"""`GA_RIDE_TO_RUN` is one setting: the forecast page, the pacing plan and the assistant's
`race_outlook` all hand the same value to the forecast."""

from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from odeda.analytics import forecast as forecast_mod
from odeda.analytics import pacing as pacing_mod
from odeda.api.server import create_app
from odeda.assistant import body_tools
from odeda.config import load_settings
from odeda.db.store import Store


def test_every_reader_of_the_forecast_uses_the_configured_ride_to_run(
    settings, fake_ui, monkeypatch
):
    monkeypatch.setenv("GA_RIDE_TO_RUN", "0.25")
    configured = replace(settings, ride_to_run=load_settings().ride_to_run)
    assert configured.ride_to_run == 0.25

    seen: list[tuple[str, float]] = []
    real = forecast_mod.compute_forecast

    def spy(store, today=None, ride_to_run=forecast_mod.RIDE_TO_RUN):
        seen.append((who[0], ride_to_run))
        return real(store, today, ride_to_run=ride_to_run)

    monkeypatch.setattr(forecast_mod, "compute_forecast", spy)
    who = ["page"]

    st = Store.open(configured)
    try:
        client = TestClient(create_app(configured))
        who[0] = "page"
        client.get("/api/race/forecast")
        who[0] = "pacing"
        pacing_mod.compute_pacing(st, configured)
        who[0] = "assistant"
        body_tools.race_outlook(st, {})
    finally:
        st.close()

    assert {name for name, _ in seen} == {"page", "pacing", "assistant"}
    assert {value for _, value in seen} == {0.25}
