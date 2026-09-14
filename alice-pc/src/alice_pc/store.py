import hashlib
import secrets
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS responses (
                    key TEXT PRIMARY KEY, body TEXT NOT NULL, created REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS confirmations (
                    session TEXT PRIMARY KEY, expires REAL NOT NULL
                );
            """)
        path.chmod(0o600)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=0.5)
        try:
            with db:
                yield db
        finally:
            db.close()

    def owner(self) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key = 'owner'").fetchone()
            return str(row[0]) if row else None

    def new_pairing_code(self, *, replace_owner: bool = False) -> str:
        code = f"{secrets.randbelow(1_000_000):06d}"
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM settings WHERE key = 'owner'").fetchone():
                if not replace_owner:
                    raise ValueError(
                        "Компьютер уже привязан. Для смены владельца: pair --replace-owner"
                    )
                db.execute("DELETE FROM settings WHERE key = 'owner'")
            db.execute("DELETE FROM responses")
            db.execute("DELETE FROM confirmations")
            db.executemany(
                "INSERT OR REPLACE INTO settings VALUES (?, ?)",
                [
                    ("pair_hash", hashlib.sha256(code.encode()).hexdigest()),
                    ("pair_expires", str(time.time() + 600)),
                    ("pair_attempts", "0"),
                ],
            )
        return code

    def pair(self, user_id: str, code: str) -> bool:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            values = dict(db.execute("SELECT key, value FROM settings").fetchall())
            if (
                "owner" in values
                or float(values.get("pair_expires", "0")) < time.time()
                or int(values.get("pair_attempts", "5")) >= 5
            ):
                return False
            db.execute(
                "UPDATE settings SET value = ? WHERE key = 'pair_attempts'",
                (str(int(values["pair_attempts"]) + 1),),
            )
            if not secrets.compare_digest(
                hashlib.sha256(code.encode()).hexdigest(), values.get("pair_hash", "")
            ):
                return False
            db.execute("INSERT INTO settings VALUES ('owner', ?)", (user_id,))
            db.execute("DELETE FROM settings WHERE key LIKE 'pair_%'")
            return True

    def cached(self, key: str) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT body FROM responses WHERE key = ?", (key,)).fetchone()
            return str(row[0]) if row else None

    def cache(self, key: str, body: str) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM responses WHERE created < ?", (time.time() - 86400,))
            db.execute(
                "INSERT OR REPLACE INTO responses VALUES (?, ?, ?)", (key, body, time.time())
            )

    def request_lock(self, session: str) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM confirmations WHERE expires < ?", (time.time(),))
            db.execute(
                "INSERT OR REPLACE INTO confirmations VALUES (?, ?)", (session, time.time() + 30)
            )

    def consume_lock(self, session: str) -> bool:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT expires FROM confirmations WHERE session = ?", (session,)
            ).fetchone()
            db.execute("DELETE FROM confirmations WHERE session = ?", (session,))
            return bool(row and float(row[0]) >= time.time())
