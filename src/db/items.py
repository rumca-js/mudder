"""SQLAlchemy repository helpers for items, inventories, and world flags."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from src.db.characters import CharacterRecord
from src.db.connection import Database
from src.db.models import CharacterModel, ItemModel, WorldFlagModel
from src.engine.items import ItemTemplate
from src.engine.world import World


@dataclass(frozen=True, slots=True)
class ItemRecord:
    """Persisted item instance data transfer object."""

    id: str
    template_id: str
    name: str
    item_type: str
    owner_character_id: str | None
    room_id: str | None
    equipped_slot: str | None
    properties: dict[str, Any]
    x: int | None = None
    y: int | None = None

    @classmethod
    def from_model(cls, model: ItemModel) -> ItemRecord:
        try:
            props = json.loads(model.properties_json or "{}")
        except json.JSONDecodeError:
            props = {}
        return cls(
            id=model.id,
            template_id=model.template_id,
            name=model.name,
            item_type=model.item_type,
            owner_character_id=model.owner_character_id,
            room_id=model.room_id,
            equipped_slot=model.equipped_slot,
            properties=props,
            x=model.x,
            y=model.y,
        )


def _match_item(items: list[ItemModel], query: str) -> ItemModel | None:
    q = query.strip().lower()
    if not q:
        return None
    for item in items:
        if item.name.lower() == q or item.template_id.lower() == q:
            return item
    for item in items:
        if q in item.name.lower():
            return item
    return None


async def get_world_flag(db: Database, key: str) -> Any | None:
    """Read a persistent world flag value, or None if unset."""

    def _query(session: Session) -> Any | None:
        model = session.get(WorldFlagModel, key)
        if model is None:
            return None
        return json.loads(model.value_json)

    return await db.read(_query)


async def set_world_flag(db: Database, key: str, value: Any) -> None:
    """Upsert a persistent world flag."""

    def _upsert(session: Session) -> None:
        stmt = sqlite_insert(WorldFlagModel).values(
            key=key,
            value_json=json.dumps(value),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[WorldFlagModel.key],
            set_={
                "value_json": stmt.excluded.value_json,
                "updated_at": func.datetime("now"),
            },
        )
        session.execute(stmt)

    await db.write(_upsert)


async def seed_room_items(
    db: Database, world: World, templates: dict[str, ItemTemplate]
) -> None:
    """Idempotently spawn starter room items once per world."""
    seed_key = f"seeded:{world.id}:items"

    def _seed(session: Session) -> None:
        if session.get(WorldFlagModel, seed_key) is not None:
            return

        for room in world.rooms.values():
            for tpl_id in room.seed_items:
                tpl = templates.get(tpl_id)
                if tpl is None:
                    continue
                props = dict(tpl.properties)
                if tpl.slot and "slot" not in props:
                    props["slot"] = tpl.slot
                session.add(
                    ItemModel(
                        id=str(uuid.uuid4()),
                        template_id=tpl.template_id,
                        name=tpl.name,
                        item_type=tpl.item_type,
                        room_id=room.id,
                        world_id=world.id,
                        x=room.x,
                        y=room.y,
                        properties_json=json.dumps(props),
                    )
                )

        session.add(WorldFlagModel(key=seed_key, value_json="true"))

    await db.write(_seed)


async def list_room_items(db: Database, room_id: str) -> list[ItemRecord]:
    """Return all items lying on the floor in room_id."""

    def _query(session: Session) -> list[ItemRecord]:
        stmt = (
            select(ItemModel)
            .where(ItemModel.room_id == room_id, ItemModel.owner_character_id.is_(None))
            .order_by(ItemModel.name)
        )
        return [ItemRecord.from_model(m) for m in session.scalars(stmt).all()]

    return await db.read(_query)


async def list_all_world_items(
    db: Database, world_id: str | None = None
) -> list[ItemRecord]:
    """Return all unowned items currently on the ground, optionally filtered by world_id."""

    def _query(session: Session) -> list[ItemRecord]:
        stmt = select(ItemModel).where(ItemModel.owner_character_id.is_(None))
        if world_id is not None:
            stmt = stmt.where(ItemModel.world_id == world_id)
        stmt = stmt.order_by(ItemModel.name)
        return [ItemRecord.from_model(m) for m in session.scalars(stmt).all()]

    return await db.read(_query)


async def list_cell_items(
    db: Database,
    *,
    room_id: str | None,
    x: int | None,
    y: int | None,
    world_id: str | None = None,
) -> list[ItemRecord]:
    """Return all ground items at (x, y) if given, otherwise in room_id."""

    def _query(session: Session) -> list[ItemRecord]:
        if x is not None and y is not None:
            stmt = select(ItemModel).where(
                ItemModel.owner_character_id.is_(None),
                ItemModel.x == x,
                ItemModel.y == y,
            )
            if world_id is not None:
                stmt = stmt.where(ItemModel.world_id == world_id)
            stmt = stmt.order_by(ItemModel.name)
        else:
            stmt = (
                select(ItemModel)
                .where(
                    ItemModel.owner_character_id.is_(None),
                    ItemModel.room_id == room_id,
                )
                .order_by(ItemModel.name)
            )
        return [ItemRecord.from_model(m) for m in session.scalars(stmt).all()]

    return await db.read(_query)


async def list_character_items(db: Database, character_id: str) -> list[ItemRecord]:
    """Return all items in a character's inventory."""

    def _query(session: Session) -> list[ItemRecord]:
        stmt = (
            select(ItemModel)
            .where(ItemModel.owner_character_id == character_id)
            .order_by(ItemModel.name)
        )
        return [ItemRecord.from_model(m) for m in session.scalars(stmt).all()]

    return await db.read(_query)


