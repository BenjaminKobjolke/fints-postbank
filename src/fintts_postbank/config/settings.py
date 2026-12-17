"""Environment-based settings for FinTS authentication."""

import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

logger = logging.getLogger("fintts_postbank.config.settings")

# Cache parsed env files to avoid repeated parsing (and repeated warnings)
_dotenv_cache: dict[Path, dict[str, str | None]] = {}


def _cached_dotenv_values(path: Path) -> dict[str, str | None]:
    """Parse a .env file, caching the result per path."""
    if path not in _dotenv_cache:
        _dotenv_cache[path] = dotenv_values(path)
    return _dotenv_cache[path]


@dataclass(frozen=True)
class Settings:
    """FinTS authentication settings loaded from environment."""

    username: str
    password: str
    tan_mechanism: str | None = None
    tan_mechanism_name: str | None = None
    tan_medium: str | None = None


@dataclass(frozen=True)
class TelegramSettings:
    """Telegram bot settings loaded from environment."""

    bot_token: str | None = None
    allowed_chat_ids: set[int] | None = None
    allowed_user_ids: set[int] | None = None


@dataclass(frozen=True)
class XmppSettings:
    """XMPP bot settings loaded from environment."""

    jid: str | None = None
    password: str | None = None
    default_receiver: str | None = None
    allowed_jids: frozenset[str] | None = None
    resource: str = "fints-bot"
    connect_timeout: int = 30
    verify_cert: bool = True


@dataclass(frozen=True)
class BotUpdateSettings:
    """Settings for --update-bot mode (bot notification without API)."""

    telegram_target_user_id: int | None = None
    transaction_days: int = 30


@dataclass(frozen=True)
class ApiSettings:
    """API settings for erp-api integration."""

    api_url: str
    api_email: str
    api_password: str
    api_company_id: int
    api_bank_account_id: int
    transaction_start_date: date
    telegram_target_user_id: int | None = None


def _get_project_root() -> Path:
    """Get the project root directory."""
    return Path(__file__).parent.parent.parent.parent


def _get_value(
    key: str,
    env_values: dict[str, str | None] | None,
    default: str | None = None,
) -> str | None:
    """Get a config value from env_values dict or os.getenv fallback.

    Args:
        key: Environment variable name.
        env_values: Pre-loaded env values (from dotenv_values), or None.
        default: Default value if not found.

    Returns:
        The value, or default.
    """
    if env_values is not None:
        val = env_values.get(key)
        if val is not None:
            return val
    return os.getenv(key, default)


def _load_env(env_path: Path | None = None) -> dict[str, str | None] | None:
    """Load env values from a specific path, or load default .env.

    Args:
        env_path: Specific .env file to load. If None, loads default .env.

    Returns:
        Dict of env values if env_path given, None otherwise (uses os.getenv).
    """
    if env_path is not None:
        return _cached_dotenv_values(env_path)

    # Default: load into os.environ
    project_root = _get_project_root()
    load_dotenv(project_root / ".env")
    return None


def get_settings(env_path: Path | None = None) -> Settings:
    """Load settings from environment variables.

    Args:
        env_path: Optional specific .env file to load from.

    Returns:
        Settings object with username and password.

    Raises:
        ValueError: If required environment variables are missing.
    """
    env_values = _load_env(env_path)

    username = _get_value("FINTS_USERNAME", env_values)
    password = _get_value("FINTS_PASSWORD", env_values)

    if not username:
        raise ValueError("FINTS_USERNAME environment variable is required")
    if not password:
        raise ValueError("FINTS_PASSWORD environment variable is required")

    # Load optional TAN preferences
    tan_mechanism = _get_value("FINTS_TAN_MECHANISM", env_values)
    tan_mechanism_name = _get_value("FINTS_TAN_MECHANISM_NAME", env_values)
    tan_medium = _get_value("FINTS_TAN_MEDIUM", env_values)

    return Settings(
        username=username,
        password=password,
        tan_mechanism=tan_mechanism,
        tan_mechanism_name=tan_mechanism_name,
        tan_medium=tan_medium,
    )


