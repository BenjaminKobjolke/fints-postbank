"""Tests for the once-per-day error notice throttle."""

import os

from fintts_postbank.config import settings


def test_claim_daily_error_notice_once_per_day_per_account(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "_get_project_root", lambda: tmp_path)

    assert settings.claim_daily_error_notice("xida") is True
    assert settings.claim_daily_error_notice("xida") is False
    assert settings.claim_daily_error_notice("nr") is True


def test_claim_daily_error_notice_resets_when_env_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "_get_project_root", lambda: tmp_path)
    env = tmp_path / ".env.xida"
    env.write_text("FINTS_PASSWORD=old", encoding="utf-8")

    assert settings.claim_daily_error_notice("xida", env) is True
    assert settings.claim_daily_error_notice("xida", env) is False

    marker = tmp_path / ".fints_error_notified.xida"
    mtime = marker.stat().st_mtime
    # password edited after the notice was sent
    os.utime(marker, (mtime - 100, mtime - 100))
    env.write_text("FINTS_PASSWORD=new", encoding="utf-8")
    os.utime(env, (mtime - 50, mtime - 50))

    assert settings.claim_daily_error_notice("xida", env) is True
    assert settings.claim_daily_error_notice("xida", env) is False


def test_claim_daily_error_notice_resets_on_new_day(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "_get_project_root", lambda: tmp_path)
    (tmp_path / ".fints_error_notified.xida").write_text("2000-01-01", encoding="utf-8")

    assert settings.claim_daily_error_notice("xida") is True
