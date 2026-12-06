"""Unit tests for world loading, command parsing, room broadcasting, and tick loop."""

from __future__ import annotations

import asyncio
import unittest
from pathlib import Path

from src.engine.loop import GameEngine, GameTickLoop
from src.engine.parser import parse_command
from src.engine.world import load_world
from src.server.ws import RoomBroadcaster

STARTER_WORLD = Path(__file__).resolve().parent.parent / "data" / "worlds" / "starter" / "world.json"


class ParserTests(unittest.TestCase):
    """Verify command parsing and normalization."""

    def test_directions_and_look_and_help(self) -> None:
        self.assertEqual(parse_command("n").verb, "move")
        self.assertEqual(parse_command("n").target, "north")
        self.assertEqual(parse_command("SOUTH").target, "south")
        self.assertEqual(parse_command("go east").target, "east")
        self.assertEqual(parse_command("l").verb, "look")
        self.assertEqual(parse_command("look").verb, "look")
        self.assertEqual(parse_command("?").verb, "help")
        self.assertEqual(parse_command("help").verb, "help")

    def test_say_shout_empty_and_unknown(self) -> None:
        say_cmd = parse_command("say Hello world!")
        self.assertEqual(say_cmd.verb, "say")
        self.assertEqual(say_cmd.target, "Hello world!")

        shout_cmd = parse_command("shout Anyone there?")
        self.assertEqual(shout_cmd.verb, "shout")
        self.assertEqual(shout_cmd.target, "Anyone there?")

        self.assertEqual(parse_command("   ").verb, "empty")
        self.assertEqual(parse_command("dance").verb, "unknown")


class EngineAndBroadcastTests(unittest.TestCase):
    """Verify starter world, room-scoped broadcasting, movement, and tick loop."""

    def test_starter_world_loads(self) -> None:
        world = load_world(STARTER_WORLD)
        self.assertEqual(world.id, "starter")
        self.assertEqual(world.start_room_id, "starter:square")
        square = world.get_room("starter:square")
        self.assertIsNotNone(square)
        assert square is not None
        self.assertEqual(square.exits["north"], "starter:tavern")
        self.assertEqual((square.x, square.y), (5, 6))
        self.assertEqual((world.width, world.height), (16, 12))
        self.assertEqual(len(world.tiles), 16 * 12)

    def test_room_scoped_say_and_world_shout(self) -> None:
        async def _run() -> None:
            world = load_world(STARTER_WORLD)
            broadcaster = RoomBroadcaster()
            engine = GameEngine(world=world, broadcaster=broadcaster)
            broadcaster.set_room_lookup(
                lambda pid: engine.players[pid].room_id if pid in engine.players else None
            )

            inbox: dict[str, list[dict]] = {"p1": [], "p2": []}

            async def send_p1(ev: dict) -> None:
                inbox["p1"].append(ev)

            async def send_p2(ev: dict) -> None:
                inbox["p2"].append(ev)

            broadcaster.register("p1", send_p1)
            broadcaster.register("p2", send_p2)

            await engine.add_player("p1", "Alice")
            await engine.add_player("p2", "Bob")
            inbox["p1"].clear()
            inbox["p2"].clear()

            # Both in starter:square -> say reaches both
            await engine.handle_command("p1", "say Hi Bob")
            self.assertEqual(len(inbox["p1"]), 1)
            self.assertEqual(len(inbox["p2"]), 1)
            self.assertEqual(inbox["p2"][0]["text"], "Alice says: Hi Bob")

            # Move Bob to starter:tavern: w, w, n, n, n, n
            inbox["p1"].clear()
            inbox["p2"].clear()
            for step in ("w", "w", "n", "n", "n", "n"):
                await engine.handle_command("p2", step)
            self.assertEqual(engine.players["p2"].room_id, "starter:tavern")
            self.assertEqual((engine.players["p2"].x, engine.players["p2"].y), (3, 2))
            self.assertTrue(any("leaves to the north" in e["text"] for e in inbox["p1"]))
            self.assertEqual(inbox["p2"][-1]["room_id"], "starter:tavern")

            # Alice says in square -> Bob in tavern does NOT receive it
            inbox["p1"].clear()
            inbox["p2"].clear()
            await engine.handle_command("p1", "say Quiet message")
            self.assertEqual(len(inbox["p1"]), 1)
            self.assertEqual(len(inbox["p2"]), 0)

            # Alice shouts -> Bob in tavern DOES receive it
            await engine.handle_command("p1", "shout Echoes!")
            self.assertEqual(len(inbox["p2"]), 1)
            self.assertEqual(inbox["p2"][0]["text"], "Alice shouts: Echoes!")

        asyncio.run(_run())

    def test_tick_loop_runs_and_stops(self) -> None:
        async def _run() -> None:
            ticks: list[int] = []

            async def on_tick(n: int) -> None:
                ticks.append(n)

            loop = GameTickLoop(tick_interval=0.01, on_tick=on_tick)
            loop.start()
            self.assertTrue(loop.running)
            await asyncio.sleep(0.05)
            await loop.stop()
            self.assertFalse(loop.running)
            self.assertGreaterEqual(len(ticks), 2)

        asyncio.run(_run())
