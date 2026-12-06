> Note: When a TODO item is completed, check whether any resulting architectural choice should be recorded under `# Decisions` in `markdown/PROJECT.md` or in the relevant spec file.

# TODO

## 1. Project Setup
- [ ] Choose WebSocket framework (`FastAPI` vs. `Flask` + `Flask-SocketIO`) and record in `markdown/PROJECT.md`.
- [ ] Initialize Python project structure (`src/`, `tests/`, `static/`, `data/`, `pyproject.toml` or `requirements.txt`).
- [ ] Update `markdown/BUILD.md` with actual install, run, and test commands.

## 2. Database & Persistence
- [ ] Implement SQLite WAL connection helper with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;`.
- [ ] Implement single-writer coordination and initial schema migrations/tables (`markdown/SCHEMA.md`).
- [ ] Add unit tests for concurrent reads + serialized writes.

## 3. Core Engine & Server
- [ ] Implement basic world/room model and seed starter area.
- [ ] Implement command parser (`look`, `n/s/e/w`, `say`, `shout`, `help`).
- [ ] Implement WebSocket server and room-scoped event broadcasting.
- [ ] Implement background game tick loop.

## 4. Browser Client
- [ ] Build minimal terminal-style HTML/CSS/JS client connecting over WebSockets.
- [ ] Add command history, location banner, and auto-scrolling event log.
