"""SQLite snapshots retain evidence, before/after assessments, and the decision log."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from .domain.models import ShoppingSession


class SessionRepository:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS sessions "
                "(id TEXT PRIMARY KEY, owner_hash TEXT NOT NULL, payload TEXT NOT NULL)"
            )

    def create(self, session: ShoppingSession, owner_hash: str) -> None:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                "INSERT INTO sessions VALUES (?, ?, ?)",
                (session.id, owner_hash, session.model_dump_json()),
            )

    def get(self, session_id: str, owner_hash: str) -> ShoppingSession:
        with closing(sqlite3.connect(self.path)) as connection:
            return self._read(connection, session_id, owner_hash)

    @staticmethod
    def _read(connection: sqlite3.Connection, session_id: str, owner_hash: str) -> ShoppingSession:
        row = connection.execute(
            "SELECT payload FROM sessions WHERE id = ? AND owner_hash = ?",
            (session_id, owner_hash),
        ).fetchone()
        if row is None:
            raise KeyError(session_id)
        return ShoppingSession.model_validate_json(row[0])

    def update(
        self,
        session_id: str,
        owner_hash: str,
        transform: Callable[[ShoppingSession], ShoppingSession],
    ) -> ShoppingSession:
        # Serialize read-modify-write, so concurrent retries cannot spend a step twice.
        # Fixture lookups are local and fast. Real network providers will need jobs
        # with reservations instead of holding a database transaction during I/O.
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            session = transform(self._read(connection, session_id, owner_hash))
            connection.execute(
                "UPDATE sessions SET payload = ? WHERE id = ? AND owner_hash = ?",
                (session.model_dump_json(), session_id, owner_hash),
            )
            return session
