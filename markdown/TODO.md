> Note: When a TODO item is completed, check whether any resulting architectural choice should be recorded under `# Decisions` in `markdown/PROJECT.md` or in the relevant spec file.
> Move done things into DONE

# TODO
 - create menu. "Start Game", "Options", etc. user should be able to select ip / port
 - start game leads into character creators. something like D&D. strength, dexterity, etc. name class,
 - there is no 'Map' as in reference project. Referenced project has char map, glyph map. some items can be created as data by SVG, if necessary
 - there should be help for user commands. help shows in output available commands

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

## 5. Character Persistence & Login
- [x] Add `data/races.json` and `data/classes.json` templates and stat calculation.
- [x] Persist characters (`characters` table) and sync world/rooms to SQLite.
- [x] Add `/api/templates` and `/api/characters` endpoints and resume saved `room_id` on `/ws`.
- [x] Add character selection/creation UI and HUD stats to the browser client.

## 6. Items, Inventories & World Flags
- [x] Add `data/items/starter.json` templates (`template_id` namespaced) and idempotent room seeding.
- [x] Persist `items` and `world_flags` via SQLAlchemy.
- [x] Implement `examine`, `take`, `drop`, `inventory`, `equip`, and `use` commands.

## 7. NPCs, Dialogs & Tick-Driven Behavior
- [x] Add `data/characters/starter.json` and `data/dialogs/starter.json` templates and loaders.
- [x] Persist `npcs` via SQLAlchemy and seed starter NPCs idempotently.
- [x] Implement `talk`, `choose`, `attack` commands and hostile NPC tick behavior.

## 5. switched to sqlalchemy