def get_telegram_settings(env_path: Path | None = None) -> TelegramSettings:
    """Load Telegram bot settings from environment variables.

    Args:
        env_path: Optional specific .env file to load from.

    Returns:
        TelegramSettings object with bot token and allowed chat IDs.
    """
    env_values = _load_env(env_path)

    bot_token = _get_value("TELEGRAM_BOT_TOKEN", env_values)

    # Parse allowed chat IDs (comma-separated list)
    allowed_chat_ids_str = _get_value("TELEGRAM_ALLOWED_CHAT_IDS", env_values, "")
    allowed_chat_ids: set[int] | None = None

    if allowed_chat_ids_str and allowed_chat_ids_str.strip():
        try:
            allowed_chat_ids = {
                int(chat_id.strip())
                for chat_id in allowed_chat_ids_str.split(",")
                if chat_id.strip()
            }
        except ValueError:
            pass  # Invalid format, treat as no whitelist

    # Parse allowed user IDs (comma-separated list)
    allowed_user_ids_str = _get_value("TELEGRAM_ALLOWED_USER_IDS", env_values, "")
    allowed_user_ids: set[int] | None = None

    if allowed_user_ids_str and allowed_user_ids_str.strip():
        try:
            allowed_user_ids = {
                int(user_id.strip())
                for user_id in allowed_user_ids_str.split(",")
                if user_id.strip()
            }
        except ValueError:
            pass  # Invalid format, treat as no whitelist

    return TelegramSettings(
        bot_token=bot_token,
        allowed_chat_ids=allowed_chat_ids,
        allowed_user_ids=allowed_user_ids,
    )


def get_bot_mode(env_path: Path | None = None) -> str:
    """Get the bot mode from environment variable.

    Args:
        env_path: Optional specific .env file to load from.

    Returns:
        Bot mode: "console", "telegram", or "xmpp"
    """
    env_values = _load_env(env_path)

    mode = (_get_value("BOT_MODE", env_values, "console") or "console").lower().strip()
    if mode not in ("console", "telegram", "xmpp"):
        return "console"
    return mode


def get_xmpp_settings(env_path: Path | None = None) -> XmppSettings:
    """Load XMPP bot settings from environment variables.

    Args:
        env_path: Optional specific .env file to load from.

    Returns:
        XmppSettings object with XMPP configuration.
    """
    env_values = _load_env(env_path)

    jid = _get_value("XMPP_JID", env_values)
    password = _get_value("XMPP_PASSWORD", env_values)
    default_receiver = _get_value("XMPP_DEFAULT_RECEIVER", env_values)

    # Parse allowed JIDs (comma-separated list)
    allowed_jids_str = _get_value("XMPP_ALLOWED_JIDS", env_values, "")
    allowed_jids: frozenset[str] | None = None

    if allowed_jids_str and allowed_jids_str.strip():
        allowed_jids = frozenset(
            jid_item.strip().lower()
            for jid_item in allowed_jids_str.split(",")
            if jid_item.strip()
        )

    # Parse optional settings with defaults
    resource = _get_value("XMPP_RESOURCE", env_values, "fints-bot") or "fints-bot"

    connect_timeout_str = _get_value("XMPP_CONNECT_TIMEOUT", env_values, "30") or "30"
    try:
        connect_timeout = int(connect_timeout_str)
    except ValueError:
        connect_timeout = 30

    # Only an explicit "false" disables verification, so typos stay secure
    verify_cert_str = _get_value("XMPP_VERIFY_CERT", env_values, "true") or "true"
    verify_cert = verify_cert_str.strip().lower() != "false"

    return XmppSettings(
        jid=jid,
        password=password,
        default_receiver=default_receiver,
        allowed_jids=allowed_jids,
        resource=resource,
        connect_timeout=connect_timeout,
        verify_cert=verify_cert,
    )


def get_bot_update_settings(env_path: Path | None = None) -> BotUpdateSettings:
    """Load bot-update settings from environment variables.

    Args:
        env_path: Optional specific .env file to load from.

    Returns:
        BotUpdateSettings object with bot-update configuration.
    """
    env_values = _load_env(env_path)

    telegram_target_user_id: int | None = None
    target_str = _get_value("TELEGRAM_TARGET_USER_ID", env_values)
    if target_str:
        try:
            telegram_target_user_id = int(target_str)
        except ValueError:
            pass

    transaction_days = 30
    days_str = _get_value("TRANSACTION_DAYS", env_values)
    if days_str:
        try:
            transaction_days = int(days_str)
        except ValueError:
            pass

    return BotUpdateSettings(
        telegram_target_user_id=telegram_target_user_id,
        transaction_days=transaction_days,
    )


def _parse_date_value(value: str) -> date | None:
    """Parse a date value that can be absolute (YYYY-MM-DD) or relative.

    Supported relative formats:
        N-days-ago, N-weeks-ago, N-months-ago

    Args:
        value: Date string to parse.

    Returns:
        Parsed date, or None if the format is invalid.
    """
    value = value.strip()

    # Try absolute date first
    try:
        return date.fromisoformat(value)
    except ValueError:
        pass

    # Try relative format: N-days-ago, N-weeks-ago, N-months-ago
    match = re.match(r"^(\d+)-(days?|weeks?|months?)-ago$", value, re.IGNORECASE)
    if not match:
        return None

    amount = int(match.group(1))
    unit = match.group(2).lower().rstrip("s")  # normalize: "months" -> "month"
    today = date.today()

    if unit == "day":
        return today - timedelta(days=amount)
    if unit == "week":
        return today - timedelta(weeks=amount)
    if unit == "month":
        # Subtract months by adjusting year/month
        month = today.month - amount
        year = today.year
        while month < 1:
            month += 12
            year -= 1
        # Clamp day to valid range for target month
        import calendar

        max_day = calendar.monthrange(year, month)[1]
        day = min(today.day, max_day)
        return date(year, month, day)

    return None


