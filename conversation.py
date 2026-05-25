import sqlite3
import threading
import os
import logging
from datetime import datetime, timedelta, timezone

log = logging.getLogger(__name__)

DB_PATH = os.environ.get("DB_PATH", "data/conversations.db")
CONVERSATION_TTL_HOURS = 2


class ConversationTracker:
    def __init__(self):
        self._lock = threading.Lock()
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        self._init_db()

    def _conn(self):
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self):
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS conversations (
                    twilio_number   TEXT NOT NULL,
                    customer_number TEXT NOT NULL,
                    last_message_at TEXT NOT NULL,
                    PRIMARY KEY (twilio_number, customer_number)
                );
                CREATE TABLE IF NOT EXISTS events (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id   TEXT NOT NULL,
                    event_type  TEXT NOT NULL,
                    logged_at   TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_client_month
                    ON events (client_id, logged_at);
            """)

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def update_conversation(self, twilio_number: str, customer_number: str):
        """Record the most recent customer message timestamp."""
        now = self._now()
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO conversations (twilio_number, customer_number, last_message_at)
                VALUES (?, ?, ?)
                ON CONFLICT(twilio_number, customer_number)
                DO UPDATE SET last_message_at = excluded.last_message_at
                """,
                (twilio_number, customer_number, now),
            )
        log.debug(f"Conversation updated: {twilio_number} <-> {customer_number}")

    def get_recent_customer(self, twilio_number: str) -> str | None:
        """Return the most recently active customer within TTL, or None."""
        cutoff = (
            datetime.now(timezone.utc) - timedelta(hours=CONVERSATION_TTL_HOURS)
        ).isoformat()
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT customer_number FROM conversations
                WHERE twilio_number = ? AND last_message_at > ?
                ORDER BY last_message_at DESC
                LIMIT 1
                """,
                (twilio_number, cutoff),
            ).fetchone()
        return row["customer_number"] if row else None

    def log_event(self, client_id: str, event_type: str):
        """Log a billable event for monthly reporting."""
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT INTO events (client_id, event_type, logged_at) VALUES (?, ?, ?)",
                (client_id, event_type, self._now()),
            )

    def get_monthly_stats(self, client_id: str) -> dict:
        """Return event counts for the current calendar month."""
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT event_type, COUNT(*) as cnt
                FROM events
                WHERE client_id = ? AND logged_at >= ?
                GROUP BY event_type
                """,
                (client_id, month_start),
            ).fetchall()
        return {row["event_type"]: row["cnt"] for row in rows}
