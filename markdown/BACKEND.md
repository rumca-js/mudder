# Backend Architecture

## Transport & Concurrency

- **HTTP & WebSockets:** `FastAPI` + `uvicorn` serves the static client (`static/`), REST lobby endpoints (`/health`, `/api/templates`, `/api/characters`), and persistent WebSocket connections (`/ws`).
- **Session Registry:** `RoomBroadcaster` (`src/server/ws.py`) maps active WebSocket connections by `player_id` and resolves room membership via `GameEngine` so broadcasts can be scoped to a room or the entire world.

## Main Game Loop

- Runs continuously on server startup via FastAPI `lifespan` as a background `asyncio.Task` (`GameTickLoop` in `src/engine/loop.py`).
- Processes:
  - Player commands received over `/ws` (`look`, `n/s/e/w`, `examine`, `take`, `drop`, `inventory`, `equip`, `use`, `talk`, `choose`, `attack`, `say`, `shout`, `help`).
  - Periodic world ticks (`GameEngine.process_tick`) for hostile NPC actions.
  - Real-time JSON event broadcasting (`room`, `character`, `dialog`, `say`, `shout`, `system`, `info`, `error`).

## Command Pipeline

1. Client sends command JSON (`{"command": "..."}`) or plain text over `/ws`.
2. `parse_command` (`src/engine/parser.py`) normalizes input into `ParsedCommand(verb, target, raw)`.
3. `GameEngine.handle_command` validates state, updates SQLite via `src/db/`, and emits events to affected clients via `RoomBroadcaster`.

## Database Access Pattern

- SQLAlchemy 2.0 ORM (`src/db/models.py`) backed by SQLite in `WAL` mode (`PRAGMA journal_mode = WAL;`, `PRAGMA busy_timeout = 5000;`, `PRAGMA foreign_keys = ON;`).
- Reads (`Database.read`) run in worker threads via `asyncio.to_thread`.
- Writes (`Database.write`) are serialized through a single `asyncio.Lock` to prevent `database is locked` contention.
