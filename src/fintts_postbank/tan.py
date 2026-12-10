"""TAN mechanism handling and authentication."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fints.client import FinTS3PinTanClient, NeedTANResponse  # type: ignore[import-untyped]
from fints.hhd.flicker import terminal_flicker_unix  # type: ignore[import-untyped]

from fintts_postbank.config import Settings, get_settings, save_tan_preferences
from fintts_postbank.io.helpers import io_input, io_output
from fintts_postbank.logger import get_logger
from fintts_postbank.ui import get_valid_choice

if TYPE_CHECKING:
    from fintts_postbank.config import AccountConfig
    from fintts_postbank.io import IOAdapter

logger = get_logger(__name__)


def _try_use_saved_preferences(
    client: FinTS3PinTanClient,
    settings: Settings,
    mechanisms: dict[str, Any],
    io: IOAdapter | None = None,
) -> bool:
    """Try to use saved TAN preferences if available and valid.

    Args:
        client: The FinTS client to configure.
        settings: Settings with saved TAN preferences.
        mechanisms: Available TAN mechanisms from bank.
        io: Optional IOAdapter for I/O operations.

    Returns:
        True if saved preferences were used, False otherwise.
    """
    if not settings.tan_mechanism or not settings.tan_mechanism_name:
        logger.debug("No saved TAN preferences found")
        return False

    logger.info(
        "Trying saved preferences: mechanism=%s (%s), medium=%s",
        settings.tan_mechanism, settings.tan_mechanism_name, settings.tan_medium,
    )
    logger.debug("Available mechanisms: %s", list(mechanisms.keys()))

    # Check if saved mechanism is still available
    if settings.tan_mechanism not in mechanisms:
        logger.warning("Saved mechanism %s not in available mechanisms", settings.tan_mechanism)
        io_output(io, f"Saved TAN mechanism {settings.tan_mechanism} no longer available.")
        return False

    # Apply saved mechanism (no confirmation needed)
    client.set_tan_mechanism(settings.tan_mechanism)

    # Apply saved medium if available
    chosen_mechanism = mechanisms[settings.tan_mechanism]
    needs_medium = getattr(chosen_mechanism, "needs_tan_medium", None)
    supported_media = getattr(chosen_mechanism, "supported_media_number", 0)
    logger.debug("Mechanism needs_medium=%s, supported_media=%s", needs_medium, supported_media)

    if (needs_medium or supported_media > 0) and settings.tan_medium:
        media = client.get_tan_media()
        if media is None:
            # No HITAB in the reply: the bank refused the dialog (codes are in fints.log)
            raise RuntimeError("Bank sent no TAN media list; see the bank codes in the log")
        available_names = [
            getattr(m, "tan_medium_name", str(m)) for m in media[1]
        ]
        logger.info("Available media: %s", available_names)

        # Find matching medium
        for medium in media[1]:
            medium_name = getattr(medium, "tan_medium_name", str(medium))
            if medium_name == settings.tan_medium:
                client.set_tan_medium(medium)
                logger.info("Saved preferences applied successfully")
                # Log what's being used (console only, not Telegram)
                print(f"Using: {settings.tan_mechanism_name} - {settings.tan_medium}")
                return True

        # Medium not found, need to re-select
        logger.warning(
            "Saved medium '%s' not found in available media: %s",
            settings.tan_medium, available_names,
        )
        io_output(io, f"Saved TAN medium '{settings.tan_medium}' no longer available.")
        return False

    # Log what's being used (console only, not Telegram)
    logger.info("Saved preferences applied (no medium needed)")
    print(f"Using: {settings.tan_mechanism_name}")
    return True


def _select_tan_mechanism(
    client: FinTS3PinTanClient,
    mechanisms: dict[str, Any],
    io: IOAdapter | None = None,
) -> tuple[str, str, Any]:
    """Prompt user to select TAN mechanism.

    Args:
        client: The FinTS client to configure.
        mechanisms: Available TAN mechanisms from bank.
        io: Optional IOAdapter for I/O operations.

    Returns:
        Tuple of (mechanism_key, mechanism_name, mechanism_object).
    """
    if len(mechanisms) == 1:
        key = list(mechanisms.keys())[0]
        mechanism = list(mechanisms.values())[0]
        name = getattr(mechanism, "name", str(mechanism))
        client.set_tan_mechanism(key)
        io_output(io, f"Using TAN mechanism: {name}")
        return key, name, mechanism

    io_output(io, "Multiple TAN mechanisms available. Which one do you prefer?")
    mech_list = list(mechanisms.items())
    for i, (key, value) in enumerate(mech_list):
        name = getattr(value, "name", str(value))
        io_output(io, f"{i} Function {key}: {name}")

    choice = get_valid_choice("Choice: ", len(mech_list) - 1, io=io)
    key, mechanism = mech_list[choice]
    name = getattr(mechanism, "name", str(mechanism))
    client.set_tan_mechanism(key)
    return key, name, mechanism


def _select_tan_medium(
    client: FinTS3PinTanClient,
    io: IOAdapter | None = None,
) -> str | None:
    """Prompt user to select TAN medium if needed.

    Args:
        client: The FinTS client to configure.
        io: Optional IOAdapter for I/O operations.

    Returns:
        Selected medium name or None if not needed.
    """
    io_output(io, "We need the name of the TAN medium, let's fetch them from the bank")
    media = client.get_tan_media()

    if len(media[1]) == 0:
        raise ValueError("No TAN media available")
    elif len(media[1]) == 1:
        medium = media[1][0]
        client.set_tan_medium(medium)
        name = getattr(medium, "tan_medium_name", str(medium))
        io_output(io, f"Using TAN medium: {name}")
        return name

    io_output(io, "Multiple TAN media available. Which one do you prefer?")
    for i, medium in enumerate(media[1]):
        name = getattr(medium, "tan_medium_name", str(medium))
        io_output(io, f"{i} {name}")

    choice = get_valid_choice("Choice: ", len(media[1]) - 1, io=io)
    selected = media[1][choice]
    client.set_tan_medium(selected)
    name = getattr(selected, "tan_medium_name", str(selected))
    return name


def interactive_cli_bootstrap(
    client: FinTS3PinTanClient,
    force_tan_selection: bool = False,
    io: IOAdapter | None = None,
    account: AccountConfig | None = None,
) -> None:
    """Bootstrap TAN mechanisms with input validation and preference saving.

    Replacement for fints.utils.minimal_interactive_cli_bootstrap
    that validates user input, saves preferences, and reuses them.

    Args:
        client: The FinTS client to configure.
        force_tan_selection: If True, force manual TAN selection even if saved.
        io: Optional IOAdapter for I/O operations.
        account: Optional AccountConfig for multi-account support.
    """
    # Determine env_path for loading/saving settings
    env_path = account.env_path if account is not None else None
    acct_name = account.name if account is not None else "default"
    logger.info("Interactive CLI bootstrap for account=%s, force_tan=%s", acct_name, force_tan_selection)

    # Fetch TAN mechanisms from bank if not already cached
    # Always ask the bank, also with a restored session: the saved state has no allowed list.
    # Clearing the mechanism makes python-fints ask with the saved system_id instead of
    # opening no dialog at all.
    logger.info("Fetching TAN mechanisms from bank")
    client.set_tan_mechanism(None)
    # A session file saved with the allowed list makes the one-step dialog crash (KeyError '999')
    client.allowed_security_functions = []
    client.fetch_tan_mechanisms()

    mechanisms = client.get_tan_mechanisms()
    logger.info("Available TAN mechanisms: %s", {k: getattr(v, "name", str(v)) for k, v in mechanisms.items()})
    if len(mechanisms) == 0:
        logger.error("No TAN mechanisms available")
        raise ValueError("No TAN mechanisms available")

    # Load saved preferences
    settings = get_settings(env_path)

    # Try to use saved preferences (unless forced to re-select)
    if not force_tan_selection:
        if _try_use_saved_preferences(client, settings, mechanisms, io):
            return

    logger.info("Manual TAN selection required")
    # Manual selection flow
    mech_key, mech_name, chosen_mechanism = _select_tan_mechanism(
        client, mechanisms, io
    )

    # Check if we need to select a TAN medium
    needs_medium = getattr(chosen_mechanism, "needs_tan_medium", None)
    supported_media = getattr(chosen_mechanism, "supported_media_number", 0)
    medium_name: str | None = None

    if needs_medium or supported_media > 0:
        medium_name = _select_tan_medium(client, io)

    # Save preferences for next time
    logger.info("Saving TAN preferences: mechanism=%s (%s), medium=%s", mech_key, mech_name, medium_name)
    save_tan_preferences(mech_key, mech_name, medium_name, env_path)
    io_output(io, "TAN preferences saved.")


def handle_tan_challenge(
    response: NeedTANResponse,
    io: IOAdapter | None = None,
) -> str:
    """Handle TAN challenge from bank.

    For decoupled TAN (BestSign app), prompts user to confirm on device.
    For other TAN methods, prompts for manual TAN entry.

    Args:
        response: The TAN challenge response from the bank.
        io: Optional IOAdapter for I/O operations.

    Returns:
        The TAN entered by user, or empty string for decoupled confirmation.
    """
    challenge = response.challenge
    logger.info("TAN challenge received, decoupled=%s", bool(response.challenge_hhduc))
    logger.debug("Challenge text: %s", challenge)
    io_output(io, "\nTAN Challenge:")

    if challenge:
        io_output(io, f"Challenge: {challenge}")

    # Check if this is a decoupled TAN (like BestSign)
    if response.challenge_hhduc:
        logger.info("Decoupled TAN (BestSign) — waiting for app confirmation")
        io_output(io, "\nPlease confirm this transaction in your BestSign app.")
        io_input(io, "Press Enter after confirming...")
        return ""

    # Check for flicker/photoTAN
    if response.challenge_hhduc:
        io_output(io, "\nFlicker code displayed (if terminal supports it):")
        try:
            terminal_flicker_unix(response.challenge_hhduc)
        except Exception:
            io_output(io, "(Flicker display not available on this terminal)")

    # Manual TAN entry
    tan = io_input(io, "\nEnter TAN: ").strip()
    return tan
