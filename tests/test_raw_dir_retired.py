"""GA_RAW_DIR is retired: absent or stale, the app starts and makes no raw folder."""

from __future__ import annotations

from odeda.config import load_settings


def test_starts_without_ga_raw_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("GA_RAW_DIR", raising=False)
    monkeypatch.setenv("GA_DATA_DIR", str(tmp_path / "d"))
    monkeypatch.setenv("GA_DB", str(tmp_path / "d" / "g.db"))
    s = load_settings()
    s.ensure_dirs()
    assert not hasattr(s, "raw_archive_dir")
    assert not (tmp_path / "d" / "raw_archive").exists()


def test_a_stale_ga_raw_dir_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("GA_RAW_DIR", str(tmp_path / "stale"))
    monkeypatch.setenv("GA_DATA_DIR", str(tmp_path / "d"))
    monkeypatch.setenv("GA_DB", str(tmp_path / "d" / "g.db"))
    load_settings().ensure_dirs()
    assert not (tmp_path / "stale").exists()
