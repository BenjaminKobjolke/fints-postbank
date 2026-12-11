"""List TAN mode - connect to bank and display available TAN mechanisms and media."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fintts_postbank.client import (
    check_shared_login_lock,
    create_client,
    is_auth_failure,
    lock_shared_login,
)
from fintts_postbank.config import (
    get_settings,
    save_client_state,
    save_tan_preferences,
)


def run_list_tan_mode(account_name: str | None = None) -> int:
    """Connect to the bank, display TAN mechanisms and media, and exit.

    Args:
        account_name: Optional account name from --account flag.

    Returns:
        Exit code (0 for success, non-zero for failure).
    """
    print("List TAN Mode")
    print("=" * 40)

    # Discover and select account (lazy import to avoid circular)
    from fintts_postbank.main import _discover_and_select_account

    account = _discover_and_select_account(account_name)
    if account is not None:
        print(f"Using account: {account.name}")

    # Load current settings to show what's configured
    env_path = account.env_path if account is not None else None
    settings = get_settings(env_path)
    acct_label = account.name if account is not None else None

    try:
        check_shared_login_lock(account)
    except RuntimeError as e:
        print(f"\n{e}")
        return 1

    # Create client directly (skip bootstrap to avoid TAN selection prompt)
    client = create_client(account=account)

    try:
        # No stale-session retry: a refused login must not lead to a second login,
        # and dropping the session would register a new system ID.
        mechanisms = _fetch_mechanisms(client)

        if not mechanisms:
            print("\nNo TAN mechanisms available.")
            return 1

        _print_mechanisms(mechanisms, settings.tan_mechanism)

        # For each mechanism that needs media, set it and fetch media.
        # set_tan_mechanism() and get_tan_media() work outside a standing
        # dialog — same pattern as interactive_cli_bootstrap in tan.py.
        for key, mechanism in mechanisms.items():
            needs_medium = getattr(mechanism, "needs_tan_medium", None)
            supported_media = getattr(mechanism, "supported_media_number", 0)

            if not (needs_medium or supported_media > 0):
                continue

            mech_name = getattr(mechanism, "name", str(mechanism))
            client.set_tan_mechanism(key)

            try:
                media = client.get_tan_media()
            except Exception as e:
                if is_auth_failure(e):
                    raise
                print(f"\nCould not fetch media for {key} ({mech_name}): {e}")
                continue

            if not media[1]:
                print(f"\nNo TAN media found for {key} ({mech_name}).")
                continue

            _print_media(media[1], key, mech_name, settings.tan_medium)

        env_label = env_path.name if env_path is not None else ".env"
        answer = input(f"\nSet TAN mechanism/medium in {env_label}? [y/N]: ")
        if answer.strip().lower() == "y":
            _save_tan_choice(client, mechanisms, env_path)

        # Save session state
        save_client_state(client.deconstruct(), acct_label)

        print("\nSession saved.")
        return 0

    except Exception as e:
        if is_auth_failure(e):
            lock_shared_login(account, e)
            print(f"\nLogin refused by the bank: {e}")
            return 1
        print(f"\nError: {e}")
        return 1


def _save_tan_choice(
    client: Any, mechanisms: dict[str, Any], env_path: Path | None
) -> None:
    """Let the user pick mechanism and medium, then write them to the .env file."""
    from fintts_postbank.tan import _select_tan_mechanism, _select_tan_medium

    key, name, mechanism = _select_tan_mechanism(client, mechanisms)
    needs_medium = getattr(mechanism, "needs_tan_medium", None)
    supported_media = getattr(mechanism, "supported_media_number", 0)
    medium = (
        _select_tan_medium(client) if needs_medium or supported_media > 0 else None
    )
    save_tan_preferences(key, name, medium, env_path)
    print(f"TAN preferences saved to {env_path or '.env'}.")


def _fetch_mechanisms(client: Any) -> dict[str, Any]:
    """Ask the bank for the TAN mechanisms, the same way interactive_cli_bootstrap does.

    Clearing the selected mechanism makes python-fints open a dialog with the
    saved system ID; otherwise a restored session opens none and returns nothing.
    """
    client.set_tan_mechanism(None)
    client.allowed_security_functions = []
    client.fetch_tan_mechanisms()
    return client.get_tan_mechanisms()


def _print_mechanisms(
    mechanisms: dict[str, Any], configured_mechanism: str | None
) -> None:
    """Print TAN mechanisms in a formatted table."""
    print(f"\nTAN Mechanisms ({len(mechanisms)}):")
    print("-" * 55)
    print(f"  {'#':>3}  {'Function':<10}  {'Name'}")
    print("-" * 55)

    for i, (key, mechanism) in enumerate(mechanisms.items(), start=1):
        name = getattr(mechanism, "name", str(mechanism))
        marker = "  *" if key == configured_mechanism else ""
        print(f"  {i:>3}  {key:<10}  {name}{marker}")

    print("-" * 55)
    print("  * = configured in .env")


def _print_media(
    media_list: list[Any],
    mech_key: str,
    mech_name: str,
    configured_medium: str | None,
) -> None:
    """Print TAN media in a formatted table."""
    print(f"\nTAN Media for {mech_key} ({mech_name}):")
    print("-" * 55)
    print(f"  {'#':>3}  {'Name'}")
    print("-" * 55)

    for i, medium in enumerate(media_list, start=1):
        medium_name = getattr(medium, "tan_medium_name", str(medium))
        marker = "  *" if medium_name == configured_medium else ""
        print(f"  {i:>3}  {medium_name}{marker}")

    print("-" * 55)
    print("  * = configured in .env")
