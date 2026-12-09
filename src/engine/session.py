"""Shared session state, broadcaster protocol, and movement constants."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

CORPSE_LIFETIME_TICKS = 30

DIRECTION_DELTAS: dict[str, tuple[int, int]] = {
    "north": (0, -1),
    "south": (0, 1),
    "east": (1, 0),
    "west": (-1, 0),
}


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
    world_id: str = "starter"
    x: int | None = None
    y: int | None = None
    active_dialog: tuple[str, str, str] | None = None  # (npc_name, dialog_id, node_id)
    combat_target_id: str | None = None
    role: str = "defend"
