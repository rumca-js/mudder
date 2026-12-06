"""SQLAlchemy SQLite WAL persistence layer."""

from src.db.characters import (
    CharacterRecord,
    create_character,
    get_character_by_id,
    get_character_by_name,
    list_characters,
    sync_world,
    update_character_location,
)
from src.db.connection import Database, create_sqlite_engine, init_schema
from src.db.items import (
    ItemRecord,
    drop_item,
    equip_item,
    get_world_flag,
    list_character_items,
    list_room_items,
    seed_room_items,
    set_world_flag,
    take_item,
    use_item,
)
from src.db.models import (
    Base,
    CharacterModel,
    ItemModel,
    NpcModel,
    RoomModel,
    WorldFlagModel,
    WorldModel,
)

__all__ = [
    "Base",
    "CharacterModel",
    "CharacterRecord",
    "Database",
    "ItemModel",
    "ItemRecord",
    "NpcModel",
    "RoomModel",
    "WorldFlagModel",
    "WorldModel",
    "create_character",
    "create_sqlite_engine",
    "drop_item",
    "equip_item",
    "get_character_by_id",
    "get_character_by_name",
    "get_world_flag",
    "init_schema",
    "list_character_items",
    "list_characters",
    "list_room_items",
    "seed_room_items",
    "set_world_flag",
    "sync_world",
    "take_item",
    "update_character_location",
    "use_item",
]