async def take_item(
    db: Database, character_id: str, room_id: str, query: str
) -> ItemRecord | None:
    """Move a matching item from room_id into character_id's inventory."""

    def _take(session: Session) -> ItemRecord | None:
        items = list(
            session.scalars(
                select(ItemModel).where(
                    ItemModel.room_id == room_id,
                    ItemModel.owner_character_id.is_(None),
                )
            ).all()
        )
        target = _match_item(items, query)
        if target is None:
            return None
        target.room_id = None
        target.owner_character_id = character_id
        session.flush()
        return ItemRecord.from_model(target)

    return await db.write(_take)


async def drop_item(
    db: Database, character_id: str, room_id: str, query: str
) -> ItemRecord | None:
    """Move a matching item from character_id's inventory onto room_id's floor."""

    def _drop(session: Session) -> ItemRecord | None:
        items = list(
            session.scalars(
                select(ItemModel).where(ItemModel.owner_character_id == character_id)
            ).all()
        )
        target = _match_item(items, query)
        if target is None:
            return None
        target.owner_character_id = None
        target.equipped_slot = None
        target.room_id = room_id
        session.flush()
        return ItemRecord.from_model(target)

    return await db.write(_drop)


async def equip_item(
    db: Database, character_id: str, query: str
) -> tuple[ItemRecord | None, str | None]:
    """Equip a matching inventory item; returns (item, error_message)."""

    def _equip(session: Session) -> tuple[ItemRecord | None, str | None]:
        items = list(
            session.scalars(
                select(ItemModel).where(ItemModel.owner_character_id == character_id)
            ).all()
        )
        target = _match_item(items, query)
        if target is None:
            return None, f"You don't have '{query}'."

        record = ItemRecord.from_model(target)
        slot = record.properties.get("slot") or (
            "main_hand" if record.item_type == "weapon" else None
        )
        if not slot:
            return None, f"You cannot equip {record.name}."

        for other in items:
            if other.equipped_slot == slot and other.id != target.id:
                other.equipped_slot = None

        target.equipped_slot = slot
        session.flush()
        return ItemRecord.from_model(target), None

    return await db.write(_equip)


async def use_item(
    db: Database, character_id: str, query: str
) -> tuple[str, CharacterRecord | None]:
    """Use an inventory item (consumable heal or world flag activator)."""

    def _use(session: Session) -> tuple[str, CharacterRecord | None]:
        items = list(
            session.scalars(
                select(ItemModel).where(ItemModel.owner_character_id == character_id)
            ).all()
        )
        target = _match_item(items, query)
        if target is None:
            return f"You don't have '{query}'.", None

        record = ItemRecord.from_model(target)
        heal_hp = record.properties.get("heal_hp")
        unlocks_flag = record.properties.get("unlocks_flag")

        if isinstance(heal_hp, int) and heal_hp > 0:
            char = session.get(CharacterModel, character_id)
            if char is None:
                return "Character not found.", None
            old_hp = char.hp
            char.hp = min(char.max_hp, char.hp + heal_hp)
            char.updated_at = func.datetime("now")
            session.delete(target)
            session.flush()
            session.refresh(char)
            gained = char.hp - old_hp
            return (
                f"You drink {record.name} and recover {gained} HP.",
                CharacterRecord.from_model(char),
            )

        if isinstance(unlocks_flag, str) and unlocks_flag:
            stmt = sqlite_insert(WorldFlagModel).values(
                key=unlocks_flag,
                value_json="true",
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=[WorldFlagModel.key],
                set_={
                    "value_json": stmt.excluded.value_json,
                    "updated_at": func.datetime("now"),
                },
            )
            session.execute(stmt)
            return f"You use {record.name}. Something clicks into place.", None

        return f"Using {record.name} has no effect right now.", None

    return await db.write(_use)


