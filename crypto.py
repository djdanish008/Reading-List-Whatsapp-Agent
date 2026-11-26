"""
Fernet helpers for encrypting OAuth credential JSON at rest.

Generate a key once, then store it in the FERNET_KEY environment variable
(Railway → Variables). Keep a backup of the key somewhere safe (password
manager). If you lose it, existing encrypted rows cannot be decrypted and
those users will have to Sign in with Google again.

    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

Add `cryptography` to requirements.txt.
"""

from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken


class CryptoError(RuntimeError):
    """Missing key, corrupt token, or invalid ciphertext."""


def _fernet() -> Fernet:
    key = os.environ.get("FERNET_KEY", "").strip()
    if not key:
        raise CryptoError(
            "FERNET_KEY is not set. Generate one with: "
            'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        )
    try:
        return Fernet(key.encode("ascii") if isinstance(key, str) else key)
    except Exception as exc:
        raise CryptoError("FERNET_KEY is not a valid Fernet key.") from exc


def encrypt(plaintext: str) -> str:
    """Encrypt a UTF-8 string (e.g. credentials.to_json()) and return a token string."""
    if not isinstance(plaintext, str):
        raise TypeError("encrypt() expects a str")
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt(token: str) -> str:
    """Decrypt a token produced by encrypt() and return the original string."""
    if not isinstance(token, str):
        raise TypeError("decrypt() expects a str")
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise CryptoError("Could not decrypt value. Wrong FERNET_KEY, or data is not a Fernet token.") from exc


def looks_encrypted(value: str) -> bool:
    """Fernet tokens are url-safe base64 and typically start with 'gAAAAA'."""
    return bool(value) and value.startswith("gAAAAA")


def load_creds_json(value: str) -> str:
    """
    Return the plaintext credentials JSON.

    After you run migrate_creds.py, every row should be encrypted.
    During a short rollout window this also accepts leftover plaintext
    JSON (starts with '{') so a missed row does not crash the bot.
    Re-encrypt that row the next time you save credentials.
    """
    if not value:
        raise CryptoError("Empty credentials value")
    if looks_encrypted(value):
        return decrypt(value)
    stripped = value.lstrip()
    if stripped.startswith("{"):
        return value
    # Neither Fernet nor JSON — fail closed rather than guess.
    return decrypt(value)


def migrate_plaintext_creds(conn) -> int:
    """
    Encrypt any users.creds values that are still plaintext JSON.

    Returns the number of rows updated. Safe to run more than once.
    Expected table: users(phone, creds, ...).
    """
    cur = conn.execute("SELECT phone, creds FROM users WHERE creds IS NOT NULL AND creds != ''")
    updated = 0
    for row in cur.fetchall():
        phone = row[0] if not hasattr(row, "keys") else row["phone"]
        creds = row[1] if not hasattr(row, "keys") else row["creds"]
        if not creds or looks_encrypted(creds):
            continue
        if not creds.lstrip().startswith("{"):
            # Unknown format — leave it for a human to inspect.
            continue
        conn.execute("UPDATE users SET creds = ? WHERE phone = ?", (encrypt(creds), phone))
        updated += 1
    if updated:
        conn.commit()
    return updated

