"""Tests for race/class templates, character persistence, and login flow."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from src.db import (
    Database,
    create_character,
    get_character_by_name,
    list_characters,
    sync_world,
    update_character_location,
)
from src.engine.character import compute_starting_stats, load_classes, load_races
from src.engine.world import load_world
from src.main import CLASSES_FILE, RACES_FILE, STARTER_WORLD_FILE, create_app


class CharacterPersistenceTests(unittest.TestCase):
    """Verify character templates, DB CRUD, and WebSocket room persistence."""

    def test_load_races_and_classes(self) -> None:
        races = load_races(RACES_FILE)
        classes = load_classes(CLASSES_FILE)
        self.assertIn("elf", races)
        self.assertIn("mage", classes)

        max_hp, stamina, mana = compute_starting_stats(races["elf"], classes["mage"])
        self.assertEqual((max_hp, stamina, mana), (12, 10, 24))

    def test_character_db_crud(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                world = load_world(STARTER_WORLD_FILE)
                db = Database(Path(tmpdir) / "chars.db")
                db.initialize()
                try:
                    await sync_world(db, world)
                    created = await create_character(
                        db,
                        name="Lyra",
                        race="elf",
                        char_class="rogue",
                        max_hp=16,
                        stamina=18,
                        mana=10,
                        room_id="starter:square",
                        world_id="starter",
                        x=1,
                        y=1,
                    )
                    self.assertEqual(created.name, "Lyra")

                    fetched = await get_character_by_name(db, "lyra")
                    self.assertIsNotNone(fetched)
                    assert fetched is not None
                    self.assertEqual(fetched.id, created.id)

                    await update_character_location(
                        db,
                        created.id,
                        room_id="starter:tavern",
                        world_id="starter",
                        x=1,
                        y=0,
                    )
                    all_chars = await list_characters(db)
                    self.assertEqual(len(all_chars), 1)
                    self.assertEqual(all_chars[0].room_id, "starter:tavern")
                finally:
                    db.close()

        asyncio.run(_run())

    def test_api_character_creation_and_reconnect_resume(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            app = create_app(
                world_file=STARTER_WORLD_FILE,
                races_file=RACES_FILE,
                classes_file=CLASSES_FILE,
                db_path=Path(tmpdir) / "app.db",
                tick_interval=0.05,
            )

            with TestClient(app) as client:
                tpl = client.get("/api/templates").json()
                self.assertTrue(any(r["id"] == "dwarf" for r in tpl["races"]))
                self.assertTrue(any(c["id"] == "warrior" for c in tpl["classes"]))

                create_res = client.post(
                    "/api/characters",
                    json={"name": "Thorin", "race": "dwarf", "class": "warrior"},
                )
                self.assertEqual(create_res.status_code, 201)
                char = create_res.json()["character"]
                self.assertEqual(char["max_hp"], 28)

                dup_res = client.post(
                    "/api/characters",
                    json={"name": "thorin", "race": "human", "class": "rogue"},
                )
                self.assertEqual(dup_res.status_code, 409)

                # First session: move south 3 tiles to starter:gate (5, 9)
                with client.websocket_connect(f"/ws?character_id={char['id']}") as ws:
                    self.assertEqual(ws.receive_json()["type"], "character")
                    room_ev = ws.receive_json()
                    self.assertEqual(room_ev["room_id"], "starter:square")

                    for _ in range(3):
                        ws.send_json({"command": "s"})
                        moved_ev = ws.receive_json()
                    self.assertEqual(moved_ev["room_id"], "starter:gate")
                    self.assertEqual((moved_ev["x"], moved_ev["y"]), (5, 9))

                # Second session: resumes at starter:gate (5, 9)
                with client.websocket_connect(f"/ws?character_id={char['id']}") as ws:
                    self.assertEqual(ws.receive_json()["type"], "character")
                    resumed_ev = ws.receive_json()
                    self.assertEqual(resumed_ev["room_id"], "starter:gate")
                    self.assertEqual((resumed_ev["x"], resumed_ev["y"]), (5, 9))
