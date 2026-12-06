"""Hybrid room/grid world model and static template loader."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class Room:
    """A named room/scene with exits and optional (x, y) map coordinates."""

    id: str
    world_id: str
    title: str
    description: str
    exits: dict[str, str] = field(default_factory=dict)
    x: int | None = None
    y: int | None = None
    terrain: str = "floor"
    passable: bool = True
    seed_items: list[str] = field(default_factory=list)
    seed_npcs: list[str] = field(default_factory=list)


@dataclass(slots=True)
class World:
    """A loaded world/level containing rooms indexed by room ID."""

    id: str
    name: str
    description: str
    start_room_id: str
    rooms: dict[str, Room] = field(default_factory=dict)

    def get_room(self, room_id: str) -> Room | None:
        """Return a room by ID, or None if not found."""
        return self.rooms.get(room_id)


def load_world(world_file: str | Path) -> World:
    """Load a World definition from a JSON template file."""
    data = json.loads(Path(world_file).read_text(encoding="utf-8"))
    world_id = data["id"]
    rooms: dict[str, Room] = {}

    for raw_room in data.get("rooms", []):
        room = Room(
            id=raw_room["id"],
            world_id=world_id,
            title=raw_room["title"],
            description=raw_room["description"],
            exits=dict(raw_room.get("exits", {})),
            x=raw_room.get("x"),
            y=raw_room.get("y"),
            terrain=raw_room.get("terrain", "floor"),
            passable=bool(raw_room.get("passable", True)),
            seed_items=list(raw_room.get("items", [])),
            seed_npcs=list(raw_room.get("npcs", [])),
        )
        rooms[room.id] = room

    return World(
        id=world_id,
        name=data["name"],
        description=data.get("description", ""),
        start_room_id=data["start_room_id"],
        rooms=rooms,
    )