def get_api_settings(env_path: Path | None = None) -> ApiSettings:
    """Load API settings from environment variables.

    Args:
        env_path: Optional specific .env file to load from.

    Returns:
        ApiSettings object with API configuration.

    Raises:
        ValueError: If required environment variables are missing or invalid.
    """
    env_values = _load_env(env_path)

    api_url = _get_value("API_URL", env_values)
    api_email = _get_value("API_EMAIL", env_values)
    api_password = _get_value("API_PASSWORD", env_values)
    api_company_id_str = _get_value("API_COMPANY_ID", env_values)
    api_bank_account_id_str = _get_value("API_BANK_ACCOUNT_ID", env_values)
    telegram_target_user_id_str = _get_value("TELEGRAM_TARGET_USER_ID", env_values)
    transaction_start_date_str = _get_value("TRANSACTION_START_DATE", env_values)

    # Validate required fields
    missing = []
    if not api_url:
        missing.append("API_URL")
    if not api_email:
        missing.append("API_EMAIL")
    if not api_password:
        missing.append("API_PASSWORD")
    if not api_company_id_str:
        missing.append("API_COMPANY_ID")
    if not api_bank_account_id_str:
        missing.append("API_BANK_ACCOUNT_ID")
    if not transaction_start_date_str:
        missing.append("TRANSACTION_START_DATE")

    if missing:
        raise ValueError(f"Missing required environment variables: {', '.join(missing)}")

    # Parse integer fields
    try:
        api_company_id = int(api_company_id_str)  # type: ignore[arg-type]
    except ValueError as err:
        raise ValueError(
            f"API_COMPANY_ID must be an integer, got: {api_company_id_str}"
        ) from err

    try:
        api_bank_account_id = int(api_bank_account_id_str)  # type: ignore[arg-type]
    except ValueError as err:
        raise ValueError(
            f"API_BANK_ACCOUNT_ID must be an integer, got: {api_bank_account_id_str}"
        ) from err

    # Parse telegram target user ID (optional — only needed in telegram bot mode)
    telegram_target_user_id: int | None = None
    if telegram_target_user_id_str:
        try:
            telegram_target_user_id = int(telegram_target_user_id_str)
        except ValueError as err:
            raise ValueError(
                f"TELEGRAM_TARGET_USER_ID must be an integer, got: {telegram_target_user_id_str}"
            ) from err

    # Parse transaction start date (YYYY-MM-DD or relative like "2-months-ago")
    transaction_start_date = _parse_date_value(transaction_start_date_str)  # type: ignore[arg-type]
    if transaction_start_date is None:
        raise ValueError(
            f"TRANSACTION_START_DATE must be YYYY-MM-DD or N-days-ago / N-months-ago, "
            f"got: {transaction_start_date_str}"
        )

    return ApiSettings(
        api_url=api_url,  # type: ignore[arg-type]
        api_email=api_email,  # type: ignore[arg-type]
        api_password=api_password,  # type: ignore[arg-type]
        api_company_id=api_company_id,
        api_bank_account_id=api_bank_account_id,
        transaction_start_date=transaction_start_date,
        telegram_target_user_id=telegram_target_user_id,
    )


def _get_env_path(env_path: Path | None = None) -> Path:
    """Get the path to the .env file.

    Args:
        env_path: Optional specific .env file path. If None, uses default .env.
    """
    if env_path is not None:
        return env_path
    project_root = _get_project_root()
    return project_root / ".env"


