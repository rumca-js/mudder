"""Player movement, room/map view rendering, and character stats display."""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.engine.session import DIRECTION_DELTAS, EventBroadcaster, PlayerSession
from src.engine.world import World

if TYPE_CHECKING:
    from src.db.connection import Database


async def handle_stats(
    db: Database | None,
    broadcaster: EventBroadcaster,
    session: PlayerSession,
) -> None:
    """Send character vitals and D&D ability scores to the player."""
    if db is not None:
        from src.db.characters import get_character_by_id

        record = await get_character_by_id(db, session.player_id)
        if record is not None:
            await broadcaster.send_to_player(
                session.player_id,
                {
                    "type": "info",
                    "text": (
                        f"{record.name} — {record.race} {record.char_class} ({record.role}) | "
                        f"Lv {record.level} (XP {record.xp}) | "
                        f"HP {record.hp}/{record.max_hp} | STA {record.stamina} | MANA {record.mana} | "
                        f"STR {record.strength} DEX {record.dexterity} CON {record.constitution} "
                        f"INT {record.intelligence} WIS {record.wisdom} CHA {record.charisma}"
                    ),
                },
            )
            return

    await broadcaster.send_to_player(
        session.player_id,
        {"type": "info", "text": f"{session.name} (in {session.room_id})"},
    )


async def send_room_view(
    world: World,
    db: Database | None,
    broadcaster: EventBroadcaster,
    players: dict[str, PlayerSession],
    session: PlayerSession,
) -> None:
    """Build and send the current room, entity, and 2D map snapshot to a player."""
    px = session.x
    py = session.y
    room_here = (
        world.room_at(px, py)
        if world.tiles and px is not None and py is not None
        else world.get_room(session.room_id)
    )
    tile_here = (
        world.get_tile(px, py)
        if world.tiles and px is not None and py is not None
        else None
    )

    if room_here is not None:
        room_id = room_here.id
        title = room_here.title
        description = room_here.description
    elif tile_here is not None:
        room_id = session.room_id
        title = f"{world.name} ({tile_here.terrain.capitalize()})"
        description = tile_here.description or world.description
    else:
        return

    if world.tiles and px is not None and py is not None:
        exits = [
            direction
            for direction, (dx, dy) in DIRECTION_DELTAS.items()
            if (adj := world.get_tile(px + dx, py + dy)) is not None and adj.passable
        ]
    elif room_here is not None:
        exits = sorted(room_here.exits.keys())
    else:
        exits = []

    others = [
        p.name
        for p in players.values()
        if p.world_id == world.id and p.room_id == session.room_id and p.player_id != session.player_id
    ]
    items: list[str] = []
    npcs: list[str] = []
    room_item_coords: set[tuple[int, int]] = set()
    room_npc_coords: dict[tuple[int, int], tuple[str, str]] = {}

    if db is not None:
        from src.db.items import list_all_world_items, list_cell_items
        from src.db.npcs import list_all_living_npcs

        cell_items = await list_cell_items(
            db,
            room_id=room_here.id if room_here else None,
            x=px,
            y=py,
            world_id=world.id,
        )
        items = [it.name for it in cell_items]

        all_npcs = await list_all_living_npcs(db, world_id=world.id)
        for n in all_npcs:
            if world.tiles and px is not None and py is not None and n.x is not None and n.y is not None:
                if n.x == px and n.y == py:
                    npcs.append(n.name)
            elif room_here is not None and n.room_id == room_here.id:
                npcs.append(n.name)

            if n.x is not None and n.y is not None:
                room_npc_coords.setdefault((n.x, n.y), (n.name, n.aggressiveness))
            elif n.room_id and (r := world.get_room(n.room_id)) and r.x is not None and r.y is not None:
                room_npc_coords.setdefault((r.x, r.y), (n.name, n.aggressiveness))

        for it in await list_all_world_items(db, world_id=world.id):
            if it.x is not None and it.y is not None:
                room_item_coords.add((it.x, it.y))
            elif it.room_id and (r := world.get_room(it.room_id)) and r.x is not None and r.y is not None:
                room_item_coords.add((r.x, r.y))

    map_rooms = [
        {
            "id": r.id,
            "title": r.title,
            "x": r.x,
            "y": r.y,
            "terrain": r.terrain,
        }
        for r in world.rooms.values()
        if r.x is not None and r.y is not None
    ]

    map_tiles = [
        {
            "x": t.x,
            "y": t.y,
            "symbol": t.symbol,
            "terrain": t.terrain,
            "has_item": (t.x, t.y) in room_item_coords,
            "npc": room_npc_coords.get((t.x, t.y), (None, None))[0],
            "npc_aggr": room_npc_coords.get((t.x, t.y), (None, None))[1],
        }
        for t in world.tiles
    ]

    await broadcaster.send_to_player(
        session.player_id,
        {
            "type": "room",
            "room_id": room_id,
            "title": title,
            "description": description,
            "exits": exits,
            "players": others,
            "items": items,
            "npcs": npcs,
            "x": px,
            "y": py,
            "map": {
                "player_x": px,
                "player_y": py,
                "width": world.width,
                "height": world.height,
                "rooms": map_rooms,
                "tiles": map_tiles,
            },
        },
    )


