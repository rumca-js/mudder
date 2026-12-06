# Backend Architecture

## Transport & Concurrency

- **WebSockets:** The server accepts persistent WebSocket connections (via `FastAPI` native WebSockets or `Flask` + `Flask-SocketIO`).
- **Session Registry:** Maps active WebSocket connections to authenticated player/character IDs and their current room/world coordinates so broadcasts can be scoped to nearby players or specific rooms.

## Main Game Loop

- Runs continuously on server startup as a background task (`asyncio.create_task` or `socketio.start_background_task`).
- Processes:
  - Queued player commands (movement, `look`, `take`, `drop`, `attack`, `say`, `shout`, etc.).
  - Periodic world ticks (NPC behavior, cooldowns, status effects, timed cleanups).
  - Event broadcasting to connected WebSocket clients.

## Command Pipeline

1. Client sends raw command string over WebSocket.
2. Server parser normalizes input into `(verb, target, args)`.
3. Engine validates permissions, room state, and entity `acceptedCommands`.
4. Engine applies state changes, persists updates via the database layer, and emits narrative/state messages to affected clients.

## Database Access Pattern

- Reads can run concurrently under SQLite WAL mode.
- Writes are serialized through a **single writer** (either a single-threaded `asyncio` event loop or a dedicated `queue.Queue` writer worker) to prevent `sqlite3.OperationalError: database is locked`.