def save_tan_preferences(
    mechanism: str,
    mechanism_name: str,
    medium: str | None = None,
    env_path: Path | None = None,
) -> None:
    """Save TAN preferences to .env file.

    Updates or adds TAN preference variables in the .env file.

    Args:
        mechanism: TAN mechanism function number (e.g., "920").
        mechanism_name: TAN mechanism name (e.g., "BestSign").
        medium: TAN medium name (e.g., "BennyHauptHandy"), optional.
        env_path: Optional specific .env file to write to.
    """
    target_path = _get_env_path(env_path)
    logger.info(
        "Saving TAN preferences to %s: mechanism=%s, name=%s, medium=%s",
        target_path, mechanism, mechanism_name, medium,
    )

    # Read existing content
    if target_path.exists():
        content = target_path.read_text(encoding="utf-8")
        lines = content.splitlines()
    else:
        lines = []

    # Variables to update/add
    updates = {
        "FINTS_TAN_MECHANISM": mechanism,
        "FINTS_TAN_MECHANISM_NAME": mechanism_name,
    }
    if medium:
        updates["FINTS_TAN_MEDIUM"] = medium

    # Variables to remove when medium is not needed
    removals: set[str] = set()
    if not medium:
        removals.add("FINTS_TAN_MEDIUM")

    # Track which variables were updated
    updated_vars: set[str] = set()

    # Update existing lines
    new_lines = []
    for line in lines:
        # Remove stale variables
        if any(line.startswith(f"{var}=") for var in removals):
            continue

        updated = False
        for var_name, var_value in updates.items():
            if line.startswith(f"{var_name}="):
                new_lines.append(f"{var_name}={var_value}")
                updated_vars.add(var_name)
                updated = True
                break
        if not updated:
            new_lines.append(line)

    # Add missing variables
    for var_name, var_value in updates.items():
        if var_name not in updated_vars:
            new_lines.append(f"{var_name}={var_value}")

    # Write back
    target_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    # Invalidate cache so subsequent reads see updated values
    if target_path in _dotenv_cache:
        del _dotenv_cache[target_path]


def _get_session_path(account_name: str | None = None) -> Path:
    """Get the path to the session file.

    Args:
        account_name: Optional account name for per-account session files.
    """
    project_root = _get_project_root()
    if account_name and account_name != "default":
        return project_root / f".fints_session.{account_name}"
    return project_root / ".fints_session"


def claim_daily_error_notice(
    account_name: str | None = None, env_path: Path | None = None
) -> bool:
    """Return True at most once per calendar day per account (marks the day as used).

    An edit of the account .env file (e.g. new password) re-allows a notice
    on the same day.

    Args:
        account_name: Optional account name for per-account marker files.
        env_path: Optional account .env file; defaults to the project .env.
    """
    project_root = _get_project_root()
    suffix = f".{account_name}" if account_name and account_name != "default" else ""
    path = project_root / f".fints_error_notified{suffix}"
    env_file = env_path or project_root / ".env"
    today = date.today().isoformat()
    if (
        path.exists()
        and path.read_text(encoding="utf-8").strip() == today
        and not (env_file.exists() and env_file.stat().st_mtime > path.stat().st_mtime)
    ):
        return False
    path.write_text(today, encoding="utf-8")
    return True


def shared_login_lock_path(env_path: Path | None = None) -> Path | None:
    """Path of the login lock shared with banking-postbank-cli, or None if not configured.

    Args:
        env_path: Optional account .env file; falls back to the project .env / environment.
    """
    value = _get_value("SHARED_LOGIN_LOCK", _load_env(env_path))
    return Path(value) if value else None


def read_shared_login_lock(env_path: Path | None = None) -> dict[str, str] | None:
    """Return the shared login lock if it exists, else None.

    Same JSON format as banking-postbank-cli's login_lock.json.
    """
    path = shared_login_lock_path(env_path)
    if path is None or not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}  # a damaged lock must never unlock the run
    if not isinstance(data, dict):
        data = {}
    return {k: str(data.get(k, "")) for k in ("account", "reason", "time")}


def write_shared_login_lock(
    account: str | None, reason: str, env_path: Path | None = None
) -> None:
    """Write the shared login lock so both tools stop logging in until a person deletes it."""
    path = shared_login_lock_path(env_path)
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = {
        "account": account or "default",
        "reason": reason,
        "time": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    path.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    logger.error("Wrote shared login lock %s: %s", path, reason)


def save_client_state(data: bytes, account_name: str | None = None) -> None:
    """Save client state to file for session reuse.

    Args:
        data: Serialized client state from client.deconstruct().
        account_name: Optional account name for per-account session files.
    """
    session_path = _get_session_path(account_name)
    session_path.write_bytes(data)
    logger.info("Saved client state to %s (%d bytes)", session_path, len(data))


def load_client_state(account_name: str | None = None) -> bytes | None:
    """Load saved client state if available.

    Args:
        account_name: Optional account name for per-account session files.

    Returns:
        Serialized client state bytes, or None if not available.
    """
    session_path = _get_session_path(account_name)
    if session_path.exists():
        data = session_path.read_bytes()
        logger.info("Loaded client state from %s (%d bytes)", session_path, len(data))
        return data
    logger.info("No client state at %s", session_path)
    return None


def clear_client_state(account_name: str | None = None) -> None:
    """Remove saved client state file.

    Args:
        account_name: Optional account name for per-account session files.
    """
    session_path = _get_session_path(account_name)
    if session_path.exists():
        session_path.unlink()
