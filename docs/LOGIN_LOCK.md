# Shared Login Lock

fints-postbank and [banking-postbank-cli](../../banking-postbank-cli) both log in to Postbank on a
schedule. They cannot share one login: fints-postbank uses FinTS/HBCI
(`hbci.postbank.de`), and the CLI logs in to the website (`banking.postbank.de`) in Chrome.
Postbank counts every failed login from either tool. If the tools keep retrying, the bank locks the
access and you have to change the password.

The shared login lock stops both tools after the first refused login.

## How It Works

The lock is one JSON file. Both tools read and write it in the same format:

```json
{
  "account": "nr",
  "reason": "FinTS: Could not find system_id (bank: 9800 ...; 9040 Anmeldung fehlgeschlagen.)",
  "time": "2026-12-09T16:45:24.212073Z"
}
```

- **While the file exists, neither tool logs in.** fints-postbank raises
  `RuntimeError: Postbank login is locked since ...` before it connects to the bank.
- **fints-postbank writes the file when the bank refuses the login:**
  - `FinTSClientPINError` (wrong PIN) or `FinTSClientTemporaryAuthError` (access locked);
  - a python-fints `ValueError` whose text contains bank code `9040`, `9910`, `9930`, `9931`,
    `9942` or `3938`. Example: `Could not find system_id (... 9040 Anmeldung fehlgeschlagen.)`.
- Other errors do **not** write the lock. This includes `9800 Dialoginitialisierung abgebrochen`
  on its own, network errors and API errors.
- **Only a person removes the lock.** No run deletes it.
- A damaged or empty lock file still counts as locked.
- The lock is global: one refused account stops every account in both tools.

The daily failure alert (see [API_MODE.md](API_MODE.md#failure-alerts-xmpp)) still fires as before.

## Setup

Add the lock path to every account `.env.<name>` file, or to a plain `.env`:

```
SHARED_LOGIN_LOCK=D:\GIT\BenjaminKobjolke\banking-postbank-cli\login_lock.json
```

Point it at the CLI's `login_lock.json`, the file next to its `settings.json`. If
`SHARED_LOGIN_LOCK` is not set, the feature is off.

## Unlocking

1. Read `account` and `reason` in the lock file.
2. Log in to Postbank manually with that account. Change the password if the bank asks.
3. Put the new password in `FINTS_PASSWORD` in `.env.<account>` (and in the CLI's `settings.json`
   if that account is there too).
4. Delete the lock file.

If you delete the lock before you fix the login, the next run fails and writes the lock again.

## Code

| What | Where |
|------|-------|
| Read / write / path helpers | `read_shared_login_lock()`, `write_shared_login_lock()`, `shared_login_lock_path()` in `src/fintts_postbank/config/settings.py` |
| Lock check before connecting, lock on bootstrap failure | `create_and_bootstrap_client()` in `src/fintts_postbank/client.py` |
| Auth-failure detection | `AUTH_ERRORS`, `AUTH_FAILURE_CODES`, `is_auth_failure()` in `src/fintts_postbank/client.py` |
| Lock on refused login during the main session | `except AUTH_ERRORS` in `src/fintts_postbank/update_api_mode.py` and `update_bot_mode.py` |
| Tests | `tests/test_shared_login_lock.py` |
