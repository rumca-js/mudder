# Database Schema (SQLite WAL via SQLAlchemy)

## Connection & Pragmas

Every SQLAlchemy SQLite connection configures WAL mode and a busy timeout on connect (`src/db/connection.py`):

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 5000;
PRAGMA foreign_keys = ON;
```

## Planned Tables

> [!NOTE]
> These tables represent the initial planned model and will be refined as game mechanics are specified. Static definitions (worlds, rooms, item/NPC templates) live in `data/` config files using namespaced `template_id`s (e.g., `level1:rusty_key`); SQLite stores mutable runtime state and unique instance `id`s.

- **`players` / `characters`**: `id`, `name` (unique), `race`, `class`, `role` (`defend` / `manual` / `passive`, default `defend`), `level`, `xp`, `hp`, `max_hp`, `stamina`, `mana`, `strength`, `dexterity`, `constitution`, `intelligence`, `wisdom`, `charisma`, `room_id`, `world_id`, `x`, `y`, `created_at`, `updated_at`.
- **`worlds`**: `id`, `name`, `width`, `height`, `description`.
- **`rooms` / `cells`**: `id`, `world_id`, `x`, `y`, `terrain`, `passable`, `title`, `description`, `ambient_sound`.
- **`items`**: `id`, `template_id`, `name`, `item_type` (including `corpse`), `owner_character_id` (nullable), `room_id` (nullable), `world_id` (nullable), `x` (nullable), `y` (nullable), `equipped_slot` (nullable), `properties_json`.
- **`npcs`**: `id`, `template_id`, `name`, `room_id` (nullable), `world_id` (nullable), `x` (nullable), `y` (nullable), `hp`, `max_hp`, `aggressiveness`, `state_json`.
- **`world_flags`**: `key`, `value_json`, `updated_at` (for persistent activators, doors, quests).
