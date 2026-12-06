"""Tests for item templates, room seeding, inventory commands, and world flags."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from src.db import (
    CharacterModel,
    Database,
    create_character,
    get_world_flag,
    list_room_items,
    seed_room_items,
    sync_world,
)
from src.engine.items import load_item_templates
from src.engine.loop import GameEngine
from src.engine.world import load_world
from src.main import ITEMS_DIR, STARTER_WORLD_FILE
from src.server.ws import RoomBroadcaster


class ItemsAndFlagsTests(unittest.TestCase):
    """Verify item templates, idempotent seeding, inventory commands, and world flags."""

    def test_load_item_templates(self) -> None:
        templates = load_item_templates(ITEMS_DIR)
        self.assertIn("starter:lantern", templates)
        self.assertIn("starter:rusty_key", templates)
        self.assertIn("starter:iron_sword", templates)
        self.assertIn("starter:healing_potion", templates)

    def test_seed_and_inventory_commands(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                world = load_world(STARTER_WORLD_FILE)
                templates = load_item_templates(ITEMS_DIR)
                db = Database(Path(tmpdir) / "items.db")
                db.initialize()
                try:
                    await sync_world(db, world)
                    await seed_room_items(db, world, templates)
                    await seed_room_items(db, world, templates)  # Idempotent

                    square_items = await list_room_items(db, "starter:square")
                    self.assertEqual([i.name for i in square_items], ["Brass Lantern"])

                    char = await create_character(
                        db,
                        name="Kael",
                        race="human",
                        char_class="warrior",
                        max_hp=24,
                        stamina=16,
                        mana=4,
                        room_id="starter:square",
                        world_id="starter",
                        x=1,
                        y=1,
                    )
                    # Lower HP so healing potion recovery can be verified
                    await db.write(
                        lambda s: setattr(s.get(CharacterModel, char.id), "hp", 10)
                    )

                    broadcaster = RoomBroadcaster()
                    engine = GameEngine(
                        world=world,
                        broadcaster=broadcaster,
                        db=db,
                        item_templates=templates,
                    )
                    broadcaster.set_room_lookup(
                        lambda pid: engine.players[pid].room_id
                        if pid in engine.players
                        else None
                    )
                    inbox: list[dict] = []

                    async def send_fn(ev: dict) -> None:
                        inbox.append(ev)

                    broadcaster.register(char.id, send_fn)
                    await engine.add_player(
                        char.id, char.name, room_id=char.room_id, character=char.to_dict()
                    )

                    # Take lantern in square
                    inbox.clear()
                    await engine.handle_command(char.id, "take lantern")
                    self.assertTrue(any("Brass Lantern" in e.get("text", "") for e in inbox))

                    # Equip lantern (off_hand)
                    inbox.clear()
                    await engine.handle_command(char.id, "equip lantern")
                    self.assertTrue(any("off_hand" in e.get("text", "") for e in inbox))

                    # Move to tavern (w, w, n, n, n, n), take key, use key -> sets world_flag
                    for step in ("w", "w", "n", "n", "n", "n"):
                        await engine.handle_command(char.id, step)
                    await engine.handle_command(char.id, "take key")
                    await engine.handle_command(char.id, "use key")
                    flag = await get_world_flag(db, "starter:cellar_unlocked")
                    self.assertTrue(flag)

                    # Move back to square (s*4, e*2) then east*3 to market, take & use healing potion
                    for step in ("s", "s", "s", "s", "e", "e", "e", "e", "e"):
                        await engine.handle_command(char.id, step)
                    await engine.handle_command(char.id, "take potion")
                    inbox.clear()
                    await engine.handle_command(char.id, "use potion")
                    self.assertTrue(any("recover 8 HP" in e.get("text", "") for e in inbox))
                    char_ev = next(e for e in inbox if e.get("type") == "character")
                    self.assertEqual(char_ev["character"]["hp"], 18)

                    # Drop lantern in market
                    inbox.clear()
                    await engine.handle_command(char.id, "drop lantern")
                    market_items = await list_room_items(db, "starter:market")
                    self.assertTrue(any(i.name == "Brass Lantern" for i in market_items))
                finally:
                    db.close()

        asyncio.run(_run())
