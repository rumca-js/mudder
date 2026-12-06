"""Unit tests for SQLAlchemy SQLite WAL configuration, ORM schema, and concurrency."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import func, inspect, select, text

from src.db import Database, WorldFlagModel, create_sqlite_engine, init_schema


class DatabaseTests(unittest.TestCase):
    """Verify WAL pragmas, ORM schema creation, and serialized writes with concurrent reads."""

    def test_wal_pragmas_and_schema_tables(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "mudder.db"
            engine = create_sqlite_engine(db_path)
            try:
                with engine.connect() as conn:
                    journal_mode = conn.execute(text("PRAGMA journal_mode;")).scalar_one()
                    busy_timeout = conn.execute(text("PRAGMA busy_timeout;")).scalar_one()
                    foreign_keys = conn.execute(text("PRAGMA foreign_keys;")).scalar_one()

                    self.assertEqual(journal_mode.lower(), "wal")
                    self.assertEqual(busy_timeout, 5000)
                    self.assertEqual(foreign_keys, 1)

                init_schema(engine)
                init_schema(engine)  # Idempotent

                tables = set(inspect(engine).get_table_names())
                expected = {
                    "worlds",
                    "rooms",
                    "characters",
                    "items",
                    "npcs",
                    "world_flags",
                }
                self.assertTrue(expected.issubset(tables))
            finally:
                engine.dispose()

    def test_concurrent_reads_and_serialized_writes(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                db = Database(Path(tmpdir) / "concurrent.db")
                db.initialize()
                try:
                    async def write_flag(idx: int) -> None:
                        await db.write(
                            lambda session: session.add(
                                WorldFlagModel(key=f"flag:{idx}", value_json=str(idx))
                            )
                        )

                    async def read_count() -> int:
                        return await db.read(
                            lambda session: session.scalar(
                                select(func.count()).select_from(WorldFlagModel)
                            )
                            or 0
                        )

                    tasks = []
                    for i in range(25):
                        tasks.append(write_flag(i))
                        tasks.append(read_count())

                    results = await asyncio.gather(*tasks)
                    read_counts = [r for r in results if isinstance(r, int)]
                    self.assertTrue(all(0 <= count <= 25 for count in read_counts))

                    final_count = await read_count()
                    self.assertEqual(final_count, 25)
                finally:
                    db.close()

        asyncio.run(_run())
