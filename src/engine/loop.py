"""Core game engine and async background game tick loop."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from src.engine.combat import handle_npc_command, handle_role_command, process_world_tick
from src.engine.item_commands import handle_item_command
from src.engine.items import ItemTemplate
from src.engine.npc import DialogGraph, NpcTemplate
from src.engine.parser import parse_command
from src.engine.session import (
    CORPSE_LIFETIME_TICKS,
    DIRECTION_DELTAS,
    EventBroadcaster,
    PlayerSession,
)
from src.engine.views import handle_move, handle_stats, send_room_view
from src.engine.world import World

if TYPE_CHECKING:
    from src.db.connection import Database

__all__ = [
    "CORPSE_LIFETIME_TICKS",
    "DIRECTION_DELTAS",
    "EventBroadcaster",
    "GameEngine",
    "GameTickLoop",
    "HELP_TEXT",
    "PlayerSession",
]

HELP_TEXT = (
    "Available commands: look (l), stats, n/s/e/w (north/south/east/west), "
    "examine <item>, take <item>, drop <item>, inventory (i), equip <item>, use <item>, "
    "talk <npc>, choose <n>, attack <npc>, stop, role <defend|manual|passive>, say <msg>, shout <msg>, help"
)


class GameEngine:
    """Authoritative game engine handling player commands and room state."""

    def __init__(
        self,
        world: World,
        broadcaster: EventBroadcaster,
        db: Database | None = None,
        item_templates: dict[str, ItemTemplate] | None = None,
        npc_templates: dict[str, NpcTemplate] | None = None,
        dialogs: dict[str, DialogGraph] | None = None,
        worlds: dict[str, World] | None = None,
    ) -> None:
        self.world = world
        self.worlds: dict[str, World] = dict(worlds) if worlds else {world.id: world}
        if world.id not in self.worlds:
            self.worlds[world.id] = world
        self.broadcaster = broadcaster
        self.db = db
        self.item_templates = item_templates or {}
        self.npc_templates = npc_templates or {}
        self.dialogs = dialogs or {}
        self.players: dict[str, PlayerSession] = {}
        self._npc_cache: dict[str, dict[str, object]] = {}

    def world_for(self, session: PlayerSession) -> World:
        """Return the World instance a player session currently occupies."""
        return self.worlds.get(session.world_id, self.world)

    def players_in_room(
        self, room_id: str, exclude_player_id: str | None = None
    ) -> list[PlayerSession]:
        """Return all active players currently in a room."""
        return [
            p
            for p in self.players.values()
            if p.room_id == room_id and p.player_id != exclude_player_id
        ]

    async def add_player(
        self,
        player_id: str,
        name: str,
        room_id: str | None = None,
        character: dict | None = None,
        x: int | None = None,
        y: int | None = None,
    ) -> PlayerSession:
        """Spawn a player in their saved or starting room and send initial state."""
        char_world_id = character.get("world_id") if character else None
        active_world = self.worlds.get(char_world_id, self.world) if char_world_id else self.world
        if room_id and active_world.get_room(room_id) is None:
            for w in self.worlds.values():
                if w.get_room(room_id) is not None:
                    active_world = w
                    break

        target_room_id = (
            room_id
            if room_id and active_world.get_room(room_id) is not None
            else active_world.start_room_id
        )
        room = active_world.get_room(target_room_id)
        start_x = x if x is not None else (room.x if room else None)
        start_y = y if y is not None else (room.y if room else None)

        session = PlayerSession(
            player_id=player_id,
            name=name,
            room_id=target_room_id,
            world_id=active_world.id,
            x=start_x,
            y=start_y,
            role=(character.get("role", "defend") if character else "defend"),
        )
        self.players[player_id] = session

        await self.broadcaster.broadcast_to_room(
            session.room_id,
            {"type": "system", "text": f"{name} arrives."},
            exclude_player_id=player_id,
        )
        if character is not None:
            await self.broadcaster.send_to_player(
                player_id, {"type": "character", "character": character}
            )
        await send_room_view(
            active_world, self.db, self.broadcaster, self.players, session
        )
        return session

    async def remove_player(self, player_id: str) -> None:
        """Remove a disconnected player and notify their room."""
        session = self.players.pop(player_id, None)
        if session is None:
            return
        await self.broadcaster.broadcast_to_room(
            session.room_id,
            {"type": "system", "text": f"{session.name} vanishes into the mist."},
        )
        if not any(p.world_id == session.world_id for p in self.players.values()):
            self._npc_cache.pop(session.world_id, None)

    async def handle_command(self, player_id: str, raw_input: str) -> None:
        """Parse and execute a player command."""
        session = self.players.get(player_id)
        if session is None:
            return

        cmd = parse_command(raw_input)

        if cmd.verb == "empty":
            return

        active_world = self.world_for(session)

        if cmd.verb == "look":
            await send_room_view(
                active_world, self.db, self.broadcaster, self.players, session
            )
            return

        if cmd.verb == "help":
            await self.broadcaster.send_to_player(
                player_id, {"type": "info", "text": HELP_TEXT}
            )
            return

        if cmd.verb == "stats":
            await handle_stats(self.db, self.broadcaster, session)
            return

        if cmd.verb == "move" and cmd.target:
            await handle_move(
                active_world,
                self.db,
                self.broadcaster,
                self.players,
                session,
                cmd.target,
                worlds=self.worlds,
            )
            return

        if cmd.verb == "say":
            if not cmd.target:
                await self.broadcaster.send_to_player(
                    player_id, {"type": "error", "text": "Say what?"}
                )
                return
            await self.broadcaster.broadcast_to_room(
                session.room_id,
                {"type": "say", "sender": session.name, "text": f"{session.name} says: {cmd.target}"},
            )
            return

        if cmd.verb == "shout":
            if not cmd.target:
                await self.broadcaster.send_to_player(
                    player_id, {"type": "error", "text": "Shout what?"}
                )
                return
            await self.broadcaster.broadcast_to_all(
                {"type": "shout", "sender": session.name, "text": f"{session.name} shouts: {cmd.target}"}
            )
            return

        if cmd.verb in {"inventory", "examine", "take", "drop", "equip", "use"}:
            await handle_item_command(
                active_world,
                self.db,
                self.broadcaster,
                self.players,
                self.item_templates,
                session,
                cmd.verb,
                cmd.target,
            )
            return

        if cmd.verb == "role":
            await handle_role_command(self.db, self.broadcaster, session, cmd.target)
            return

        if cmd.verb in {"talk", "choose", "attack", "stop"}:
            await handle_npc_command(
                active_world,
                self.db,
                self.broadcaster,
                self.players,
                self.npc_templates,
                self.dialogs,
                session,
                cmd.verb,
                cmd.target,
                item_templates=self.item_templates,
            )
            if cmd.verb == "attack":
                self._npc_cache.pop(active_world.id, None)
            return

        await self.broadcaster.send_to_player(
            player_id,
            {"type": "error", "text": f"Unknown command: '{cmd.raw}'. Type 'help' for commands."},
        )

    async def process_tick(self, _tick_number: int) -> None:
        """Periodic world tick: only tick live worlds (with active players)."""
        active_world_ids = {s.world_id for s in self.players.values()}
        for cached_wid in list(self._npc_cache):
            if cached_wid not in active_world_ids:
                del self._npc_cache[cached_wid]

        for wid in active_world_ids:
            world = self.worlds.get(wid)
            if world is None:
                continue
            if self.db is not None and wid not in self._npc_cache:
                from src.db.npcs import list_all_living_npcs

                npcs = await list_all_living_npcs(self.db, world_id=wid)
                self._npc_cache[wid] = {n.id: n for n in npcs}
            await process_world_tick(
                world,
                self.db,
                self.broadcaster,
                self.players,
                self.npc_templates,
                item_templates=self.item_templates,
                npc_cache=self._npc_cache.get(wid),
            )


class GameTickLoop:
    """Background asyncio tick loop for periodic world updates."""

    def __init__(
        self,
        tick_interval: float = 1.0,
        on_tick: Callable[[int], Awaitable[None]] | None = None,
    ) -> None:
        self.tick_interval = tick_interval
        self.on_tick = on_tick
        self.tick_count = 0
        self._task: asyncio.Task[None] | None = None
        self._running = False

    @property
    def running(self) -> bool:
        """Whether the tick loop is currently active."""
        return self._running

    def start(self) -> None:
        """Start the background tick loop task if not already running."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run(), name="mudder-tick-loop")

    async def stop(self) -> None:
        """Stop the background tick loop and wait for clean cancellation."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def tick_once(self) -> int:
        """Advance the simulation by one tick."""
        self.tick_count += 1
        if self.on_tick is not None:
            await self.on_tick(self.tick_count)
        return self.tick_count

    async def _run(self) -> None:
        while self._running:
            await asyncio.sleep(self.tick_interval)
            if not self._running:
                break
            await self.tick_once()
