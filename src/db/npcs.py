"""SQLAlchemy repository helpers for NPCs and combat vitals."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.db.characters import CharacterRecord
from src.db.connection import Database
from src.db.models import CharacterModel, NpcModel, WorldFlagModel
from src.engine.npc import NpcTemplate
from src.engine.world import World


@dataclass(frozen=True, slots=True)
class NpcRecord:
    """Persisted NPC instance data transfer object."""

    id: str
    template_id: str
    name: str
    room_id: str | None
    hp: int
    max_hp: int
    aggressiveness: str
    state: dict[str, Any]
    x: int | None = None
    y: int | None = None
    world_id: str | None = None

    @classmethod
    def from_model(cls, model: NpcModel) -> NpcRecord:
        try:
            state = json.loads(model.state_json or "{}")
        except json.JSONDecodeError:
            state = {}
        return cls(
            id=model.id,
            template_id=model.template_id,
            name=model.name,
            room_id=model.room_id,
            hp=model.hp,
            max_hp=model.max_hp,
            aggressiveness=model.aggressiveness,
            state=state,
            x=model.x,
            y=model.y,
            world_id=model.world_id,
        )


async def seed_room_npcs(
    db: Database, world: World, templates: dict[str, NpcTemplate]
) -> None:
    """Idempotently spawn starter NPCs once per world."""
    seed_key = f"seeded:{world.id}:npcs"

    def _seed(session: Session) -> None:
        if session.get(WorldFlagModel, seed_key) is not None:
            return

        for room in world.rooms.values():
            for tpl_id in room.seed_npcs:
                tpl = templates.get(tpl_id)
                if tpl is None:
                    continue
                session.add(
                    NpcModel(
                        id=str(uuid.uuid4()),
                        template_id=tpl.template_id,
                        name=tpl.name,
                        room_id=room.id,
                        world_id=world.id,
                        x=room.x,
                        y=room.y,
                        hp=tpl.max_hp,
                        max_hp=tpl.max_hp,
                        aggressiveness=tpl.aggressiveness,
                        state_json="{}",
                    )
                )

        session.add(WorldFlagModel(key=seed_key, value_json="true"))

    await db.write(_seed)


async def list_room_npcs(db: Database, room_id: str) -> list[NpcRecord]:
    """Return all living NPCs currently in room_id."""

    def _query(session: Session) -> list[NpcRecord]:
        stmt = (
            select(NpcModel)
            .where(NpcModel.room_id == room_id, NpcModel.hp > 0)
            .order_by(NpcModel.name)
        )
        return [NpcRecord.from_model(m) for m in session.scalars(stmt).all()]

    return await db.read(_query)


async def list_all_living_npcs(
    db: Database, world_id: str | None = None
) -> list[NpcRecord]:
    """Return all living NPCs, optionally filtered by world_id."""

    def _query(session: Session) -> list[NpcRecord]:
        stmt = select(NpcModel).where(NpcModel.hp > 0)
        if world_id is not None:
            stmt = stmt.where(NpcModel.world_id == world_id)
        stmt = stmt.order_by(NpcModel.name)
        return [NpcRecord.from_model(m) for m in session.scalars(stmt).all()]

    return await db.read(_query)


async def update_npc_location(
    db: Database,
    npc_id: str,
    *,
    room_id: str | None,
    x: int,
    y: int,
) -> NpcRecord | None:
    """Update an NPC's grid coordinates and optional named room_id."""

    def _update(session: Session) -> NpcRecord | None:
        npc = session.get(NpcModel, npc_id)
        if npc is None:
            return None
        npc.room_id = room_id
        npc.x = x
        npc.y = y
        session.flush()
        return NpcRecord.from_model(npc)

    return await db.write(_update)


async def damage_npc(db: Database, npc_id: str, amount: int) -> NpcRecord | None:
    """Apply damage to an NPC and return its updated record."""

    def _damage(session: Session) -> NpcRecord | None:
        npc = session.get(NpcModel, npc_id)
        if npc is None:
            return None
        npc.hp = max(0, npc.hp - max(0, amount))
        session.flush()
        return NpcRecord.from_model(npc)

    return await db.write(_damage)


async def update_character_vitals(
    db: Database,
    character_id: str,
    *,
    hp_delta: int = 0,
    xp_delta: int = 0,
) -> CharacterRecord | None:
    """Adjust a character's HP and XP in SQLite and return the updated record."""

    def _update(session: Session) -> CharacterRecord | None:
        char = session.get(CharacterModel, character_id)
        if char is None:
            return None
        if hp_delta != 0:
            char.hp = max(0, min(char.max_hp, char.hp + hp_delta))
        if xp_delta != 0:
            char.xp = max(0, char.xp + xp_delta)
        char.updated_at = func.datetime("now")
        session.flush()
        session.refresh(char)
        return CharacterRecord.from_model(char)

    return await db.write(_update)


async def respawn_character(
    db: Database,
    character_id: str,
    *,
    room_id: str,
    world_id: str,
    x: int | None,
    y: int | None,
) -> CharacterRecord | None:
    """Restore a slain character to full HP at the given spawn location."""

    def _respawn(session: Session) -> CharacterRecord | None:
        char = session.get(CharacterModel, character_id)
        if char is None:
            return None
        char.hp = char.max_hp
        char.room_id = room_id
        char.world_id = world_id
        char.x = x
        char.y = y
        char.updated_at = func.datetime("now")
        session.flush()
        session.refresh(char)
        return CharacterRecord.from_model(char)

    return await db.write(_respawn)
