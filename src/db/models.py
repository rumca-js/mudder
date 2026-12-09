"""SQLAlchemy ORM models for Mudder persistence."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for all Mudder SQLAlchemy models."""


class WorldModel(Base):
    """World/level metadata row."""

    __tablename__ = "worlds"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")


class RoomModel(Base):
    """Room/cell row within a world."""

    __tablename__ = "rooms"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    world_id: Mapped[str] = mapped_column(
        String, ForeignKey("worlds.id", ondelete="CASCADE"), nullable=False
    )
    x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    terrain: Mapped[str] = mapped_column(String, nullable=False, default="floor")
    passable: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str] = mapped_column(String, nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ambient_sound: Mapped[str | None] = mapped_column(String, nullable=True)


class CharacterModel(Base):
    """Player character row."""

    __tablename__ = "characters"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    race: Mapped[str] = mapped_column(String, nullable=False)
    char_class: Mapped[str] = mapped_column("class", String, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False, default="defend")
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    xp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hp: Mapped[int] = mapped_column(Integer, nullable=False)
    max_hp: Mapped[int] = mapped_column(Integer, nullable=False)
    stamina: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mana: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    strength: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    dexterity: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    constitution: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    intelligence: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    wisdom: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    charisma: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    room_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True
    )
    world_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("worlds.id", ondelete="SET NULL"), nullable=True
    )
    x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(
        String, nullable=False, server_default=func.datetime("now")
    )
    updated_at: Mapped[str] = mapped_column(
        String, nullable=False, server_default=func.datetime("now")
    )


class ItemModel(Base):
    """Runtime item instance row."""

    __tablename__ = "items"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    template_id: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    item_type: Mapped[str] = mapped_column(String, nullable=False)
    owner_character_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("characters.id", ondelete="CASCADE"), nullable=True
    )
    room_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("rooms.id", ondelete="CASCADE"), nullable=True
    )
    world_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("worlds.id", ondelete="SET NULL"), nullable=True
    )
    x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    equipped_slot: Mapped[str | None] = mapped_column(String, nullable=True)
    properties_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class NpcModel(Base):
    """Runtime NPC instance row."""

    __tablename__ = "npcs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    template_id: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    room_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True
    )
    world_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("worlds.id", ondelete="SET NULL"), nullable=True
    )
    x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hp: Mapped[int] = mapped_column(Integer, nullable=False)
    max_hp: Mapped[int] = mapped_column(Integer, nullable=False)
    aggressiveness: Mapped[str] = mapped_column(String, nullable=False, default="neutral")
    state_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class WorldFlagModel(Base):
    """Persistent world/quest/activator flag."""

    __tablename__ = "world_flags"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False, default="null")
    updated_at: Mapped[str] = mapped_column(
        String, nullable=False, server_default=func.datetime("now")
    )
