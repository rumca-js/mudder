# Database Schema (SQLite WAL)

## Connection & Pragmas

Every SQLite connection should configure WAL mode and a busy timeout on startup:

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 5000;
PRAGMA foreign_keys = ON;
```

## Planned Tables

> [!NOTE]
> These tables represent the initial planned model and will be refined as game mechanics are specified.

- **`players` / `characters`**: `id`, `name` (unique), `race`, `class`, `level`, `xp`, `hp`, `max_hp`, `stamina`, `mana`, `room_id` (or `world_id`, `x`, `y`), `created_at`, `updated_at`.
- **`worlds`**: `id`, `name`, `width`, `height`, `description`.
- **`rooms` / `cells`**: `id`, `world_id`, `x`, `y`, `terrain`, `passable`, `title`, `description`, `ambient_sound`.
- **`items`**: `id`, `template_id`, `name`, `item_type`, `owner_character_id` (nullable), `room_id` (nullable), `equipped_slot` (nullable), `properties_json`.
- **`npcs`**: `id`, `template_id`, `name`, `room_id`, `hp`, `max_hp`, `aggressiveness`, `state_json`.
- **`world_flags`**: `key`, `value_json`, `updated_at` (for persistent activators, doors, quests).