async def handle_move(
    world: World,
    db: Database | None,
    broadcaster: EventBroadcaster,
    players: dict[str, PlayerSession],
    session: PlayerSession,
    direction: str,
    *,
    worlds: dict[str, World] | None = None,
) -> None:
    """Move a player on the 2D tile grid or room exit graph and broadcast updates."""
    if world.tiles and session.x is not None and session.y is not None:
        dx, dy = DIRECTION_DELTAS[direction]
        nx, ny = session.x + dx, session.y + dy
        tile = world.get_tile(nx, ny)
        if tile is None:
            await broadcaster.send_to_player(
                session.player_id,
                {"type": "error", "text": f"You cannot go {direction} from here."},
            )
            return
        if not tile.passable:
            await broadcaster.send_to_player(
                session.player_id,
                {"type": "error", "text": f"That way is blocked by {tile.terrain}."},
            )
            return

        old_room_id = session.room_id
        session.active_dialog = None
        session.combat_target_id = None

        portal = world.portal_at(nx, ny)
        if portal is not None and worlds is not None and portal.target_world in worlds:
            dest_world = worlds[portal.target_world]
            dest_room = dest_world.get_room(portal.target_room)
            dest_x = portal.target_x if portal.target_x is not None else (dest_room.x if dest_room else None)
            dest_y = portal.target_y if portal.target_y is not None else (dest_room.y if dest_room else None)

            session.world_id = dest_world.id
            session.room_id = portal.target_room
            session.x = dest_x
            session.y = dest_y

            if db is not None:
                from src.db.characters import update_character_location

                await update_character_location(
                    db,
                    session.player_id,
                    room_id=session.room_id,
                    world_id=dest_world.id,
                    x=session.x,
                    y=session.y,
                )

            await broadcaster.broadcast_to_room(
                old_room_id,
                {"type": "system", "text": f"{session.name} steps through the portal."},
                exclude_player_id=session.player_id,
            )
            if portal.message:
                await broadcaster.send_to_player(
                    session.player_id,
                    {"type": "system", "text": portal.message},
                )
            await broadcaster.broadcast_to_room(
                session.room_id,
                {"type": "system", "text": f"{session.name} arrives."},
                exclude_player_id=session.player_id,
            )
            await send_room_view(dest_world, db, broadcaster, players, session)
            return

        session.x = nx
        session.y = ny
        dest_room = world.room_at(nx, ny)
        if dest_room is not None:
            session.room_id = dest_room.id

        if db is not None:
            from src.db.characters import update_character_location

            await update_character_location(
                db,
                session.player_id,
                room_id=session.room_id,
                world_id=world.id,
                x=session.x,
                y=session.y,
            )

        if old_room_id != session.room_id:
            await broadcaster.broadcast_to_room(
                old_room_id,
                {"type": "system", "text": f"{session.name} leaves to the {direction}."},
                exclude_player_id=session.player_id,
            )
            await broadcaster.broadcast_to_room(
                session.room_id,
                {"type": "system", "text": f"{session.name} arrives."},
                exclude_player_id=session.player_id,
            )
        await send_room_view(world, db, broadcaster, players, session)
        return

    current_room = world.get_room(session.room_id)
    if current_room is None:
        return

    next_room_id = current_room.exits.get(direction)
    if not next_room_id:
        await broadcaster.send_to_player(
            session.player_id,
            {"type": "error", "text": f"You cannot go {direction} from here."},
        )
        return

    next_room = world.get_room(next_room_id)
    if next_room is None or not next_room.passable:
        await broadcaster.send_to_player(
            session.player_id,
            {"type": "error", "text": "That way is blocked."},
        )
        return

    old_room_id = session.room_id
    session.room_id = next_room.id
    session.active_dialog = None
    session.combat_target_id = None

    if db is not None:
        from src.db.characters import update_character_location

        await update_character_location(
            db,
            session.player_id,
            room_id=next_room.id,
            world_id=next_room.world_id,
            x=next_room.x,
            y=next_room.y,
        )

    await broadcaster.broadcast_to_room(
        old_room_id,
        {"type": "system", "text": f"{session.name} leaves to the {direction}."},
        exclude_player_id=session.player_id,
    )
    await broadcaster.broadcast_to_room(
        next_room.id,
        {"type": "system", "text": f"{session.name} arrives."},
        exclude_player_id=session.player_id,
    )
    await send_room_view(world, db, broadcaster, players, session)
