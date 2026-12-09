"""Inventory, examine, take, drop, equip, and use command handlers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.engine.items import ItemTemplate
from src.engine.session import EventBroadcaster, PlayerSession
from src.engine.views import send_room_view
from src.engine.world import World

if TYPE_CHECKING:
    from src.db.connection import Database


async def handle_item_command(
    world: World,
    db: Database | None,
    broadcaster: EventBroadcaster,
    players: dict[str, PlayerSession],
    item_templates: dict[str, ItemTemplate],
    session: PlayerSession,
    verb: str,
    target: str | None,
) -> None:
    """Execute an item-related command for a player session."""
    if db is None:
        await broadcaster.send_to_player(
            session.player_id,
            {"type": "error", "text": "Persistence is not enabled for items."},
        )
        return

    from src.db.items import (
        drop_item_at,
        equip_item,
        list_cell_items,
        list_character_items,
        take_item_at,
        use_item,
    )

    room_here = (
        world.room_at(session.x, session.y)
        if world.tiles and session.x is not None and session.y is not None
        else world.get_room(session.room_id)
    )
    cell_room_id = room_here.id if room_here else None

    if verb == "inventory":
        items = await list_character_items(db, session.player_id)
        if not items:
            text = "Your inventory is empty."
        else:
            parts = [
                f"{it.name} [equipped: {it.equipped_slot}]" if it.equipped_slot else it.name
                for it in items
            ]
            text = "Inventory: " + ", ".join(parts)
        await broadcaster.send_to_player(
            session.player_id, {"type": "info", "text": text}
        )
        return

    if not target:
        await broadcaster.send_to_player(
            session.player_id, {"type": "error", "text": f"{verb.capitalize()} what?"}
        )
        return

    if verb == "examine":
        inv = await list_character_items(db, session.player_id)
        room_items = await list_cell_items(
            db, room_id=cell_room_id, x=session.x, y=session.y, world_id=world.id
        )
        q = target.strip().lower()
        match = next(
            (it for it in [*inv, *room_items] if q in it.name.lower() or q == it.template_id.lower()),
            None,
        )
        if match is None:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": f"You see no '{target}' here."}
            )
            return
        tpl = item_templates.get(match.template_id)
        desc = (
            tpl.description
            if tpl
            else match.properties.get("description", f"{match.name} ({match.item_type}).")
        )
        await broadcaster.send_to_player(
            session.player_id, {"type": "info", "text": f"{match.name}: {desc}"}
        )
        return

    if verb == "take":
        taken, err = await take_item_at(
            db,
            session.player_id,
            target,
            room_id=cell_room_id,
            x=session.x,
            y=session.y,
            world_id=world.id,
        )
        if err is not None:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": err}
            )
            return
        if taken is None:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": f"There is no '{target}' here."}
            )
            return
        await broadcaster.send_to_player(
            session.player_id, {"type": "info", "text": f"You pick up {taken.name}."}
        )
        await broadcaster.broadcast_to_room(
            session.room_id,
            {"type": "system", "text": f"{session.name} picks up {taken.name}."},
            exclude_player_id=session.player_id,
        )
        await send_room_view(world, db, broadcaster, players, session)
        return

    if verb == "drop":
        dropped = await drop_item_at(
            db,
            session.player_id,
            target,
            room_id=cell_room_id,
            x=session.x,
            y=session.y,
            world_id=world.id,
        )
        if dropped is None:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": f"You don't have '{target}'."}
            )
            return
        await broadcaster.send_to_player(
            session.player_id, {"type": "info", "text": f"You drop {dropped.name}."}
        )
        await broadcaster.broadcast_to_room(
            session.room_id,
            {"type": "system", "text": f"{session.name} drops {dropped.name}."},
            exclude_player_id=session.player_id,
        )
        await send_room_view(world, db, broadcaster, players, session)
        return

    if verb == "equip":
        equipped, err = await equip_item(db, session.player_id, target)
        if err is not None or equipped is None:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": err or "Cannot equip."}
            )
            return
        await broadcaster.send_to_player(
            session.player_id,
            {"type": "info", "text": f"You equip {equipped.name} ({equipped.equipped_slot})."},
        )
        return

    if verb == "use":
        msg, updated_char = await use_item(db, session.player_id, target)
        await broadcaster.send_to_player(
            session.player_id, {"type": "info", "text": msg}
        )
        if updated_char is not None:
            await broadcaster.send_to_player(
                session.player_id,
                {"type": "character", "character": updated_char.to_dict()},
            )
