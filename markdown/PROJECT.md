# Introduction

This project is a modern, lightweight, and extensible text-based adventure engine (MUD — Multi-User Dungeon) designed for clean architecture, fast network communication, and an immersive text-driven gaming experience. It brings classic text-based roleplaying mechanics into a clean, modern codebase that is easy to host, modify, and extend.

# Core Design Principles

- **Simplicity and Modularity:**
  The architecture decouples the game engine core (rules, world state, entity management) from the networking layer (client connections, protocol handlers). This makes it easy to write unit tests or swap out transport layers without breaking game logic.

- **Data-Driven World Design:**
  Rooms, items, non-player characters (NPCs), and commands are defined using structured configuration files or clean code abstractions rather than hardcoded scripts. This allows world builders to design maps and expand gameplay content quickly.

- **Responsive Concurrency:**
  Built to handle multiple concurrent players smoothly, ensuring real-time text broadcasting (such as player movements, chat messages, and combat updates) happens instantly without lag or race conditions.

- **Extensible Command Parser:**
  A robust natural language/command parser that translates raw player strings (e.g., `look north`, `get sword`, `say hello`) into discrete game actions with helpful error handling and feedback loops.

- **Extendable**
It should be easy to replace data (like change project from fantasy to cyberpunk, or horror themed game). everything should be modular, and data should be kept separately from code (if possible).

# Architecture Overview

- **Core Engine:** Manages the game loop, tick rates, global state, and entity component systems.
- **World State Management:** Keeps track of connected players, room layouts, item inventories, and mob behaviors.
- **Network / Transport Layer:** Listens for incoming socket connections, handles authentication, and manages session state safely.
- **Scripting / Logic Hooks:** Allows custom event triggers (e.g., entering a specific room triggers a trap or a special dialogue).

# Future Roadmap

- Implementing persistent character storage (database integration).
- Enhancing combat mechanics with status effects and turn/tick-based cooldowns.
- Adding a web-based client viewer for easier browser accessibility.

# The 3 Main Challenges to Address

## 1. HTTP vs. Real-Time Updates (The Biggest Hurdle)

In a traditional MUD, when Player A hits a monster or speaks in a room, Player B needs to see that event immediately without having to press a button or refresh their screen.

- **The HTTP Problem:** Standard HTTP is request-response (client asks, server answers). If you use pure REST APIs, the client has to constantly "poll" the server every second ("Anything new? Anything new?"), which creates lag and unnecessary traffic.
- **The Solution:** Use WebSockets (via Flask-SocketIO). WebSockets allow the server to instantly push messages to all connected clients the moment an event happens.

## 2. SQLite Concurrency & The Main Loop

SQLite is lightweight and great for saving game data, but it has limitations when multiple threads try to write to it at the same time.

- **The Conflict:** If Flask is handling incoming requests in multiple threads, and your "main loop" is reading/writing to SQLite simultaneously, you will frequently run into `sqlite3.OperationalError: database is locked` errors.
- **The Solution:** Keep your active game state in memory (e.g., a Python dictionary or custom classes representing rooms, players, and items) inside your main loop, and use SQLite purely for saving/loading the game state (persistence), or enable SQLite's WAL (Write-Ahead Logging) mode if you do choose to query it live.

## 3. Running a "Main Loop" in Flask

Flask is designed to respond to web requests, meaning it doesn't naturally have a continuous background "tick" or game loop.

- **The Solution:** You can run your game loop in a separate background Python thread using `threading.Thread` right when the Flask app boots up, or use a tool like Flask-SocketIO which manages background tasks cleanly.

# Recommended Tweaks to Your Stack

To make it smooth and frustration-free, consider this stack:

- **Backend:** Python with WebSockets (`FastAPI` with native `asyncio` WebSockets, or `Flask` + `Flask-SocketIO`).
- **State Management:** Single SQLite database in WAL mode (`PRAGMA journal_mode=WAL;`, `PRAGMA busy_timeout=5000;`) using a single-writer pattern (either a single-threaded `asyncio` loop or a dedicated writer queue) to prevent write-lock contention without requiring external database servers.
- **Frontend:** A simple HTML/JS page in the browser featuring a terminal-style text box and an auto-scrolling event log.

# Decisions

It is a place to store project-wise permanent decisions.

- **Real-time communication:** Use WebSockets for bidirectional, real-time server-to-client updates instead of HTTP polling.
- **WebSocket Framework & Packaging:** Use `FastAPI` + `uvicorn` (native `asyncio` WebSockets) with `pyproject.toml` for dependency and package management.
- **World Spatial Model:** Hybrid model — named rooms/scenes connected by exits, with optional `(x, y)` grid coordinates for the browser map UI.
- **Database:** Use a single SQLite database with WAL mode enabled (`PRAGMA journal_mode=WAL;`), SQLAlchemy 2.0 ORM/sessions, and single-writer coordination, avoiding external database dependencies (like Postgres) to keep setup simple.
- **Static Content vs. Runtime State:** Store static world definitions (levels/worlds, rooms/scenes, item templates, NPC templates) in `data/` configuration files so content is separate from code and easy for future editors to read/write. Store mutable runtime state (characters, spawned item/NPC instances, `world_flags`) in SQLite.
- **Entity IDs & Scoping:** Separate namespaced `template_id` values in `data/` (e.g., `level1:rusty_key`, `level1:tavern`) from unique runtime instance `id` values in SQLite (`items`, `npcs`), allowing multiple instances of the same template without key collisions. Characters use global IDs and track their current location (`room_id` or `world_id`, `x`, `y`).
- **Grid Coordinates on Ground Entities & Corpses:** Mutable `items` and `npcs` track optional `(x, y)` grid coordinates (with nullable `room_id`) so NPCs can chase across non-room tiles and slain players drop items and temporary `corpse` items in the exact death cell.
- **Zero-Asset Web Audio:** Use a browser-side Web Audio API synthesizer (`static/js/audio.js`) for default sound effects, with optional audio file playback, so no binary audio assets are required out of the box.
- **Default Character Role:** New characters default to `"defend"` (auto-retaliate) so players are protected when encountering aggressive mobs.
- **Live Worlds & Tick Scoping:** Only worlds/scenes with at least one connected player are "live" and processed by the game tick loop. Empty worlds incur zero tick CPU/DB work; active worlds cache hot tick state (living NPCs) in memory and persist to SQLite only on state changes, evicting the cache when the last player leaves.
- **Inspiration:** Use `/home/hunter/WorkDir/git/rumca-js.github.io/projects/mud` as a design reference for world structure, data-driven commands/entities, and browser terminal/map UI patterns.
