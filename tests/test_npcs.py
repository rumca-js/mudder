"""Tests for NPC templates, dialog graphs, combat, and tick-driven behavior."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.db import (
    Database,
    create_character,
    get_world_flag,
    list_room_npcs,
    seed_room_npcs,
    sync_world,
)
from src.db.npcs import list_all_living_npcs
from src.engine.loop import GameEngine
from src.engine.npc import load_dialogs, load_npc_templates
from src.engine.world import load_world
from src.main import CHARACTERS_DIR, DIALOGS_DIR, STARTER_WORLD_FILE
from src.server.ws import RoomBroadcaster


def _fixed_randint(a: int, b: int) -> int:
    """Deterministic dice roll helper for combat tests (d20 -> 15, 1d4 -> 2)."""
    if (a, b) == (1, 20):
        return 15
    if (a, b) == (1, 4):
        return 2
    return a


class NpcAndTickTests(unittest.TestCase):
    """Verify NPCs, dialog choices, combat, and hostile tick attacks."""

    def setUp(self) -> None:
        patcher = patch("src.engine.combat.random.randint", side_effect=_fixed_randint)
        patcher.start()
        self.addCleanup(patcher.stop)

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
                        attributes={"strength": 16},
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

    def test_hostile_npc_aggro_and_chase_within_4_cells(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                world = load_world(STARTER_WORLD_FILE)
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "aggro.db")
                db.initialize()
                try:
                    await sync_world(db, world)
                    await seed_room_npcs(db, world, npc_templates)

                    # Start at (5, 4) -> 5 cells north of Goblin Scout at (5, 9)
                    char = await create_character(
                        db,
                        name="Scout",
                        race="human",
                        char_class="warrior",
                        max_hp=24,
                        stamina=16,
                        mana=4,
                        room_id="starter:square",
                        world_id="starter",
                        x=5,
                        y=4,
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
                        char.id,
                        char.name,
                        room_id=char.room_id,
                        character=char.to_dict(),
                        x=char.x,
                        y=char.y,
                    )

                    # Distance 5 (> 4): Goblin Scout stays at (5, 9)
                    inbox.clear()
                    await engine.process_tick(1)
                    goblin = next(n for n in await list_all_living_npcs(db) if n.name == "Goblin Scout")
                    self.assertEqual((goblin.x, goblin.y), (5, 9))
                    self.assertEqual(inbox, [])

                    # Step south twice to (5, 6) -> distance 3 (<= 4)
                    await engine.handle_command(char.id, "s")
                    await engine.handle_command(char.id, "s")
                    inbox.clear()

                    # Tick 2: Goblin Scout steps from (5, 9) to (5, 8)
                    await engine.process_tick(2)
                    goblin = next(n for n in await list_all_living_npcs(db) if n.name == "Goblin Scout")
                    self.assertEqual((goblin.x, goblin.y), (5, 8))
                    self.assertTrue(
                        any("spots you and rushes closer" in e.get("text", "") for e in inbox)
                    )

                    # Tick 3: steps to (5, 7) (now distance 1)
                    await engine.process_tick(3)
                    goblin = next(n for n in await list_all_living_npcs(db) if n.name == "Goblin Scout")
                    self.assertEqual((goblin.x, goblin.y), (5, 7))

                    # Tick 4: within melee range (dist 1) -> attacks!
                    inbox.clear()
                    await engine.process_tick(4)
                    char_ev = next(e for e in inbox if e.get("type") == "character")
                    self.assertEqual(char_ev["character"]["hp"], 22)
                finally:
                    db.close()

        asyncio.run(_run())

    def test_player_death_respawns_at_spawn_point(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                world = load_world(STARTER_WORLD_FILE)
                self.assertEqual(world.spawn_point(), ("starter:square", 5, 6))
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "death.db")
                db.initialize()
                try:
                    await sync_world(db, world)
                    await seed_room_npcs(db, world, npc_templates)

                    # Spawn player at starter:gate (5, 9) with 2 HP (Goblin Scout deals 2 dmg)
                    char = await create_character(
                        db,
                        name="Fragile",
                        race="elf",
                        char_class="mage",
                        max_hp=12,
                        stamina=10,
                        mana=24,
                        room_id="starter:gate",
                        world_id="starter",
                        x=5,
                        y=9,
                    )
                    from src.db.items import list_cell_items, list_character_items, seed_room_items, take_item_at
                    from src.db.npcs import update_character_vitals
                    from src.engine.items import load_item_templates
                    from src.engine.loop import CORPSE_LIFETIME_TICKS
                    from src.main import ITEMS_DIR

                    item_templates = load_item_templates(ITEMS_DIR)
                    await seed_room_items(db, world, item_templates)
                    # Give Fragile the Brass Lantern from starter:square before dying at (5, 9)
                    taken_lantern, _ = await take_item_at(
                        db, char.id, "lantern", room_id="starter:square", x=5, y=6
                    )
                    self.assertIsNotNone(taken_lantern)

                    await update_character_vitals(db, char.id, hp_delta=-10)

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
                        char.id,
                        char.name,
                        room_id="starter:gate",
                        character=char.to_dict(),
                        x=5,
                        y=9,
                    )

                    inbox.clear()
                    await engine.process_tick(1)

                    self.assertTrue(
                        any("You were slain by Goblin Scout" in e.get("text", "") for e in inbox)
                    )
                    char_ev = next(e for e in inbox if e.get("type") == "character")
                    self.assertEqual(char_ev["character"]["hp"], 12)
                    self.assertEqual(char_ev["character"]["room_id"], "starter:square")
                    self.assertEqual((char_ev["character"]["x"], char_ev["character"]["y"]), (5, 6))

                    room_ev = next(e for e in inbox if e.get("type") == "room")
                    self.assertEqual(room_ev["room_id"], "starter:square")
                    self.assertEqual((room_ev["x"], room_ev["y"]), (5, 6))

                    # Inventory is empty; lantern & corpse are at death cell (5, 9)
                    self.assertEqual(await list_character_items(db, char.id), [])
                    death_items = await list_cell_items(
                        db, room_id="starter:gate", x=5, y=9
                    )
                    names = [it.name for it in death_items]
                    self.assertIn("Brass Lantern", names)
                    self.assertIn("Body of Fragile", names)

                    # Corpse cannot be picked up
                    picked, err = await take_item_at(
                        db, char.id, "body", room_id="starter:gate", x=5, y=9
                    )
                    self.assertIsNone(picked)
                    self.assertIn("cannot pick up", (err or "").lower())

                    # Corpse disappears after CORPSE_LIFETIME_TICKS ticks; lantern remains
                    for t in range(2, CORPSE_LIFETIME_TICKS + 2):
                        await engine.process_tick(t)
                    remaining_items = await list_cell_items(
                        db, room_id="starter:gate", x=5, y=9
                    )
                    remaining_names = [it.name for it in remaining_items]
                    self.assertNotIn("Body of Fragile", remaining_names)
                    self.assertIn("Brass Lantern", remaining_names)
                finally:
                    db.close()

        asyncio.run(_run())

    def test_auto_combat_until_death_or_stop(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                world = load_world(STARTER_WORLD_FILE)
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "autocombat.db")
                db.initialize()
                try:
                    await sync_world(db, world)
                    await seed_room_npcs(db, world, npc_templates)

                    char = await create_character(
                        db,
                        name="Brawler",
                        race="human",
                        char_class="warrior",
                        max_hp=24,
                        stamina=16,
                        mana=4,
                        room_id="starter:gate",
                        world_id="starter",
                        x=5,
                        y=9,
                        attributes={"strength": 16},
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
                        char.id,
                        char.name,
                        room_id="starter:gate",
                        character=char.to_dict(),
                        x=5,
                        y=9,
                    )

                    # Initiate combat with single 'attack goblin' (10 -> 6 HP)
                    inbox.clear()
                    await engine.handle_command(char.id, "attack goblin")
                    self.assertIsNotNone(engine.players[char.id].combat_target_id)
                    self.assertTrue(
                        any("engage Goblin Scout in combat" in e.get("text", "") for e in inbox)
                    )

                    # Tick 1: auto-strikes Goblin (6 -> 2 HP) and Goblin hits back (24 -> 22 HP)
                    inbox.clear()
                    await engine.process_tick(1)
                    self.assertTrue(
                        any("hits Goblin Scout for 4 damage (2/10 HP)" in e.get("text", "") for e in inbox)
                    )
                    char_ev = next(e for e in inbox if e.get("type") == "character")
                    self.assertEqual(char_ev["character"]["hp"], 22)

                    # 'stop' disengages player auto-combat
                    inbox.clear()
                    await engine.handle_command(char.id, "stop")
                    self.assertIsNone(engine.players[char.id].combat_target_id)
                    self.assertTrue(
                        any("stop fighting and disengage" in e.get("text", "") for e in inbox)
                    )

                    # Tick 2: player no longer auto-attacks Goblin (Goblin stays at 2/10 HP)
                    inbox.clear()
                    await engine.process_tick(2)
                    self.assertFalse(
                        any("hits Goblin Scout" in e.get("text", "") for e in inbox)
                    )

                    # Re-engage and finish off Goblin
                    inbox.clear()
                    await engine.handle_command(char.id, "attack goblin")
                    self.assertIsNone(engine.players[char.id].combat_target_id)
                    self.assertTrue(
                        any("defeats Goblin Scout" in e.get("text", "") for e in inbox)
                    )
                finally:
                    db.close()

        asyncio.run(_run())

    def test_character_roles_defend_and_passive(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                world = load_world(STARTER_WORLD_FILE)
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "roles.db")
                db.initialize()
                try:
                    await sync_world(db, world)
                    await seed_room_npcs(db, world, npc_templates)

                    char = await create_character(
                        db,
                        name="Guardian",
                        race="dwarf",
                        char_class="warrior",
                        max_hp=28,
                        stamina=16,
                        mana=4,
                        room_id="starter:gate",
                        world_id="starter",
                        x=5,
                        y=9,
                        attributes={"strength": 16},
                        role="defend",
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
                        char.id,
                        char.name,
                        room_id="starter:gate",
                        character=char.to_dict(),
                        x=5,
                        y=9,
                    )

                    # Tick 1: Goblin attacks Guardian -> defend role auto-engages
                    inbox.clear()
                    await engine.process_tick(1)
                    self.assertIsNotNone(engine.players[char.id].combat_target_id)
                    self.assertTrue(
                        any("automatically defend yourself" in e.get("text", "") for e in inbox)
                    )

                    # Tick 2: Guardian auto-retaliates against Goblin Scout (10 -> 6 HP)
                    inbox.clear()
                    await engine.process_tick(2)
                    self.assertTrue(
                        any("hits Goblin Scout for 4 damage (6/10 HP)" in e.get("text", "") for e in inbox)
                    )

                    # Switch to passive role: disengages and blocks attack command
                    inbox.clear()
                    await engine.handle_command(char.id, "role passive")
                    self.assertIsNone(engine.players[char.id].combat_target_id)
                    await engine.handle_command(char.id, "attack goblin")
                    self.assertTrue(
                        any("passive" in e.get("text", "").lower() for e in inbox)
                    )

                    # Tick 3: Goblin attacks, but passive player never retaliates
                    inbox.clear()
                    await engine.process_tick(3)
                    self.assertIsNone(engine.players[char.id].combat_target_id)
                finally:
                    db.close()

        asyncio.run(_run())
