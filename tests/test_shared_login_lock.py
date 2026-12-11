"""Tests for the login lock shared with banking-postbank-cli."""

import json

import pytest
from fints.exceptions import FinTSClientPINError

from fintts_postbank import client as client_module
from fintts_postbank.config import AccountConfig, settings


def _env(tmp_path, lock_path):
    env = tmp_path / ".env.xida"
    env.write_text(f"SHARED_LOGIN_LOCK={lock_path}\n", encoding="utf-8")
    settings._dotenv_cache.clear()
    return env


def test_unset_setting_means_no_lock(tmp_path, monkeypatch):
    monkeypatch.delenv("SHARED_LOGIN_LOCK", raising=False)
    env = tmp_path / ".env.xida"
    env.write_text("FINTS_USERNAME=x\n", encoding="utf-8")
    settings._dotenv_cache.clear()

    assert settings.read_shared_login_lock(env) is None
    settings.write_shared_login_lock("xida", "boom", env)  # no-op, must not raise


def test_write_then_read_round_trip(tmp_path):
    lock_path = tmp_path / "cli" / "login_lock.json"
    env = _env(tmp_path, lock_path)

    assert settings.read_shared_login_lock(env) is None
    settings.write_shared_login_lock("xida", "PIN wrong", env)

    lock = settings.read_shared_login_lock(env)
    assert lock is not None
    assert lock["account"] == "xida"
    assert lock["reason"] == "PIN wrong"
    assert lock["time"].endswith("Z")
    assert set(json.loads(lock_path.read_text(encoding="utf-8"))) == {"account", "reason", "time"}


def test_damaged_lock_still_locks(tmp_path):
    lock_path = tmp_path / "login_lock.json"
    lock_path.write_text("{not json", encoding="utf-8")
    env = _env(tmp_path, lock_path)

    assert settings.read_shared_login_lock(env) == {"account": "", "reason": "", "time": ""}


def _account(env):
    return AccountConfig(
        name="xida", env_path=env, iban="DE00", blz="36010043",
        hbci_url="https://example.invalid", product_id="X",
    )


def test_bootstrap_refuses_when_locked(tmp_path, monkeypatch):
    lock_path = tmp_path / "login_lock.json"
    env = _env(tmp_path, lock_path)
    settings.write_shared_login_lock("nr", "blocked", env)

    def no_client(*args, **kwargs):
        raise AssertionError("must not create a client while locked")

    monkeypatch.setattr(client_module, "create_client", no_client)
    with pytest.raises(client_module.LoginLockedError, match="locked"):
        client_module.create_and_bootstrap_client(account=_account(env))


def test_pin_error_writes_lock(tmp_path, monkeypatch):
    lock_path = tmp_path / "login_lock.json"
    env = _env(tmp_path, lock_path)
    monkeypatch.setattr(settings, "_get_project_root", lambda: tmp_path)

    def pin_error(*args, **kwargs):
        raise FinTSClientPINError("PIN wrong?")

    monkeypatch.setattr(client_module, "_bootstrap", pin_error)
    with pytest.raises(FinTSClientPINError):
        client_module.create_and_bootstrap_client(account=_account(env))

    assert settings.read_shared_login_lock(env)["account"] == "xida"


def test_failed_login_value_error_writes_lock(tmp_path, monkeypatch):
    lock_path = tmp_path / "login_lock.json"
    env = _env(tmp_path, lock_path)

    def login_failed(*args, **kwargs):
        raise ValueError(
            "Could not find system_id (bank: 9800 Dialoginitialisierung abgebrochen.; "
            "9040 Anmeldung fehlgeschlagen. (FI0101003))"
        )

    monkeypatch.setattr(client_module, "_bootstrap", login_failed)
    with pytest.raises(ValueError):
        client_module.create_and_bootstrap_client(account=_account(env))

    assert lock_path.exists()


def test_other_value_error_does_not_lock(tmp_path, monkeypatch):
    lock_path = tmp_path / "login_lock.json"
    env = _env(tmp_path, lock_path)

    def other(*args, **kwargs):
        raise ValueError("Could not find system_id (bank: 9800 Dialoginitialisierung abgebrochen.)")

    monkeypatch.setattr(client_module, "_bootstrap", other)
    with pytest.raises(ValueError):
        client_module.create_and_bootstrap_client(account=_account(env))

    assert not lock_path.exists()


def test_refused_login_with_saved_system_id_counts_as_auth_failure():
    error = ValueError(
        "Could not fetch TAN mechanisms "
        "(bank: 9800 Dialoginitialisierung abgebrochen.; 9040 Anmeldung fehlgeschlagen.)"
    )

    assert client_module.is_auth_failure(error)
