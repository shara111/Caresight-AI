"""SQLite incident log. Only metadata is stored, never images or video."""
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

STATUSES = ("new", "confirmed", "false_alarm")


class IncidentStore:
    def __init__(self, path):
        self._path = str(path)
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    source TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    probability REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'new'
                )""")

    def _connect(self):
        db = sqlite3.connect(self._path)
        db.row_factory = sqlite3.Row
        return db

    def add(self, source, detail, probability):
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with closing(self._connect()) as db, db:
            cursor = db.execute(
                "INSERT INTO incidents (created_at, source, detail, probability) VALUES (?, ?, ?, ?)",
                (now, source, detail, probability))
            return cursor.lastrowid

    def list(self, limit=50):
        with closing(self._connect()) as db:
            rows = db.execute("SELECT * FROM incidents ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(r) for r in rows]

    def counts(self):
        with closing(self._connect()) as db:
            rows = db.execute("SELECT status, COUNT(*) FROM incidents GROUP BY status")
            return {**dict.fromkeys(STATUSES, 0), **{r[0]: r[1] for r in rows}}

    def set_status(self, incident_id, status):
        with closing(self._connect()) as db, db:
            return db.execute(
                "UPDATE incidents SET status = ? WHERE id = ?", (status, incident_id)).rowcount > 0
