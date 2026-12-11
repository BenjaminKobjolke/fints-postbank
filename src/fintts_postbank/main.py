"""Main entry point for Postbank FinTS operations."""

import sys

from fintts_postbank.client import (
    LoginLockedError,
    create_and_bootstrap_client,
    is_auth_failure,
    run_session,
)
from fintts_postbank.config import AccountConfig, discover_accounts, select_account


def _parse_account_arg() -> str | None:
    """Parse --account <name> from sys.argv.

    Returns:
        Account name if specified, None otherwise.
    """
    for i, arg in enumerate(sys.argv):
        if arg == "--account" and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


def _parse_days_arg() -> int | None:
    """Parse --days <N> from sys.argv.

    Returns:
        Number of days if specified, None otherwise.
    """
    for i, arg in enumerate(sys.argv):
        if arg == "--days" and i + 1 < len(sys.argv):
            try:
                return int(sys.argv[i + 1])
            except ValueError:
                print(f"Error: --days requires an integer, got '{sys.argv[i + 1]}'")
                sys.exit(1)
    return None


def _discover_and_select_account(
    account_name: str | None = None,
) -> AccountConfig | None:
    """Discover accounts and select one.

    Returns None if only the default .env exists (backward compat).

    Args:
        account_name: Optional account name from --account flag.

    Returns:
        Selected AccountConfig, or None for single default account.
    """
    accounts = discover_accounts()

    if not accounts:
        return None

    # If only one account and it's "default" and no --account flag, return None
    # to preserve backward-compatible behavior
    if len(accounts) == 1 and accounts[0].name == "default" and account_name is None:
        return None

    return select_account(accounts, account_name)


def run_console_mode(
    force_tan_selection: bool,
    account_name: str | None = None,
) -> None:
    """Run the FinTS client in console mode.

    Args:
        force_tan_selection: Whether to force TAN mechanism selection
        account_name: Optional account name from --account flag
    """
    print("Postbank FinTS Client")

    # Discover and select account
    account = _discover_and_select_account(account_name)
    if account is not None:
        print(f"Using account: {account.name}")

    try:
        first_run = True
        while True:
            # Create client and bootstrap TAN mechanisms
            client = create_and_bootstrap_client(
                account=account,
                force_tan_selection=force_tan_selection and first_run,
            )
            first_run = False

            # Run session (may request reconnection)
            needs_reconnect = run_session(client, account=account)

            if not needs_reconnect:
                break

            print("\nReconnecting...")

        print("\nSession saved. Goodbye.")

    except ValueError as e:
        print(f"\nConfiguration error: {e}")
        env_hint = f".env.{account.name}" if account is not None else ".env"
        print(f"Please ensure {env_hint} file exists with FINTS_USERNAME and FINTS_PASSWORD")
    except Exception as e:
        print(f"\nError: {e}")
        raise


def main() -> None:
    """Main entry point."""
    from fintts_postbank.config import get_bot_mode
    from fintts_postbank.logger import setup_logging

    # Parse command line arguments
    force_tan_selection = "--tan" in sys.argv
    update_api_mode = "--update-api" in sys.argv
    process_transfers_mode = "--process-transfers" in sys.argv
    update_bot_mode = "--update-bot" in sys.argv
    test_bot_mode = "--test-bot" in sys.argv
    list_accounts_mode = "--list-accounts" in sys.argv
    list_tan_mode = "--list-tan" in sys.argv
    send_all = "--all" in sys.argv
    resync = "--resync" in sys.argv
    days_override = _parse_days_arg()
    account_name = _parse_account_arg()

    # Initialize per-account logging
    setup_logging(account_name)

    # Validate --all and --days are only used with --update-bot
    if (send_all or days_override is not None) and not update_bot_mode:
        print("Error: --all and --days can only be used with --update-bot")
        sys.exit(1)

    # Validate --resync is only used with --update-api
    if resync and not update_api_mode:
        print("Error: --resync can only be used with --update-api")
        sys.exit(1)

    # Validate mutually exclusive mode flags
    mode_flags = [
        update_api_mode,
        process_transfers_mode,
        update_bot_mode,
        test_bot_mode,
        list_accounts_mode,
        list_tan_mode,
    ]
    if sum(mode_flags) > 1:
        print(
            "Error: --update-api, --process-transfers, --update-bot, --test-bot,"
            " --list-accounts, and --list-tan are mutually exclusive"
        )
        sys.exit(1)

    # Determine bot mode: CLI flags override env var
    telegram_flag = "--telegram" in sys.argv
    xmpp_flag = "--xmpp" in sys.argv

    # Validate mutually exclusive CLI flags
    if telegram_flag and xmpp_flag:
        print("Error: --telegram and --xmpp are mutually exclusive")
        sys.exit(1)

    # CLI flags override env var
    if telegram_flag:
        bot_mode = "telegram"
    elif xmpp_flag:
        bot_mode = "xmpp"
    else:
        bot_mode = get_bot_mode()  # From BOT_MODE env var, defaults to "console"

    if update_api_mode:
        # Import here to avoid loading dependencies in other modes
        from fintts_postbank.update_api_mode import run_update_api_mode

        sys.exit(run_update_api_mode(account_name=account_name, resync=resync))
    elif process_transfers_mode:
        # Import here to avoid loading dependencies in other modes
        from fintts_postbank.process_transfers_mode import run_process_transfers_mode

        sys.exit(run_process_transfers_mode(account_name=account_name))
    elif update_bot_mode:
        # Import here to avoid loading dependencies in other modes
        from fintts_postbank.update_bot_mode import run_update_bot_mode

        sys.exit(
            run_update_bot_mode(
                account_name=account_name,
                send_all=send_all,
                days_override=days_override,
            )
        )
    elif test_bot_mode:
        # Import here to avoid loading dependencies in other modes
        from fintts_postbank.test_bot_mode import run_test_bot_mode

        sys.exit(run_test_bot_mode(account_name=account_name))
    elif list_accounts_mode:
        from fintts_postbank.list_accounts_mode import run_list_accounts_mode

        sys.exit(run_list_accounts_mode(account_name=account_name))
    elif list_tan_mode:
        from fintts_postbank.list_tan_mode import run_list_tan_mode

        sys.exit(run_list_tan_mode(account_name=account_name))
    elif bot_mode == "telegram":
        # Import here to avoid loading telegram dependencies in console mode
        from fintts_postbank.telegram_mode import run_telegram_mode

        try:
            run_telegram_mode(force_tan_selection, account_name=account_name)
        except ValueError as e:
            print(f"\nConfiguration error: {e}")
        except Exception as e:
            print(f"\nError: {e}")
            raise
    elif bot_mode == "xmpp":
        # Import here to avoid loading xmpp dependencies in other modes
        from fintts_postbank.xmpp_mode import run_xmpp_mode

        try:
            run_xmpp_mode(force_tan_selection, account_name=account_name)
        except ValueError as e:
            print(f"\nConfiguration error: {e}")
        except Exception as e:
            print(f"\nError: {e}")
            raise
    else:
        run_console_mode(force_tan_selection, account_name=account_name)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Login refused or locked is a user problem, not a bug: no traceback
        if isinstance(e, LoginLockedError):
            print(f"\n{e}")
        elif is_auth_failure(e):
            print(f"\nLogin refused by the bank: {e}")
            print("Further logins are locked now. Check the credentials; see docs/LOGIN_LOCK.md.")
        else:
            raise
        sys.exit(1)
