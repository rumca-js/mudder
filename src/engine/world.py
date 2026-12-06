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
class TileCell:
    """A single tile in a world's 2D ASCII/glyph grid."""

    x: int
    y: int
    symbol: str
    terrain: str
    passable: bool
    description: str = ""


@dataclass(slots=True)
class World:
    """A loaded world/level containing rooms and optional 2D tile grid."""

    id: str
    name: str
    description: str
    start_room_id: str
    rooms: dict[str, Room] = field(default_factory=dict)
    width: int = 0
    height: int = 0
    tiles: list[TileCell] = field(default_factory=list)
    _tile_index: dict[tuple[int, int], TileCell] = field(
        default_factory=dict, init=False, repr=False
    )
    _room_coords: dict[tuple[int, int], Room] = field(
        default_factory=dict, init=False, repr=False
    )

    def __post_init__(self) -> None:
        self._tile_index = {(t.x, t.y): t for t in self.tiles}
        self._room_coords = {
            (r.x, r.y): r
            for r in self.rooms.values()
            if r.x is not None and r.y is not None
        }

    def get_room(self, room_id: str) -> Room | None:
        """Return a room by ID, or None if not found."""
        return self.rooms.get(room_id)

    def get_tile(self, x: int, y: int) -> TileCell | None:
        """Return the tile at (x, y), or None if out of bounds."""
        return self._tile_index.get((x, y))

    def room_at(self, x: int, y: int) -> Room | None:
        """Return the named room located at (x, y), if any."""
        return self._room_coords.get((x, y))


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

    legend: dict[str, dict] = data.get("legend", {})
    rows: list[str] = data.get("rows", [])
    tiles: list[TileCell] = []
    for y, row_str in enumerate(rows):
        for x, symbol in enumerate(row_str):
            meta = legend.get(symbol, {})
            tiles.append(
                TileCell(
                    x=x,
                    y=y,
                    symbol=symbol,
                    terrain=meta.get("terrain", "grass"),
                    passable=bool(meta.get("passable", True)),
                    description=meta.get("description", ""),
                )
            )

    height = int(data.get("height", len(rows)))
    width = int(data.get("width", max((len(r) for r in rows), default=0)))

    return World(
        id=world_id,
        name=data["name"],
        description=data.get("description", ""),
        start_room_id=data["start_room_id"],
        rooms=rooms,
        width=width,
        height=height,
        tiles=tiles,
    )
