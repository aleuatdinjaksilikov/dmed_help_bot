"""SQLite storage: bot users and submitted test results (used by the admin panel)."""
import sqlite3
import time
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=5))  # Tashkent, no DST
DAY = 86400


class DB:
    def __init__(self, path) -> None:
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id         INTEGER PRIMARY KEY,
                username   TEXT,
                full_name  TEXT,
                first_seen INTEGER NOT NULL,
                last_seen  INTEGER NOT NULL,
                blocked    INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS results (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL,
                total      INTEGER NOT NULL,
                correct    INTEGER NOT NULL,
                answered   INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS results_created ON results(created_at);
            """
        )

    def touch_user(self, uid: int, username: str | None, full_name: str) -> None:
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                """INSERT INTO users (id, username, full_name, first_seen, last_seen)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET username = excluded.username,
                       full_name = excluded.full_name, last_seen = excluded.last_seen, blocked = 0""",
                (uid, username, full_name, now, now),
            )

    def add_result(self, uid: int, total: int, correct: int, answered: int) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO results (user_id, total, correct, answered, created_at) VALUES (?, ?, ?, ?, ?)",
                (uid, total, correct, answered, int(time.time())),
            )

    def set_blocked(self, uid: int) -> None:
        with self.conn:
            self.conn.execute("UPDATE users SET blocked = 1 WHERE id = ?", (uid,))

    def active_user_ids(self) -> list[int]:
        return [r[0] for r in self.conn.execute("SELECT id FROM users WHERE blocked = 0")]

    def stats(self) -> dict:
        now = int(time.time())
        today = int(datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        week = now - 7 * DAY
        q = lambda sql, *a: self.conn.execute(sql, a).fetchone()[0]  # noqa: E731
        return {
            "users": q("SELECT COUNT(*) FROM users"),
            "users_today": q("SELECT COUNT(*) FROM users WHERE first_seen >= ?", today),
            "users_week": q("SELECT COUNT(*) FROM users WHERE first_seen >= ?", week),
            "active_week": q("SELECT COUNT(*) FROM users WHERE last_seen >= ?", week),
            "blocked": q("SELECT COUNT(*) FROM users WHERE blocked = 1"),
            "tests": q("SELECT COUNT(*) FROM results"),
            "tests_today": q("SELECT COUNT(*) FROM results WHERE created_at >= ?", today),
            "tests_week": q("SELECT COUNT(*) FROM results WHERE created_at >= ?", week),
            "avg_pct": q("SELECT ROUND(AVG(100.0 * correct / total)) FROM results"),
        }
