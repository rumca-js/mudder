> Note: When a TODO item is completed, check whether any resulting architectural choice should be recorded under `# Decisions` in `markdown/PROJECT.md` or in the relevant spec file.
> Move done things into DONE

# TODO
 - add weight of inventory
 - should places be connected via grpah?
- [ ] Enhance combat mechanics with status effects and tick-based cooldowns.
- if goblin is killed, he is no more. maybe we should 'spawn it' regularly?
- can we have save states?

# DONE

## 1. Project Setup
- [x] Choose WebSocket framework (`FastAPI` vs. `Flask` + `Flask-SocketIO`) and record in `markdown/PROJECT.md`.
- [x] Initialize Python project structure (`src/`, `tests/`, `static/`, `data/`, `pyproject.toml`).
- [x] Update `markdown/BUILD.md` with actual install, run, and test commands.

## 2. Database & Persistence
- [x] Implement SQLite WAL connection helper with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;`.
- [x] Implement single-writer coordination and initial schema migrations/tables (`markdown/SCHEMA.md`).
- [x] Add unit tests for concurrent reads + serialized writes.

## 3. Core Engine & Server
- [x] Implement basic world/room model and seed starter area.
- [x] Implement command parser (`look`, `n/s/e/w`, `say`, `shout`, `help`).
- [x] Implement WebSocket server and room-scoped event broadcasting.
- [x] Implement background game tick loop.

## 4. Browser Client
- [x] Build minimal terminal-style HTML/CSS/JS client connecting over WebSockets.
- [x] Add command history, location banner, and auto-scrolling event log.

## 5. switched to sqlalchemy

## 6. Character Persistence & Login
- [x] Add `data/races.json` and `data/classes.json` templates and stat calculation.
- [x] Persist characters (`characters` table) and sync world/rooms to SQLite.
- [x] Add `/api/templates` and `/api/characters` endpoints and resume saved `room_id` on `/ws`.
- [x] Add character selection/creation UI and HUD stats to the browser client.

## 7. Items, Inventories & World Flags
- [x] Add `data/items/starter.json` templates (`template_id` namespaced) and idempotent room seeding.
- [x] Persist `items` and `world_flags` via SQLAlchemy.
- [x] Implement `examine`, `take`, `drop`, `inventory`, `equip`, and `use` commands.

## 8. NPCs, Dialogs & Tick-Driven Behavior
- [x] Add `data/characters/starter.json` and `data/dialogs/starter.json` templates and loaders.
- [x] Persist `npcs` via SQLAlchemy and seed starter NPCs idempotently.
- [x] Implement `talk`, `choose`, `attack` commands and hostile NPC tick behavior.

## 9. Lobby, Connect/Options & Help Flow
- [x] Add 3-screen browser flow (Connect host/port & Options -> Character Select/Creator -> World View).
- [x] Implement `help` command outputting available commands.

## 10. Map Viewport & Top HUD
- [x] Send 2D `(x, y)` room map data in `room` events and add `stats` command.
- [x] Render `#map-panel` (`ascii` / `glyph` / `none`) and Top HUD quick-action buttons (`Look`, `Stats`, `Inventory`, `Help`).

## 11. D&D Ability Scores & Point-Buy Character Creator
- [x] Add 6 D&D attributes (`strength`, `dexterity`, `constitution`, `intelligence`, `wisdom`, `charisma`) with 27-point buy validation, DB persistence, stat modifiers, and interactive `-`/`+` creator UI.

## 12. Combat, NPC Triggers, Death/Respawn, Audio & Engine Split
- [x] Color-code Top HUD HP (`>90%` green, `<10%` red).
- [x] Add NPC `(x, y)` coordinates and 4-cell hostile `aggro_radius` chase/attack triggers.
- [x] Add zero-asset Web Audio API sound effects (`static/js/audio.js`) and Options toggle.
- [x] Add level `spawn` point, player death/respawn, inventory drop, and expiring player corpses.
- [x] Add continuous auto-combat (`attack <npc>` until death or `stop`) and character combat roles (`manual`, `defend`, `passive`).
- [x] Split `src/engine/loop.py` into `session.py`, `views.py`, `item_commands.py`, and `combat.py`.

## 13. Multi-World, Live Worlds & Tick Scalability
- [x] Add second world `orchard` (`Silverleaf Orchard`) with druids, goblin, and bidirectional portals.
- [x] Default character role to `"defend"`.
- [x] Skip empty worlds in `GameEngine.process_tick` so only live worlds (with active players) tick.
- [x] Cache active-world living NPCs in memory during ticks and evict when the last player leaves.

