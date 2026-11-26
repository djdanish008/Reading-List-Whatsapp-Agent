"""
STOP / DISCONNECT handler for the WhatsApp reading-list bot.

Call this at the very top of gate(phone, text), before any other checks
(invites, daily limit, Claude). Example:

    from stop_handler import handle_disconnect

    def gate(phone, text):
        if text.strip().upper() in {"STOP", "DISCONNECT"}:
            return handle_disconnect(phone, db())   # use your existing db() helper
        ...

What it does:
  1. Loads the user, if any.
  2. Decrypts stored OAuth creds and POSTs the refresh token (or access
     token) to Google's revocation endpoint.
  3. Deletes that phone's rows from users, history, and pending.
  4. Returns a confirmation. The Google Sheet itself is left in the
     user's Drive — it is their file.

If the user is not in the database, it still returns a calm confirmation
so a stray STOP does not look like an error.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from crypto import load_creds_json

REVOKE_URL = "https://oauth2.googleapis.com/revoke"


def _revoke_google_token(creds_value: str) -> bool:
    """Revoke the refresh token (preferred) or access token. Returns True on HTTP 200."""
    try:
        info = json.loads(load_creds_json(creds_value))
    except Exception:
        return False
    token = info.get("refresh_token") or info.get("token") or info.get("access_token")
    if not token:
        return False
    data = urllib.parse.urlencode({"token": token}).encode("utf-8")
    req = urllib.request.Request(
        REVOKE_URL,
        data=data,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return 200 <= resp.status < 300
    except urllib.error.HTTPError:
        # Already revoked, or expired access token, etc. Local delete still proceeds.
        return False
    except Exception:
        return False


def handle_disconnect(phone: str, conn) -> str:
    """
    Revoke Google access and delete this phone's data from our database.

    `conn` should be an open sqlite3 connection (the same helper the rest
    of the app uses, e.g. db()). This function commits the deletes itself.
    """
    row = conn.execute(
        "SELECT creds FROM users WHERE phone = ?", (phone,)
    ).fetchone()

    if row is None:
        return (
            "You're not connected to this bot, and we have no account data "
            "stored for this number."
        )

    creds = row[0] if not hasattr(row, "keys") else row["creds"]
    revoked = False
    if creds:
        revoked = _revoke_google_token(creds)

    # Delete this user's rows. Invite codes are shared and are left alone.
    conn.execute("DELETE FROM pending WHERE phone = ?", (phone,))
    try:
        conn.execute("DELETE FROM history WHERE phone = ?", (phone,))
    except Exception:
        # Some early schemas may not have a history table.
        pass
    conn.execute("DELETE FROM users WHERE phone = ?", (phone,))
    conn.commit()

    revoke_line = (
        "Google access has been revoked."
        if revoked
        else (
            "If a Google connection was on file, we deleted it here. "
            "You can also revoke access at https://myaccount.google.com/permissions"
        )
    )
    return (
        "Disconnected. Your tokens, phone number, sheet ID, and message "
        "history have been deleted from our database. "
        + revoke_line
        + " The reading-list Google Sheet stays in your Drive — it's yours. "
        "You can delete that sheet yourself if you no longer want it."
    )

