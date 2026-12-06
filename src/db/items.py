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
