"""
database.py

SQLite persistence layer for the CSI intrusion dashboard. Owns all SQL —
no other module should import sqlite3 or write queries directly.

Two tables:
    - alerts:   append-only history of detected anomalies.
    - baseline: a single row (id=1) holding the current empty-room
                feature vector. Only ``set_baseline`` ever writes to it.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Dict, Iterator, List, Optional, TypedDict

__all__ = [
    "AlertRecord",
    "BaselineRecord",
    "init_db",
    "insert_alert",
    "fetch_alerts",
    "count_alerts",
    "get_latest_alert",
    "get_baseline",
    "set_baseline",
]


class AlertRecord(TypedDict):
    id: int
    created_at: str
    distance: float
    severity: str
    message: str


class BaselineRecord(TypedDict):
    features: Dict[str, float]
    set_at: str


_SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    distance REAL NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS baseline (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    features_json TEXT NOT NULL,
    set_at TEXT NOT NULL
);
"""


@contextmanager
def _get_connection(db_path: str) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection, commit on success, always close."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: str) -> None:
    """Create the alerts/baseline tables if they don't already exist.

    Args:
        db_path: Filesystem path to the SQLite database file.
    """
    with _get_connection(db_path) as conn:
        conn.executescript(_SCHEMA)


def insert_alert(db_path: str, distance: float, severity: str, message: str) -> AlertRecord:
    """Insert a new alert row.

    Args:
        db_path: Path to the SQLite database file.
        distance: Distance from baseline that triggered this alert.
        severity: Severity label (e.g. "warning" or "alert").
        message: Human-readable description of the alert.

    Returns:
        The newly created alert as a dict, including its assigned id and
        server-generated UTC timestamp.
    """
    created_at = datetime.now(timezone.utc).isoformat()
    with _get_connection(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO alerts (created_at, distance, severity, message) VALUES (?, ?, ?, ?)",
            (created_at, distance, severity, message),
        )
        alert_id = cursor.lastrowid
    return {
        "id": alert_id,
        "created_at": created_at,
        "distance": distance,
        "severity": severity,
        "message": message,
    }


def fetch_alerts(db_path: str, limit: int = 50, since: Optional[str] = None) -> List[AlertRecord]:
    """Fetch recent alerts, most recent first.

    Args:
        db_path: Path to the SQLite database file.
        limit: Maximum number of rows to return.
        since: Optional ISO-8601 timestamp string; if given, only alerts
            with ``created_at >= since`` are returned.

    Returns:
        A list of alert dicts, newest first.
    """
    query = "SELECT id, created_at, distance, severity, message FROM alerts"
    params: list = []
    if since:
        query += " WHERE created_at >= ?"
        params.append(since)
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)

    with _get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def count_alerts(db_path: str) -> int:
    """Return the total number of alerts ever recorded."""
    with _get_connection(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM alerts").fetchone()
    return int(row["c"])


def get_latest_alert(db_path: str) -> Optional[AlertRecord]:
    """Return the single most recent alert, or None if there are none."""
    with _get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, created_at, distance, severity, message "
            "FROM alerts ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    return dict(row) if row is not None else None


def get_baseline(db_path: str) -> Optional[BaselineRecord]:
    """Return the current baseline record, or None if never set."""
    with _get_connection(db_path) as conn:
        row = conn.execute("SELECT features_json, set_at FROM baseline WHERE id = 1").fetchone()
    if row is None:
        return None
    return {"features": json.loads(row["features_json"]), "set_at": row["set_at"]}


def set_baseline(db_path: str, features: Dict[str, float]) -> BaselineRecord:
    """Replace the current baseline (the only write path for baseline data).

    Args:
        db_path: Path to the SQLite database file.
        features: The new empty-room feature vector.

    Returns:
        The stored baseline record (features + server-generated timestamp).
    """
    set_at = datetime.now(timezone.utc).isoformat()
    features_json = json.dumps(features)
    with _get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO baseline (id, features_json, set_at) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET "
            "features_json = excluded.features_json, set_at = excluded.set_at",
            (features_json, set_at),
        )
    return {"features": features, "set_at": set_at}
