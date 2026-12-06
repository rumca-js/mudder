"""WebSocket session registry, room-scoped broadcaster, and FastAPI endpoint."""

import json
import uuid
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.db.connection import Database
    from src.engine.character import ClassTemplate, RaceTemplate
    from src.engine.loop import GameEngine

SendFn = Callable[[dict], Awaitable[None]]
RoomLookupFn = Callable[[str], str | None]


class RoomBroadcaster:
    """Delivers JSON events to individual players, rooms, or all connected clients."""

    def __init__(self, room_lookup: Optional[RoomLookupFn] = None) -> None:
        self._connections: dict[str, SendFn] = {}
        self._room_lookup = room_lookup

    def set_room_lookup(self, room_lookup: RoomLookupFn) -> None:
        """Attach a callback that resolves player_id -> room_id."""
        self._room_lookup = room_lookup

    def register(self, player_id: str, send_fn: SendFn) -> None:
        """Register an active player's async send callback."""
        self._connections[player_id] = send_fn

    def unregister(self, player_id: str) -> None:
        """Remove a disconnected player's send callback."""
        self._connections.pop(player_id, None)

    async def send_to_player(self, player_id: str, event: dict) -> None:
        """Send an event to a single connected player."""
        send_fn = self._connections.get(player_id)
        if send_fn is not None:
            await send_fn(event)

    async def broadcast_to_room(
        self,
        room_id: str,
        event: dict,
        exclude_player_id: Optional[str] = None,
    ) -> None:
        """Send an event only to connected players currently in room_id."""
        if self._room_lookup is None:
            return
        targets = [
            pid
            for pid in list(self._connections)
            if pid != exclude_player_id and self._room_lookup(pid) == room_id
        ]
        for pid in targets:
            await self.send_to_player(pid, event)

    async def broadcast_to_all(
        self,
        event: dict,
        exclude_player_id: Optional[str] = None,
    ) -> None:
        """Send an event to every connected player."""
        for pid in list(self._connections):
            if pid != exclude_player_id:
                await self.send_to_player(pid, event)


def create_ws_router(
    engine: "GameEngine",
    broadcaster: RoomBroadcaster,
    db: Optional["Database"] = None,
    races: Optional[dict[str, "RaceTemplate"]] = None,
    classes: Optional[dict[str, "ClassTemplate"]] = None,
):
    """Build a FastAPI APIRouter exposing the /ws endpoint."""
    from fastapi import APIRouter, WebSocket, WebSocketDisconnect

    router = APIRouter()

    @router.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        await websocket.accept()

        character_dict: Optional[dict] = None
        room_id: Optional[str] = None
        requested_id = websocket.query_params.get("character_id")
        requested_name = websocket.query_params.get("name")

        if db is not None:
            from src.db.characters import (
                create_character,
                get_character_by_id,
                get_character_by_name,
            )
            from src.engine.character import compute_starting_stats

            record = None
            if requested_id:
                record = await get_character_by_id(db, requested_id)
            elif requested_name:
                record = await get_character_by_name(db, requested_name.strip())

            if record is None:
                fallback_name = (requested_name or f"Adventurer-{str(uuid.uuid4())[:4]}").strip()
                default_race = next(iter(races.values())) if races else None
                default_class = next(iter(classes.values())) if classes else None
                if default_race and default_class:
                    max_hp, stamina, mana = compute_starting_stats(default_race, default_class)
                    race_id = default_race.id
                    class_id = default_class.id
                else:
                    max_hp, stamina, mana = 20, 12, 8
                    race_id = "human"
                    class_id = "warrior"
                start_room = engine.world.get_room(engine.world.start_room_id)
                record = await create_character(
                    db,
                    name=fallback_name,
                    race=race_id,
                    char_class=class_id,
                    max_hp=max_hp,
                    stamina=stamina,
                    mana=mana,
                    room_id=engine.world.start_room_id,
                    world_id=engine.world.id,
                    x=start_room.x if start_room else None,
                    y=start_room.y if start_room else None,
                )

            player_id = record.id
            name = record.name
            room_id = record.room_id
            coord_x = record.x
            coord_y = record.y
            character_dict = record.to_dict()
        else:
            player_id = str(uuid.uuid4())
            name = requested_name or f"Adventurer-{player_id[:4]}"
            coord_x = None
            coord_y = None

        async def _send(payload: dict) -> None:
            await websocket.send_json(payload)

        broadcaster.register(player_id, _send)
        await engine.add_player(
            player_id,
            name,
            room_id=room_id,
            character=character_dict,
            x=coord_x,
            y=coord_y,
        )

        try:
            while True:
                raw_text = await websocket.receive_text()
                command = raw_text
                if raw_text.lstrip().startswith("{"):
                    try:
                        parsed = json.loads(raw_text)
                        command = str(parsed.get("command", ""))
                    except json.JSONDecodeError:
                        command = raw_text
                await engine.handle_command(player_id, command)
        except WebSocketDisconnect:
            pass
        finally:
            broadcaster.unregister(player_id)
            await engine.remove_player(player_id)

    return router
