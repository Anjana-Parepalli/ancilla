"""SQLite snapshots retain evidence, before/after assessments, and the decision log."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from backend.app.services.shopping import ShoppingResult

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


class LiveShoppingRepository:
    """Stores browser-owned live shopping snapshots."""

    def __init__(self, path: Path):
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)

        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS live_shopping (
                    id TEXT PRIMARY KEY,
                    owner_hash TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 0
                )
                """
            )

    def create(
        self,
        result: ShoppingResult,
        owner_hash: str,
    ) -> str:
        snapshot_id = str(uuid4())

        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                """
                INSERT INTO live_shopping
                    (id, owner_hash, payload, status, version)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    owner_hash,
                    result.model_dump_json(),
                    "discovered",
                    0,
                ),
            )

        return snapshot_id

    def get(
        self,
        snapshot_id: str,
        owner_hash: str,
    ) -> tuple[ShoppingResult, str, int]:
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                """
                SELECT payload, status, version
                FROM live_shopping
                WHERE id = ? AND owner_hash = ?
                """,
                (snapshot_id, owner_hash),
            ).fetchone()

        if row is None:
            raise KeyError(snapshot_id)

        result = ShoppingResult.model_validate_json(row[0])

        return result, row[1], row[2]

    def save_assessment(
        self,
        snapshot_id: str,
        owner_hash: str,
        result: ShoppingResult,
        expected_version: int,
    ) -> bool:
        """Save an assessment only if the snapshot is unchanged."""

        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute(
                """
                UPDATE live_shopping
                SET payload = ?,
                    status = 'assessed',
                    version = version + 1
                WHERE id = ?
                  AND owner_hash = ?
                  AND version = ?
                  AND status = 'assessing'
                """,
                (
                    result.model_dump_json(),
                    snapshot_id,
                    owner_hash,
                    expected_version,
                ),
            )

            return cursor.rowcount == 1

    def reserve_assessment(
        self,
        snapshot_id: str,
        owner_hash: str,
        expected_version: int,
    ) -> bool:
        """Atomically reserve a snapshot for assessment."""

        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute(
                """
                UPDATE live_shopping
                SET status = 'assessing',
                version = version + 1
                WHERE id = ?
                AND owner_hash = ?
                AND version = ?
                AND status = 'discovered'
                """,
            (snapshot_id, owner_hash, expected_version),
            )

            return cursor.rowcount == 1

    def release_assessment(
        self,
        snapshot_id: str,
        owner_hash: str,
        expected_version: int,
    ) -> bool:
        """Release a failed assessment reservation."""

        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute(
                """
                UPDATE live_shopping
                SET status = 'discovered',
                    version = version + 1
                WHERE id = ?
                AND owner_hash = ?
                AND version = ?
                AND status = 'assessing'
                """,
                (snapshot_id, owner_hash, expected_version),
            )

            return cursor.rowcount == 1

    def reserve_investigation(
        self,
        snapshot_id: str,
        owner_hash: str,
        expected_version: int,
    ) -> bool:
        """Atomically reserve an assessed snapshot for investigation."""

        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute(
                """
                UPDATE live_shopping
                SET status = 'investigating',
                    version = version + 1
                WHERE id = ?
                  AND owner_hash = ?
                  AND version = ?
                  AND status = 'assessed'
                """,
                (snapshot_id, owner_hash, expected_version),
            )

            return cursor.rowcount == 1

    def save_investigation(
        self,
        snapshot_id: str,
        owner_hash: str,
        result: ShoppingResult,
        expected_version: int,
    ) -> bool:
        """Save investigation results only for the reserved version."""

        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute(
                """
                UPDATE live_shopping
                SET payload = ?,
                    status = 'assessed',
                    version = version + 1
                WHERE id = ?
                  AND owner_hash = ?
                  AND version = ?
                  AND status = 'investigating'
                """,
                (
                    result.model_dump_json(),
                    snapshot_id,
                    owner_hash,
                    expected_version,
                ),
            )

            return cursor.rowcount == 1

    def release_investigation(
        self,
        snapshot_id: str,
        owner_hash: str,
        expected_version: int,
    ) -> bool:
        """Release an investigation reservation after failure."""

        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute(
                """
                UPDATE live_shopping
                SET status = 'assessed',
                    version = version + 1
                WHERE id = ?
                  AND owner_hash = ?
                  AND version = ?
                  AND status = 'investigating'
                """,
                (snapshot_id, owner_hash, expected_version),
            )

            return cursor.rowcount == 1

    
    def save_failed_investigation(
        self,
        snapshot_id: str,
        owner_hash: str,
        result: ShoppingResult,
        expected_version: int,
    ) -> bool:
        """Persist a failed investigation and restore assessed status."""

        with closing(sqlite3.connect(self.path)) as connection, connection:
            cursor = connection.execute(
                """
                UPDATE live_shopping
                SET payload = ?,
                    status = 'assessed',
                    version = version + 1
                WHERE id = ?
                  AND owner_hash = ?
                  AND version = ?
                  AND status = 'investigating'
                """,
                (
                    result.model_dump_json(),
                    snapshot_id,
                    owner_hash,
                    expected_version,
                ),
            )

            return cursor.rowcount == 1