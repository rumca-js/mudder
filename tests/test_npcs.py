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
from src.engine.world import load_world, load_worlds
from src.main import CHARACTERS_DIR, DIALOGS_DIR, STARTER_WORLD_FILE, WORLDS_DIR
from src.server.ws import RoomBroadcaster

ORCHARD_WORLD_FILE = WORLDS_DIR / "orchard" / "world.json"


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
        self.assertIn("orchard:elder_druid", npcs)
        self.assertIn("orchard:druid_acolyte", npcs)
        self.assertIn("starter:marta", dialogs)
        self.assertIn("orchard:sylva", dialogs)
        self.assertIn("orchard:bram", dialogs)

    def test_dialog_combat_and_hostile_tick(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                worlds = load_worlds(WORLDS_DIR)
                world = worlds["starter"]
                orchard = worlds["orchard"]
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "npcs.db")
                db.initialize()
                try:
                    for w in (world, orchard):
                        await sync_world(db, w)
                        await seed_room_npcs(db, w, npc_templates)
                    await seed_room_npcs(db, world, npc_templates)  # Idempotent

                    tavern_npcs = await list_room_npcs(db, "starter:tavern")
                    self.assertEqual([n.name for n in tavern_npcs], ["Barkeep Marta"])
                    self.assertEqual(await list_room_npcs(db, "starter:gate"), [])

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
                        worlds=worlds,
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

                    # Move from tavern (3,2) to Oakvale portal (14,6) -> enters Silverleaf Orchard (2,6)
                    for step in ("s", "s", "s", "s", *(["e"] * 7), "n", "e", "e", "e", "s", "e"):
                        await engine.handle_command(char.id, step)
                    self.assertEqual(engine.players[char.id].world_id, "orchard")
                    self.assertEqual(engine.players[char.id].room_id, "orchard:gate")

                    # Walk from orchard:gate (2,6) to orchard:hollow (12,9)
                    for step in (*(["e"] * 8), "s", "e", "e", "s", "s"):
                        await engine.handle_command(char.id, step)
                    self.assertEqual(engine.players[char.id].room_id, "orchard:hollow")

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
                    self.assertEqual(await list_room_npcs(db, "orchard:hollow"), [])
                finally:
                    db.close()

        asyncio.run(_run())

    def test_hostile_npc_aggro_and_chase_within_4_cells(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                world = load_world(ORCHARD_WORLD_FILE)
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "aggro.db")
                db.initialize()
                try:
                    await sync_world(db, world)
                    await seed_room_npcs(db, world, npc_templates)

                    # Start at (7, 9) -> 5 cells west of Goblin Scout at (12, 9)
                    char = await create_character(
                        db,
                        name="Scout",
                        race="human",
                        char_class="warrior",
                        max_hp=24,
                        stamina=16,
                        mana=4,
                        room_id="orchard:gate",
                        world_id="orchard",
                        x=7,
                        y=9,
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

                    # Distance 5 (> 4): Goblin Scout stays at (12, 9)
                    inbox.clear()
                    await engine.process_tick(1)
                    goblin = next(n for n in await list_all_living_npcs(db) if n.name == "Goblin Scout")
                    self.assertEqual((goblin.x, goblin.y), (12, 9))
                    self.assertEqual(inbox, [])

                    # Step east twice to (9, 9) -> distance 3 (<= 4)
                    await engine.handle_command(char.id, "e")
                    await engine.handle_command(char.id, "e")
                    inbox.clear()

                    # Tick 2: Goblin Scout steps from (12, 9) to (11, 9)
                    await engine.process_tick(2)
                    goblin = next(n for n in await list_all_living_npcs(db) if n.name == "Goblin Scout")
                    self.assertEqual((goblin.x, goblin.y), (11, 9))
                    self.assertTrue(
                        any("spots you and rushes closer" in e.get("text", "") for e in inbox)
                    )

                    # Tick 3: steps to (10, 9) (now distance 1)
                    await engine.process_tick(3)
                    goblin = next(n for n in await list_all_living_npcs(db) if n.name == "Goblin Scout")
                    self.assertEqual((goblin.x, goblin.y), (10, 9))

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
                starter = load_world(STARTER_WORLD_FILE)
                world = load_world(ORCHARD_WORLD_FILE)
                self.assertEqual(world.spawn_point(), ("orchard:gate", 2, 6))
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "death.db")
                db.initialize()
                try:
                    await sync_world(db, starter)
                    await sync_world(db, world)
                    await seed_room_npcs(db, world, npc_templates)

                    # Spawn player at orchard:hollow (12, 9) with 2 HP (Goblin Scout deals 2 dmg)
                    char = await create_character(
                        db,
                        name="Fragile",
                        race="elf",
                        char_class="mage",
                        max_hp=12,
                        stamina=10,
                        mana=24,
                        room_id="orchard:hollow",
                        world_id="orchard",
                        x=12,
                        y=9,
                    )
                    from src.db.items import list_cell_items, list_character_items, seed_room_items, take_item_at
                    from src.db.npcs import update_character_vitals
                    from src.engine.items import load_item_templates
                    from src.engine.loop import CORPSE_LIFETIME_TICKS
                    from src.main import ITEMS_DIR

                    item_templates = load_item_templates(ITEMS_DIR)
                    await seed_room_items(db, starter, item_templates)
                    # Give Fragile the Brass Lantern from starter:square before dying at (12, 9)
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
                        room_id="orchard:hollow",
                        character=char.to_dict(),
                        x=12,
                        y=9,
                    )

                    inbox.clear()
                    await engine.process_tick(1)

                    self.assertTrue(
                        any("You were slain by Goblin Scout" in e.get("text", "") for e in inbox)
                    )
                    char_ev = next(e for e in inbox if e.get("type") == "character")
                    self.assertEqual(char_ev["character"]["hp"], 12)
                    self.assertEqual(char_ev["character"]["room_id"], "orchard:gate")
                    self.assertEqual((char_ev["character"]["x"], char_ev["character"]["y"]), (2, 6))

                    room_ev = next(e for e in inbox if e.get("type") == "room")
                    self.assertEqual(room_ev["room_id"], "orchard:gate")
                    self.assertEqual((room_ev["x"], room_ev["y"]), (2, 6))

                    # Inventory is empty; lantern & corpse are at death cell (12, 9)
                    self.assertEqual(await list_character_items(db, char.id), [])
                    death_items = await list_cell_items(
                        db, room_id="orchard:hollow", x=12, y=9, world_id="orchard"
                    )
                    names = [it.name for it in death_items]
                    self.assertIn("Brass Lantern", names)
                    self.assertIn("Body of Fragile", names)

                    # Corpse cannot be picked up
                    picked, err = await take_item_at(
                        db, char.id, "body", room_id="orchard:hollow", x=12, y=9, world_id="orchard"
                    )
                    self.assertIsNone(picked)
                    self.assertIn("cannot pick up", (err or "").lower())

                    # Corpse disappears after CORPSE_LIFETIME_TICKS ticks; lantern remains
                    for t in range(2, CORPSE_LIFETIME_TICKS + 2):
                        await engine.process_tick(t)
                    remaining_items = await list_cell_items(
                        db, room_id="orchard:hollow", x=12, y=9, world_id="orchard"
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
                world = load_world(ORCHARD_WORLD_FILE)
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
                        room_id="orchard:hollow",
                        world_id="orchard",
                        x=12,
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
                        room_id="orchard:hollow",
                        character=char.to_dict(),
                        x=12,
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
                world = load_world(ORCHARD_WORLD_FILE)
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
                        room_id="orchard:hollow",
                        world_id="orchard",
                        x=12,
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
                        room_id="orchard:hollow",
                        character=char.to_dict(),
                        x=12,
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

    def test_orchard_druids_and_portal_travel(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                worlds = load_worlds(WORLDS_DIR)
                starter = worlds["starter"]
                orchard = worlds["orchard"]
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "orchard.db")
                db.initialize()
                try:
                    for w in (starter, orchard):
                        await sync_world(db, w)
                        await seed_room_npcs(db, w, npc_templates)

                    grove_npcs = await list_room_npcs(db, "orchard:grove")
                    self.assertEqual(
                        sorted(n.name for n in grove_npcs),
                        ["Druid Bram", "Elder Druid Sylva"],
                    )

                    char = await create_character(
                        db,
                        name="Traveler",
                        race="elf",
                        char_class="mage",
                        max_hp=18,
                        stamina=10,
                        mana=20,
                        room_id="starter:square",
                        world_id="starter",
                        x=13,
                        y=6,
                    )
                    broadcaster = RoomBroadcaster()
                    engine = GameEngine(
                        world=starter,
                        broadcaster=broadcaster,
                        db=db,
                        npc_templates=npc_templates,
                        dialogs=dialogs,
                        worlds=worlds,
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
                        x=13,
                        y=6,
                    )

                    # Step east onto starter portal (14, 6) -> enters Silverleaf Orchard (2, 6)
                    inbox.clear()
                    await engine.handle_command(char.id, "e")
                    session = engine.players[char.id]
                    self.assertEqual(session.world_id, "orchard")
                    self.assertEqual(session.room_id, "orchard:gate")
                    self.assertEqual((session.x, session.y), (2, 6))

                    # Walk to orchard:grove (6, 4) and talk to Elder Druid Sylva
                    for step in ("e", "e", "e", "e", "n", "n"):
                        await engine.handle_command(char.id, step)
                    self.assertEqual(session.room_id, "orchard:grove")
                    inbox.clear()
                    await engine.handle_command(char.id, "talk sylva")
                    self.assertEqual(inbox[0]["type"], "dialog")
                    self.assertEqual(inbox[0]["npc"], "Elder Druid Sylva")

                    # Walk back to orchard portal (1, 6) -> returns to starter:square (13, 6)
                    for step in ("s", "s", "w", "w", "w", "w", "w"):
                        await engine.handle_command(char.id, step)
                    self.assertEqual(session.world_id, "starter")
                    self.assertEqual(session.room_id, "starter:square")
                    self.assertEqual((session.x, session.y), (13, 6))
                finally:
                    db.close()

        asyncio.run(_run())

    def test_empty_worlds_skipped_in_tick(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                from src.db.items import drop_all_inventory_and_spawn_corpse, list_cell_items
                from src.engine.loop import CORPSE_LIFETIME_TICKS

                worlds = load_worlds(WORLDS_DIR)
                starter = worlds["starter"]
                orchard = worlds["orchard"]
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "live_worlds.db")
                db.initialize()
                try:
                    for w in (starter, orchard):
                        await sync_world(db, w)
                        await seed_room_npcs(db, w, npc_templates)

                    # Spawn a corpse in orchard (empty world) and an active player in starter
                    fallen = await create_character(
                        db,
                        name="Fallen",
                        race="human",
                        char_class="warrior",
                        max_hp=20,
                        stamina=10,
                        mana=4,
                        room_id="orchard:gate",
                        world_id="orchard",
                        x=2,
                        y=6,
                    )
                    await drop_all_inventory_and_spawn_corpse(
                        db,
                        fallen.id,
                        character_name=fallen.name,
                        room_id="orchard:gate",
                        x=2,
                        y=6,
                        ticks_remaining=2,
                        world_id="orchard",
                    )

                    active = await create_character(
                        db,
                        name="Active",
                        race="human",
                        char_class="warrior",
                        max_hp=20,
                        stamina=10,
                        mana=4,
                        room_id="starter:square",
                        world_id="starter",
                        x=5,
                        y=6,
                    )
                    broadcaster = RoomBroadcaster()
                    engine = GameEngine(
                        world=starter,
                        broadcaster=broadcaster,
                        db=db,
                        npc_templates=npc_templates,
                        dialogs=dialogs,
                        worlds=worlds,
                    )
                    broadcaster.set_room_lookup(
                        lambda pid: engine.players[pid].room_id
                        if pid in engine.players
                        else None
                    )
                    await engine.add_player(
                        active.id,
                        active.name,
                        room_id="starter:square",
                        character=active.to_dict(),
                        x=5,
                        y=6,
                    )

                    for t in range(1, CORPSE_LIFETIME_TICKS + 3):
                        await engine.process_tick(t)

                    orchard_items = await list_cell_items(
                        db, room_id="orchard:gate", x=2, y=6, world_id="orchard"
                    )
                    self.assertIn("Body of Fallen", [it.name for it in orchard_items])
                finally:
                    db.close()

        asyncio.run(_run())

    def test_active_world_npc_cache_and_eviction(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                worlds = load_worlds(WORLDS_DIR)
                starter = worlds["starter"]
                orchard = worlds["orchard"]
                npc_templates = load_npc_templates(CHARACTERS_DIR)
                dialogs = load_dialogs(DIALOGS_DIR)
                db = Database(Path(tmpdir) / "cache.db")
                db.initialize()
                try:
                    for w in (starter, orchard):
                        await sync_world(db, w)
                        await seed_room_npcs(db, w, npc_templates)

                    char = await create_character(
                        db,
                        name="Observer",
                        race="elf",
                        char_class="mage",
                        max_hp=20,
                        stamina=10,
                        mana=20,
                        room_id="orchard:gate",
                        world_id="orchard",
                        x=2,
                        y=6,
                    )
                    broadcaster = RoomBroadcaster()
                    engine = GameEngine(
                        world=starter,
                        broadcaster=broadcaster,
                        db=db,
                        npc_templates=npc_templates,
                        dialogs=dialogs,
                        worlds=worlds,
                    )
                    broadcaster.set_room_lookup(
                        lambda pid: engine.players[pid].room_id
                        if pid in engine.players
                        else None
                    )
                    await engine.add_player(
                        char.id,
                        char.name,
                        room_id="orchard:gate",
                        character=char.to_dict(),
                        x=2,
                        y=6,
                    )

                    # First tick loads orchard NPCs into cache
                    await engine.process_tick(1)
                    self.assertIn("orchard", engine._npc_cache)
                    self.assertNotIn("starter", engine._npc_cache)

                    # Subsequent tick reuses cache without querying list_all_living_npcs
                    with patch(
                        "src.db.npcs.list_all_living_npcs",
                        wraps=list_all_living_npcs,
                    ) as spy_list:
                        await engine.process_tick(2)
                        spy_list.assert_not_called()

                    # Removing last player in orchard evicts its cache
                    await engine.remove_player(char.id)
                    self.assertNotIn("orchard", engine._npc_cache)
                finally:
                    db.close()

        asyncio.run(_run())
