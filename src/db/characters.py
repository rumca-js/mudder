"""SQLAlchemy repository helpers for characters and world/room sync."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from src.db.connection import Database
from src.db.models import CharacterModel, RoomModel, WorldModel
from src.engine.world import World


@dataclass(frozen=True, slots=True)
class CharacterRecord:
    """Persisted character data transfer object."""

    id: str
    name: str
    race: str
    char_class: str
    level: int
    xp: int
    hp: int
    max_hp: int
    stamina: int
    mana: int
    room_id: str | None
    world_id: str | None
    x: int | None
    y: int | None
    strength: int = 10
    dexterity: int = 10
    constitution: int = 10
    intelligence: int = 10
    wisdom: int = 10
    charisma: int = 10
    role: str = "manual"

    @classmethod
    def from_model(cls, model: CharacterModel) -> CharacterRecord:
        return cls(
            id=model.id,
            name=model.name,
            race=model.race,
            char_class=model.char_class,
            level=model.level,
            xp=model.xp,
            hp=model.hp,
            max_hp=model.max_hp,
            stamina=model.stamina,
            mana=model.mana,
            room_id=model.room_id,
            world_id=model.world_id,
            x=model.x,
            y=model.y,
            strength=model.strength,
            dexterity=model.dexterity,
            constitution=model.constitution,
            intelligence=model.intelligence,
            wisdom=model.wisdom,
            charisma=model.charisma,
            role=model.role,
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "race": self.race,
            "class": self.char_class,
            "role": self.role,
            "level": self.level,
            "xp": self.xp,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "stamina": self.stamina,
            "mana": self.mana,
            "strength": self.strength,
            "dexterity": self.dexterity,
            "constitution": self.constitution,
            "intelligence": self.intelligence,
            "wisdom": self.wisdom,
            "charisma": self.charisma,
            "room_id": self.room_id,
            "world_id": self.world_id,
            "x": self.x,
            "y": self.y,
        }


async def sync_world(db: Database, world: World) -> None:
    """Upsert static world and room rows so character foreign keys remain valid."""

    def _sync(session: Session) -> None:
        world_stmt = sqlite_insert(WorldModel).values(
            id=world.id,
            name=world.name,
            description=world.description,
        )
        world_stmt = world_stmt.on_conflict_do_update(
            index_elements=[WorldModel.id],
            set_={
                "name": world_stmt.excluded.name,
                "description": world_stmt.excluded.description,
            },
        )
        session.execute(world_stmt)

        for room in world.rooms.values():
            room_stmt = sqlite_insert(RoomModel).values(
                id=room.id,
                world_id=room.world_id,
                x=room.x,
                y=room.y,
                terrain=room.terrain,
                passable=int(room.passable),
                title=room.title,
                description=room.description,
            )
            room_stmt = room_stmt.on_conflict_do_update(
                index_elements=[RoomModel.id],
                set_={
                    "world_id": room_stmt.excluded.world_id,
                    "x": room_stmt.excluded.x,
                    "y": room_stmt.excluded.y,
                    "terrain": room_stmt.excluded.terrain,
                    "passable": room_stmt.excluded.passable,
                    "title": room_stmt.excluded.title,
                    "description": room_stmt.excluded.description,
                },
            )
            session.execute(room_stmt)

    await db.write(_sync)


async def list_characters(db: Database) -> list[CharacterRecord]:
    """Return all saved characters ordered by name."""

    def _query(session: Session) -> list[CharacterRecord]:
        stmt = select(CharacterModel).order_by(func.lower(CharacterModel.name))
        models = session.scalars(stmt).all()
        return [CharacterRecord.from_model(m) for m in models]

    return await db.read(_query)


async def get_character_by_name(db: Database, name: str) -> CharacterRecord | None:
    """Fetch a character by exact name (case-insensitive), or None."""

    def _query(session: Session) -> CharacterRecord | None:
        stmt = select(CharacterModel).where(
            func.lower(CharacterModel.name) == name.lower()
        )
        model = session.scalars(stmt).first()
        return CharacterRecord.from_model(model) if model else None

    return await db.read(_query)


async def get_character_by_id(
    db: Database, character_id: str
) -> CharacterRecord | None:
    """Fetch a character by ID, or None."""

    def _query(session: Session) -> CharacterRecord | None:
        model = session.get(CharacterModel, character_id)
        return CharacterRecord.from_model(model) if model else None

    return await db.read(_query)


async def create_character(
    db: Database,
    *,
    name: str,
    race: str,
    char_class: str,
    max_hp: int,
    stamina: int,
    mana: int,
    room_id: str,
    world_id: str,
    x: int | None = None,
    y: int | None = None,
    attributes: dict[str, int] | None = None,
    role: str = "manual",
) -> CharacterRecord:
    """Insert a new character and return its persisted record."""
    char_id = str(uuid.uuid4())
    attrs = attributes or {}

    def _insert(session: Session) -> CharacterRecord:
        model = CharacterModel(
            id=char_id,
            name=name,
            race=race,
            char_class=char_class,
            role=role,
            level=1,
            xp=0,
            hp=max_hp,
            max_hp=max_hp,
            stamina=stamina,
            mana=mana,
            strength=attrs.get("strength", 10),
            dexterity=attrs.get("dexterity", 10),
            constitution=attrs.get("constitution", 10),
            intelligence=attrs.get("intelligence", 10),
            wisdom=attrs.get("wisdom", 10),
            charisma=attrs.get("charisma", 10),
            room_id=room_id,
            world_id=world_id,
            x=x,
            y=y,
        )
        session.add(model)
        session.flush()
        session.refresh(model)
        return CharacterRecord.from_model(model)

    return await db.write(_insert)


async def update_character_location(
    db: Database,
    character_id: str,
    *,
    room_id: str,
    world_id: str,
    x: int | None,
    y: int | None,
) -> None:
    """Persist a character's current room and coordinates."""

    def _update(session: Session) -> None:
        stmt = (
            update(CharacterModel)
            .where(CharacterModel.id == character_id)
            .values(
                room_id=room_id,
                world_id=world_id,
                x=x,
                y=y,
                updated_at=func.datetime("now"),
            )
        )
        session.execute(stmt)

    await db.write(_update)


async def update_character_role(
    db: Database, character_id: str, role: str
) -> CharacterRecord | None:
    """Persist a character's combat role/stance and return the updated record."""

    def _update(session: Session) -> CharacterRecord | None:
        char = session.get(CharacterModel, character_id)
        if char is None:
            return None
        char.role = role
        char.updated_at = func.datetime("now")
        session.flush()
        session.refresh(char)
        return CharacterRecord.from_model(char)

    return await db.write(_update)
