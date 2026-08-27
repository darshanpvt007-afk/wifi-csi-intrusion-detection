"""
config.py

Application configuration for the CSI intrusion dashboard API.
"""

from __future__ import annotations

import os


class Config:
    """Default (production/local-run) configuration."""

    #: Path to the SQLite database file used for alert history + baseline.
    DATABASE_PATH: str = os.environ.get("CSI_DB_PATH", "csi_dashboard.sqlite3")

    #: Hard cap enforced by Flask/Werkzeug at the request level — any
    #: request whose body exceeds this is rejected with 413 before the
    #: route handler even runs.
    MAX_CONTENT_LENGTH: int = 10 * 1024 * 1024  # 10 MB

    #: Same limit, re-exposed for the explicit in-route validation in
    #: validators.py (defense in depth if MAX_CONTENT_LENGTH is ever
    #: bypassed, e.g. a proxy that strips Content-Length).
    MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024  # 10 MB

    JSON_SORT_KEYS: bool = False


class TestConfig(Config):
    """Configuration used by the test suite (see tests/test_routes.py)."""

    TESTING: bool = True
    # DATABASE_PATH is overridden per-test to a temporary file so tests
    # never touch a real/shared database.