async def take_item_at(
    db: Database,
    character_id: str,
    query: str,
    *,
    room_id: str | None,
    x: int | None,
    y: int | None,
    world_id: str | None = None,
) -> tuple[ItemRecord | None, str | None]:
    """Pick up a matching item at (x, y) or room_id. Returns (item, error_msg)."""

    def _take(session: Session) -> tuple[ItemRecord | None, str | None]:
        if x is not None and y is not None:
            stmt = select(ItemModel).where(
                ItemModel.owner_character_id.is_(None),
                ItemModel.x == x,
                ItemModel.y == y,
            )
            if world_id is not None:
                stmt = stmt.where(ItemModel.world_id == world_id)
        else:
            stmt = select(ItemModel).where(
                ItemModel.owner_character_id.is_(None),
                ItemModel.room_id == room_id,
            )
        items = list(session.scalars(stmt).all())
        target = _match_item(items, query)
        if target is None:
            return None, None
        if target.item_type == "corpse":
            return None, f"You cannot pick up {target.name}."
        target.room_id = None
        target.world_id = None
        target.x = None
        target.y = None
        target.owner_character_id = character_id
        session.flush()
        return ItemRecord.from_model(target), None

    return await db.write(_take)


async def drop_item_at(
    db: Database,
    character_id: str,
    query: str,
    *,
    room_id: str | None,
    x: int | None,
    y: int | None,
    world_id: str | None = None,
) -> ItemRecord | None:
    """Drop a matching item from character_id's inventory onto (x, y) / room_id."""

    def _drop(session: Session) -> ItemRecord | None:
        items = list(
            session.scalars(
                select(ItemModel).where(ItemModel.owner_character_id == character_id)
            ).all()
        )
        target = _match_item(items, query)
        if target is None:
            return None
        target.owner_character_id = None
        target.equipped_slot = None
        target.room_id = room_id
        target.world_id = world_id
        target.x = x
        target.y = y
        session.flush()
        return ItemRecord.from_model(target)

    return await db.write(_drop)


async def drop_all_inventory_and_spawn_corpse(
    db: Database,
    character_id: str,
    *,
    character_name: str,
    room_id: str | None,
    x: int | None,
    y: int | None,
    ticks_remaining: int = 30,
    world_id: str | None = None,
) -> list[ItemRecord]:
    """Drop all items held by character_id and leave a temporary corpse in that cell."""

    def _drop_all(session: Session) -> list[ItemRecord]:
        held = list(
            session.scalars(
                select(ItemModel).where(ItemModel.owner_character_id == character_id)
            ).all()
        )
        dropped: list[ItemRecord] = []
        for item in held:
            item.owner_character_id = None
            item.equipped_slot = None
            item.room_id = room_id
            item.world_id = world_id
            item.x = x
            item.y = y
            dropped.append(ItemRecord.from_model(item))

        corpse = ItemModel(
            id=str(uuid.uuid4()),
            template_id="corpse:player",
            name=f"Body of {character_name}",
            item_type="corpse",
            owner_character_id=None,
            room_id=room_id,
            world_id=world_id,
            x=x,
            y=y,
            properties_json=json.dumps(
                {
                    "ticks_remaining": ticks_remaining,
                    "description": f"The fallen remains of {character_name}.",
                }
            ),
        )
        session.add(corpse)
        session.flush()
        dropped.append(ItemRecord.from_model(corpse))
        return dropped

    return await db.write(_drop_all)


async def tick_corpses(db: Database, world_id: str | None = None) -> int:
    """Decrement corpse lifetimes by 1 tick and remove expired corpses. Returns removed count."""

    def _tick(session: Session) -> int:
        stmt = select(ItemModel).where(
            ItemModel.item_type == "corpse",
            ItemModel.owner_character_id.is_(None),
        )
        if world_id is not None:
            stmt = stmt.where(ItemModel.world_id == world_id)
        corpses = list(session.scalars(stmt).all())
        removed = 0
        for corpse in corpses:
            try:
                props = json.loads(corpse.properties_json or "{}")
            except json.JSONDecodeError:
                props = {}
            remaining = int(props.get("ticks_remaining", 0)) - 1
            if remaining <= 0:
                session.delete(corpse)
                removed += 1
            else:
                props["ticks_remaining"] = remaining
                corpse.properties_json = json.dumps(props)
        session.flush()
        return removed

    return await db.write(_tick)
