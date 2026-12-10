"""Tests that a saved session is used again, so the bank-assigned system_id is kept."""

from unittest.mock import MagicMock

import pytest

from fintts_postbank import tan


def test_bootstrap_clears_mechanism_before_fetch(monkeypatch):
    """Without this, python-fints opens no dialog and the session looks stale."""
    client = MagicMock()
    client.get_tan_mechanisms.return_value = {"920": MagicMock()}
    monkeypatch.setattr(tan, "get_settings", MagicMock())
    monkeypatch.setattr(tan, "_try_use_saved_preferences", lambda *a, **k: True)

    tan.interactive_cli_bootstrap(client)

    names = [call[0] for call in client.method_calls]
    assert names.index("set_tan_mechanism") < names.index("fetch_tan_mechanisms")
    client.set_tan_mechanism.assert_called_once_with(None)


def test_refused_login_with_saved_system_id_raises_bank_codes(monkeypatch):
    """A 9040 must not look like a stale session: that would log in a second time."""
    from fints.client import FinTS3PinTanClient

    client = FinTS3PinTanClient("10010010", "user", "pin", "https://example.invalid", product_id="x"
    )
    client.system_id = "SYS123"
    refusal = MagicMock(code="9040", text="Anmeldung fehlgeschlagen.")
    response = MagicMock()
    response.find_segments.return_value = [MagicMock(responses=[refusal])]
    dialog = MagicMock()
    dialog.__enter__.return_value.init.return_value = response
    monkeypatch.setattr(client, "_get_dialog", lambda lazy_init=False: dialog)
    monkeypatch.setattr(client, "process_response_message", MagicMock())

    with pytest.raises(ValueError, match="9040 Anmeldung fehlgeschlagen") as error:
        client.fetch_tan_mechanisms()

    assert "No TAN mechanisms available" not in str(error.value)


def test_missing_media_list_is_a_clear_error():
    client = MagicMock()
    client.get_tan_media.return_value = None
    settings = MagicMock(tan_mechanism="920", tan_mechanism_name="BestSign", tan_medium="Phone")
    mechanisms = {"920": MagicMock(needs_tan_medium=None, supported_media_number=9)}

    with pytest.raises(RuntimeError, match="no TAN media list"):
        tan._try_use_saved_preferences(client, settings, mechanisms)
