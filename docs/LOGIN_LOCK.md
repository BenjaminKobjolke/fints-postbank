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
  `LoginLockedError: Postbank login is locked since ...` before it connects to the bank.
  The command line prints only that message (no traceback) and exits with code 1. A refused
  login prints `Login refused by the bank: ...` the same way.
- **fints-postbank writes the file when the bank refuses the login:**
  - `FinTSClientPINError` (wrong PIN) or `FinTSClientTemporaryAuthError` (access locked).
    The python-fints fork raises `FinTSClientPINError` for `9040 Anmeldung fehlgeschlagen` in
    every dialog, also before the TAN media are fetched, and blocks the PIN for the rest of
    the run;
  - a python-fints `ValueError` whose text contains bank code `9040`, `9910`, `9930`, `9931`,
    `9942` or `3938`. Examples: `Could not find system_id (... 9040 Anmeldung fehlgeschlagen.)`
    (first login, no session file) and `Could not fetch TAN mechanisms (... 9040 ...)` (login
    with a saved session).
- Other errors do **not** write the lock. This includes `9800 Dialoginitialisierung abgebrochen`
  on its own, network errors and API errors.
- **Only a person removes the lock.** No run deletes it.
- A damaged or empty lock file still counts as locked.
- A refused login is tried once per run. The run keeps the session file and does not log in a
  second time.
- Every account that points at the same lock file stops together. With one shared file, one
  refused account stops every account in both tools. With one file per bank login, only that
  login stops; see [One Lock File per Bank Login](#one-lock-file-per-bank-login).

The daily failure alert (see [API_MODE.md](API_MODE.md#failure-alerts-xmpp)) still fires as before.

## Setup

Add the lock path to every account `.env.<name>` file, or to a plain `.env`:

```
SHARED_LOGIN_LOCK=D:\GIT\BenjaminKobjolke\banking-postbank-cli\login_lock.json
```

Point it at the CLI's `login_lock.json`, the file next to its `settings.json`. If
`SHARED_LOGIN_LOCK` is not set, the feature is off.

### One Lock File per Bank Login

The setting is read from each account file, so each bank login can have its own lock file. This
is the setup in use since 2026-12-10:

| Account file | Lock file |
|--------------|-----------|
| `.env.kobjolke` | `login_lock.kobjolke.json` |
| `.env.nr` | `login_lock.nr.json` |
| `.env.xida`, `.env.xida_erp_localhost`, `.env.xida_forecast_api` | `login_lock.xida.json` |

```
SHARED_LOGIN_LOCK=D:\GIT\BenjaminKobjolke\fints-postbank\login_lock.xida.json
```

- Use one file per **bank login** (`FINTS_USERNAME`), not per account file. The three xida files
  use the same login, so they share one lock.
- A refused login then stops only itself; the other logins keep running.
- These files are not the file banking-postbank-cli reads, so the two tools do not stop each
  other in this setup.
- `login_lock.*.json` is in `.gitignore`.

## Two Logins of One Person (xida and nr)

xida and nr are two Postbank logins with the same BestSign devices. Observed on 2026-12-10: each
time the forgot-password flow ("Zugangsdaten vergessen") set a new password for one login, the
other login was refused 1-2 minutes later with `9040 Anmeldung fehlgeschlagen`, on the website
too. The private login (kobjolke, own BestSign devices) was never affected. The cause at the bank
is not confirmed.

- Do not use the forgot-password flow for one login while the other one works. It breaks the
  other one.
- If one login is refused, leave its lock file in place and clarify with Postbank how both
  logins can hold a valid password at the same time.
- The BestSign device cannot replace the password. FinTS PIN/TAN needs the password in every
  message, and the bank checks it before it asks for a TAN.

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
| Same for `--list-tan` (no bootstrap) | `check_shared_login_lock()` / `lock_shared_login()` in `run_list_tan_mode()`, `src/fintts_postbank/list_tan_mode.py` |
| Auth-failure detection | `AUTH_ERRORS`, `AUTH_FAILURE_CODES`, `is_auth_failure()` in `src/fintts_postbank/client.py` |
| Lock on refused login during the main session | `except AUTH_ERRORS` in `src/fintts_postbank/update_api_mode.py` and `update_bot_mode.py` |
| Tests | `tests/test_shared_login_lock.py` |
