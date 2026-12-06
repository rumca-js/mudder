"""Tests for NPC templates, dialog graphs, combat, and tick-driven behavior."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from src.db import (
    Database,
    create_character,
    get_world_flag,
    list_room_npcs,
    seed_room_npcs,
    sync_world,
)
from src.engine.loop import GameEngine
from src.engine.npc import load_dialogs, load_npc_templates
from src.engine.world import load_world
from src.main import CHARACTERS_DIR, DIALOGS_DIR, STARTER_WORLD_FILE
from src.server.ws import RoomBroadcaster


class NpcAndTickTests(unittest.TestCase):
    """Verify NPCs, dialog choices, combat, and hostile tick attacks."""

    def test_load_npc_templates_and_dialogs(self) -> None:
        npcs = load_npc_templates(CHARACTERS_DIR)
        dialogs = load_dialogs(DIALOGS_DIR)
        self.assertIn("starter:innkeeper", npcs)
        self.assertIn("starter:goblin_scout", npcs)
        self.assertIn("starter:marta", dialogs)

    def test_dialog_combat_and_hostile_tick(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                world = load_world(STARTER_WORLD_FILE)
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "npcs.db")
                db.initialize()
                try:
                    await sync_world(db, world)
                    await seed_room_npcs(db, world, npc_templates)
                    await seed_room_npcs(db, world, npc_templates)  # Idempotent

                    tavern_npcs = await list_room_npcs(db, "starter:tavern")
                    self.assertEqual([n.name for n in tavern_npcs], ["Barkeep Marta"])

                    char = await create_character(
                        db,
                        name="Rowan",
                        race="human",
                        char_class="warrior",
                        max_hp=24,
                        stamina=16,
                        mana=4,
                        room_id="starter:tavern",
                        world_id="starter",
                        x=1,
                        y=0,
                    )

                    broadcaster = RoomBroadcaster()
                    engine = GameEngine(
                        world=world,
                        broadcaster=broadcaster,
                        db=db,
                        npc_templates=npc_templates,
                        dialogs=dialogs,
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

                    # Talk to Marta and choose option 1 -> sets flag & advances dialog
                    inbox.clear()
                    await engine.handle_command(char.id, "talk marta")
                    self.assertEqual(inbox[0]["type"], "dialog")
                    self.assertEqual(inbox[0]["npc"], "Barkeep Marta")

                    inbox.clear()
                    await engine.handle_command(char.id, "choose 1")
                    self.assertTrue(await get_world_flag(db, "starter:heard_gate_rumor"))
                    self.assertEqual(inbox[0]["type"], "dialog")

                    # Move from tavern (3,2) to gate (5,9): s*4, e*2, s*3
                    for step in ("s", "s", "s", "s", "e", "e", "s", "s", "s"):
                        await engine.handle_command(char.id, step)
                    self.assertEqual(engine.players[char.id].room_id, "starter:gate")

                    # Tick triggers hostile goblin attack (-2 HP -> 22/24)
                    inbox.clear()
                    await engine.process_tick(1)
                    char_ev = next(e for e in inbox if e.get("type") == "character")
                    self.assertEqual(char_ev["character"]["hp"], 22)

                    # Attack goblin 3 times (4 dmg * 3 = 12 >= 10 HP) -> defeats & awards 15 XP
                    await engine.handle_command(char.id, "attack goblin")
                    await engine.handle_command(char.id, "attack goblin")
                    inbox.clear()
                    await engine.handle_command(char.id, "attack goblin")
                    char_ev = next(e for e in inbox if e.get("type") == "character")
                    self.assertEqual(char_ev["character"]["xp"], 15)
                    self.assertEqual(await list_room_npcs(db, "starter:gate"), [])
                finally:
                    db.close()

        asyncio.run(_run())
