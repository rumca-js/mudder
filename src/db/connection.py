"""SQLAlchemy SQLite WAL engine, session helpers, and single-writer coordination."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session

from src.db.models import Base, ItemModel, NpcModel, WorldFlagModel

T = TypeVar("T")


def create_sqlite_engine(db_path: str | Path) -> Engine:
    """Create a SQLAlchemy Engine configured for SQLite WAL mode."""
    raw_path = str(db_path)
    if raw_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{db_path}"
    else:
        url = "sqlite:///:memory:"

    engine = create_engine(
        url,
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_conn, _connection_record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode = WAL;")
        cursor.execute("PRAGMA synchronous = NORMAL;")
        cursor.execute("PRAGMA busy_timeout = 5000;")
        cursor.execute("PRAGMA foreign_keys = ON;")
        cursor.close()

    return engine


def init_schema(engine: Engine) -> None:
    """Create all ORM tables if they do not already exist."""
    Base.metadata.create_all(engine)
    _ensure_table_columns(
        engine,
        "characters",
        {
            "strength": "INTEGER NOT NULL DEFAULT 10",
            "dexterity": "INTEGER NOT NULL DEFAULT 10",
            "constitution": "INTEGER NOT NULL DEFAULT 10",
            "intelligence": "INTEGER NOT NULL DEFAULT 10",
            "wisdom": "INTEGER NOT NULL DEFAULT 10",
            "charisma": "INTEGER NOT NULL DEFAULT 10",
            "role": "TEXT NOT NULL DEFAULT 'defend'",
        },
    )
    _ensure_table_columns(
        engine,
        "npcs",
        {
            "world_id": "TEXT",
            "x": "INTEGER",
            "y": "INTEGER",
        },
    )
    _ensure_table_columns(
        engine,
        "items",
        {
            "world_id": "TEXT",
            "x": "INTEGER",
            "y": "INTEGER",
        },
    )


def _ensure_table_columns(
    engine: Engine, table_name: str, columns: dict[str, str]
) -> None:
    """Add missing columns to an existing SQLite table."""
    with engine.begin() as conn:
        rows = conn.execute(text(f"PRAGMA table_info({table_name});")).fetchall()
        existing = {row[1] for row in rows}
        for col, ddl in columns.items():
            if col not in existing:
                conn.execute(
                    text(f"ALTER TABLE {table_name} ADD COLUMN {col} {ddl};")
                )


class Database:
    """SQLAlchemy database manager with concurrent reads and single-writer serialization."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self._write_lock = asyncio.Lock()
        self._engine: Engine | None = None

    @property
    def engine(self) -> Engine:
        """Return the initialized SQLAlchemy Engine."""
        if self._engine is None:
            self._engine = create_sqlite_engine(self.db_path)
        return self._engine

    def initialize(self) -> None:
        """Create the engine and ensure all schema tables exist."""
        init_schema(self.engine)

    def close(self) -> None:
        """Dispose the SQLAlchemy engine and connection pool."""
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    async def read(self, fn: Callable[[Session], T]) -> T:
        """Execute a read-only operation using a SQLAlchemy Session."""

        def _run() -> T:
            with Session(self.engine) as session:
                return fn(session)

        return await asyncio.to_thread(_run)

    async def write(self, fn: Callable[[Session], T]) -> T:
        """Serialize write operations through a single writer lock."""
        async with self._write_lock:
            engine = self.engine

            def _run() -> T:
                with Session(engine) as session:
                    with session.begin():
                        return fn(session)

            return await asyncio.to_thread(_run)


def reset_full_database(db_path: str | Path) -> None:
    """Delete the SQLite database file and any WAL/SHM sidecars."""
    path = Path(db_path)
    if str(path) == ":memory:":
        return
    for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
        if candidate.exists():
            candidate.unlink()


def reset_world_state(db: Database) -> None:
    """Clear NPCs, unowned ground items, and world flags while keeping characters."""
    db.initialize()
    with Session(db.engine) as session:
        with session.begin():
            session.query(NpcModel).delete()
            session.query(ItemModel).filter(ItemModel.owner_character_id.is_(None)).delete()
            session.query(WorldFlagModel).delete()
