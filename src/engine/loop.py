"""Core game engine and async background game tick loop."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from src.engine.items import ItemTemplate
from src.engine.npc import DialogGraph, NpcTemplate
from src.engine.parser import parse_command
from src.engine.world import Room, World

if TYPE_CHECKING:
    from src.db.connection import Database

HELP_TEXT = (
    "Available commands: look (l), stats, n/s/e/w (north/south/east/west), "
    "examine <item>, take <item>, drop <item>, inventory (i), equip <item>, use <item>, "
    "talk <npc>, choose <n>, attack <npc>, say <msg>, shout <msg>, help"
)


class EventBroadcaster(Protocol):
    """Protocol for delivering events to players and rooms."""

    async def send_to_player(self, player_id: str, event: dict) -> None: ...

    async def broadcast_to_room(
        self,
        room_id: str,
        event: dict,
        exclude_player_id: str | None = None,
    ) -> None: ...

    async def broadcast_to_all(
        self,
        event: dict,
        exclude_player_id: str | None = None,
    ) -> None: ...


@dataclass(slots=True)
class PlayerSession:
    """In-memory state for a connected player."""

    player_id: str
    name: str
    room_id: str
    active_dialog: tuple[str, str, str] | None = None  # (npc_name, dialog_id, node_id)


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
    ) -> None:
        self.world = world
        self.broadcaster = broadcaster
        self.db = db
        self.item_templates = item_templates or {}
        self.npc_templates = npc_templates or {}
        self.dialogs = dialogs or {}
        self.players: dict[str, PlayerSession] = {}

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
    ) -> PlayerSession:
        """Spawn a player in their saved or starting room and send initial state."""
        target_room_id = (
            room_id
            if room_id and self.world.get_room(room_id) is not None
            else self.world.start_room_id
        )
        session = PlayerSession(
            player_id=player_id,
            name=name,
            room_id=target_room_id,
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
        await self._send_room_view(session)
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

    async def handle_command(self, player_id: str, raw_input: str) -> None:
        """Parse and execute a player command."""
        session = self.players.get(player_id)
        if session is None:
            return

        cmd = parse_command(raw_input)

        if cmd.verb == "empty":
            return

        if cmd.verb == "look":
            await self._send_room_view(session)
            return

        if cmd.verb == "help":
            await self.broadcaster.send_to_player(
                player_id, {"type": "info", "text": HELP_TEXT}
            )
            return

        if cmd.verb == "stats":
            await self._handle_stats(session)
            return

        if cmd.verb == "move" and cmd.target:
            await self._handle_move(session, cmd.target)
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
            await self._handle_item_command(session, cmd.verb, cmd.target)
            return

        if cmd.verb in {"talk", "choose", "attack"}:
            await self._handle_npc_command(session, cmd.verb, cmd.target)
            return

        await self.broadcaster.send_to_player(
            player_id,
            {"type": "error", "text": f"Unknown command: '{cmd.raw}'. Type 'help' for commands."},
        )

    async def _handle_move(self, session: PlayerSession, direction: str) -> None:
        current_room = self.world.get_room(session.room_id)
        if current_room is None:
            return

        next_room_id = current_room.exits.get(direction)
        if not next_room_id:
            await self.broadcaster.send_to_player(
                session.player_id,
                {"type": "error", "text": f"You cannot go {direction} from here."},
            )
            return

        next_room = self.world.get_room(next_room_id)
        if next_room is None or not next_room.passable:
            await self.broadcaster.send_to_player(
                session.player_id,
                {"type": "error", "text": "That way is blocked."},
            )
            return

        old_room_id = session.room_id
        session.room_id = next_room.id
        session.active_dialog = None

        if self.db is not None:
            from src.db.characters import update_character_location

            await update_character_location(
                self.db,
                session.player_id,
                room_id=next_room.id,
                world_id=next_room.world_id,
                x=next_room.x,
                y=next_room.y,
            )

        await self.broadcaster.broadcast_to_room(
            old_room_id,
            {"type": "system", "text": f"{session.name} leaves to the {direction}."},
            exclude_player_id=session.player_id,
        )
        await self.broadcaster.broadcast_to_room(
            next_room.id,
            {"type": "system", "text": f"{session.name} arrives."},
            exclude_player_id=session.player_id,
        )
        await self._send_room_view(session)

    async def _handle_item_command(
        self, session: PlayerSession, verb: str, target: str | None
    ) -> None:
        if self.db is None:
            await self.broadcaster.send_to_player(
                session.player_id,
                {"type": "error", "text": "Persistence is not enabled for items."},
            )
            return

        from src.db.items import (
            drop_item,
            equip_item,
            list_character_items,
            list_room_items,
            take_item,
            use_item,
        )

        if verb == "inventory":
            items = await list_character_items(self.db, session.player_id)
            if not items:
                text = "Your inventory is empty."
            else:
                parts = [
                    f"{it.name} [equipped: {it.equipped_slot}]" if it.equipped_slot else it.name
                    for it in items
                ]
                text = "Inventory: " + ", ".join(parts)
            await self.broadcaster.send_to_player(
                session.player_id, {"type": "info", "text": text}
            )
            return

        if not target:
            await self.broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": f"{verb.capitalize()} what?"}
            )
            return

        if verb == "examine":
            inv = await list_character_items(self.db, session.player_id)
            room_items = await list_room_items(self.db, session.room_id)
            q = target.strip().lower()
            match = next(
                (it for it in [*inv, *room_items] if q in it.name.lower() or q == it.template_id.lower()),
                None,
            )
            if match is None:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": f"You see no '{target}' here."}
                )
                return
            tpl = self.item_templates.get(match.template_id)
            desc = tpl.description if tpl else f"{match.name} ({match.item_type})."
            await self.broadcaster.send_to_player(
                session.player_id, {"type": "info", "text": f"{match.name}: {desc}"}
            )
            return

        if verb == "take":
            taken = await take_item(self.db, session.player_id, session.room_id, target)
            if taken is None:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": f"There is no '{target}' here."}
                )
                return
            await self.broadcaster.send_to_player(
                session.player_id, {"type": "info", "text": f"You pick up {taken.name}."}
            )
            await self.broadcaster.broadcast_to_room(
                session.room_id,
                {"type": "system", "text": f"{session.name} picks up {taken.name}."},
                exclude_player_id=session.player_id,
            )
            await self._send_room_view(session)
            return

        if verb == "drop":
            dropped = await drop_item(self.db, session.player_id, session.room_id, target)
            if dropped is None:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": f"You don't have '{target}'."}
                )
                return
            await self.broadcaster.send_to_player(
                session.player_id, {"type": "info", "text": f"You drop {dropped.name}."}
            )
            await self.broadcaster.broadcast_to_room(
                session.room_id,
                {"type": "system", "text": f"{session.name} drops {dropped.name}."},
                exclude_player_id=session.player_id,
            )
            await self._send_room_view(session)
            return

        if verb == "equip":
            equipped, err = await equip_item(self.db, session.player_id, target)
            if err is not None or equipped is None:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": err or "Cannot equip."}
                )
                return
            await self.broadcaster.send_to_player(
                session.player_id,
                {"type": "info", "text": f"You equip {equipped.name} ({equipped.equipped_slot})."},
            )
            return

        if verb == "use":
            msg, updated_char = await use_item(self.db, session.player_id, target)
            await self.broadcaster.send_to_player(
                session.player_id, {"type": "info", "text": msg}
            )
            if updated_char is not None:
                await self.broadcaster.send_to_player(
                    session.player_id,
                    {"type": "character", "character": updated_char.to_dict()},
                )

    async def _handle_npc_command(
        self, session: PlayerSession, verb: str, target: str | None
    ) -> None:
        if self.db is None:
            await self.broadcaster.send_to_player(
                session.player_id,
                {"type": "error", "text": "Persistence is not enabled for NPCs."},
            )
            return

        from src.db.items import list_character_items, set_world_flag
        from src.db.npcs import damage_npc, list_room_npcs, update_character_vitals

        if verb == "talk":
            if not target:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": "Talk to whom?"}
                )
                return
            npcs = await list_room_npcs(self.db, session.room_id)
            q = target.strip().lower()
            npc = next((n for n in npcs if q in n.name.lower()), None)
            if npc is None:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": f"There is no '{target}' here."}
                )
                return
            tpl = self.npc_templates.get(npc.template_id)
            if tpl is None or not tpl.dialog_id or tpl.dialog_id not in self.dialogs:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "info", "text": f"{npc.name} has nothing to say."}
                )
                return
            graph = self.dialogs[tpl.dialog_id]
            await self._send_dialog_node(session, npc.name, graph, graph.start_node)
            return

        if verb == "choose":
            if session.active_dialog is None:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": "You are not in a conversation."}
                )
                return
            if not target or not target.strip().isdigit():
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": "Choose a numbered option (e.g. 'choose 1')."}
                )
                return
            npc_name, dialog_id, node_id = session.active_dialog
            graph = self.dialogs.get(dialog_id)
            node = graph.nodes.get(node_id) if graph else None
            idx = int(target.strip()) - 1
            if graph is None or node is None or idx < 0 or idx >= len(node.choices):
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": "Invalid dialog choice."}
                )
                return

            choice = node.choices[idx]
            flag_key = choice.effects.get("set_flag")
            if isinstance(flag_key, str) and flag_key:
                await set_world_flag(self.db, flag_key, True)

            if choice.next_node and choice.next_node in graph.nodes:
                await self._send_dialog_node(session, npc_name, graph, choice.next_node)
            else:
                session.active_dialog = None
                await self.broadcaster.send_to_player(
                    session.player_id,
                    {"type": "info", "text": f"You finish speaking with {npc_name}."},
                )
            return

        if verb == "attack":
            if not target:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": "Attack whom?"}
                )
                return
            npcs = await list_room_npcs(self.db, session.room_id)
            q = target.strip().lower()
            npc = next((n for n in npcs if q in n.name.lower()), None)
            if npc is None:
                await self.broadcaster.send_to_player(
                    session.player_id, {"type": "error", "text": f"There is no '{target}' here."}
                )
                return

            inv = await list_character_items(self.db, session.player_id)
            has_weapon = any(it.equipped_slot == "main_hand" for it in inv)
            dmg = 6 if has_weapon else 4
            updated_npc = await damage_npc(self.db, npc.id, dmg)
            if updated_npc is None:
                return

            if updated_npc.hp <= 0:
                tpl = self.npc_templates.get(updated_npc.template_id)
                xp_reward = tpl.xp_reward if tpl else 10
                updated_char = await update_character_vitals(
                    self.db, session.player_id, xp_delta=xp_reward
                )
                await self.broadcaster.broadcast_to_room(
                    session.room_id,
                    {
                        "type": "system",
                        "text": f"{session.name} strikes {updated_npc.name} for {dmg} damage and defeats them! (+{xp_reward} XP)",
                    },
                )
                if updated_char is not None:
                    await self.broadcaster.send_to_player(
                        session.player_id,
                        {"type": "character", "character": updated_char.to_dict()},
                    )
                await self._send_room_view(session)
            else:
                await self.broadcaster.broadcast_to_room(
                    session.room_id,
                    {
                        "type": "system",
                        "text": f"{session.name} hits {updated_npc.name} for {dmg} damage ({updated_npc.hp}/{updated_npc.max_hp} HP).",
                    },
                )

    async def _send_dialog_node(
        self, session: PlayerSession, npc_name: str, graph: DialogGraph, node_id: str
    ) -> None:
        node = graph.nodes[node_id]
        session.active_dialog = (npc_name, graph.id, node_id)
        await self.broadcaster.send_to_player(
            session.player_id,
            {
                "type": "dialog",
                "npc": npc_name,
                "text": node.text,
                "choices": [c.label for c in node.choices],
            },
        )

    async def process_tick(self, _tick_number: int) -> None:
        """Periodic world tick: hostile NPCs in active rooms attack players."""
        if self.db is None or not self.players:
            return

        from src.db.npcs import list_room_npcs, update_character_vitals

        for session in list(self.players.values()):
            npcs = await list_room_npcs(self.db, session.room_id)
            for npc in npcs:
                if npc.aggressiveness != "hostile":
                    continue
                tpl = self.npc_templates.get(npc.template_id)
                dmg = tpl.attack_damage if tpl else 2
                updated_char = await update_character_vitals(
                    self.db, session.player_id, hp_delta=-dmg
                )
                if updated_char is None:
                    continue
                await self.broadcaster.send_to_player(
                    session.player_id,
                    {
                        "type": "error",
                        "text": f"{npc.name} strikes you for {dmg} damage! (HP {updated_char.hp}/{updated_char.max_hp})",
                    },
                )
                await self.broadcaster.send_to_player(
                    session.player_id,
                    {"type": "character", "character": updated_char.to_dict()},
                )

    async def _handle_stats(self, session: PlayerSession) -> None:
        if self.db is not None:
            from src.db.characters import get_character_by_id

            record = await get_character_by_id(self.db, session.player_id)
            if record is not None:
                await self.broadcaster.send_to_player(
                    session.player_id,
                    {
                        "type": "info",
                        "text": (
                            f"{record.name} — {record.race} {record.char_class} | "
                            f"Lv {record.level} (XP {record.xp}) | "
                            f"HP {record.hp}/{record.max_hp} | STA {record.stamina} | MANA {record.mana}"
                        ),
                    },
                )
                return

        await self.broadcaster.send_to_player(
            session.player_id,
            {"type": "info", "text": f"{session.name} (in {session.room_id})"},
        )

    async def _send_room_view(self, session: PlayerSession) -> None:
        room: Room | None = self.world.get_room(session.room_id)
        if room is None:
            return

        others = [p.name for p in self.players_in_room(room.id, exclude_player_id=session.player_id)]
        exits = sorted(room.exits.keys())
        items: list[str] = []
        npcs: list[str] = []
        if self.db is not None:
            from src.db.items import list_room_items
            from src.db.npcs import list_room_npcs

            items = [it.name for it in await list_room_items(self.db, room.id)]
            npcs = [n.name for n in await list_room_npcs(self.db, room.id)]

        map_rooms = [
            {
                "id": r.id,
                "title": r.title,
                "x": r.x,
                "y": r.y,
                "terrain": r.terrain,
            }
            for r in self.world.rooms.values()
            if r.x is not None and r.y is not None
        ]

        await self.broadcaster.send_to_player(
            session.player_id,
            {
                "type": "room",
                "room_id": room.id,
                "title": room.title,
                "description": room.description,
                "exits": exits,
                "players": others,
                "items": items,
                "npcs": npcs,
                "x": room.x,
                "y": room.y,
                "map": {
                    "player_x": room.x,
                    "player_y": room.y,
                    "rooms": map_rooms,
                },
            },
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
