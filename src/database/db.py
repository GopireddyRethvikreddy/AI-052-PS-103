"""SQLite database connection and transaction management."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DEFAULT_DB_PATH = Path("output/marketplace.db")
SCHEMA_PATH = Path(__file__).parent / "schema.sql"


class Database:
    """Manages SQLite connections, schema initialization, and transactions."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None

    def connect(self) -> sqlite3.Connection:
        """Return an open SQLite connection with row_factory and foreign keys enabled."""
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON;")
        return self._conn

    def initialize(self) -> None:
        """Execute schema.sql to create all tables if they do not exist."""
        conn = self.connect()
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        conn.commit()

    def reset(self) -> None:
        """Drop and recreate the database for a clean run."""
        self.close()
        if str(self.db_path) != ":memory:" and self.db_path.exists():
            self.db_path.unlink()
        self.initialize()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Provide an atomic transaction context manager."""
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def close(self) -> None:
        """Close the active SQLite connection if open."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None
