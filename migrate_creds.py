"""
One-time migration: encrypt any plaintext users.creds rows with Fernet.

Run on a machine that can see the SQLite file (locally, or a Railway
one-off:  railway run python migrate_creds.py).

    export DB_PATH=/data/bot.db          # or your local path
    export FERNET_KEY='...'              # the same key the app will use
    python migrate_creds.py

Safe to run more than once. Prints how many rows were updated.
Back up bot.db first if you can.
"""

from __future__ import annotations

import os
import sqlite3
import sys

from crypto import migrate_plaintext_creds


def main() -> int:
    path = os.environ.get("DB_PATH", "").strip()
    if not path:
        print("Set DB_PATH to your SQLite file (e.g. /data/bot.db)", file=sys.stderr)
        return 1
    if not os.environ.get("FERNET_KEY", "").strip():
        print(
            "Set FERNET_KEY first. Generate one with:\n"
            '  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"',
            file=sys.stderr,
        )
        return 1
    if not os.path.exists(path):
        print(f"Database not found: {path}", file=sys.stderr)
        return 1

    conn = sqlite3.connect(path)
    try:
        n = migrate_plaintext_creds(conn)
    finally:
        conn.close()
    print(f"Encrypted {n} plaintext creds row(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

