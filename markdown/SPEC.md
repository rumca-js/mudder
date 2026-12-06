# Mudder — Technical Specification

## 1. Overview

Mudder is a lightweight, real-time Multi-User Dungeon (MUD) engine written in Python. It uses WebSockets for bidirectional client-server communication, a single SQLite database in WAL mode for persistence, and a browser-based terminal/map client inspired by `/home/hunter/WorkDir/git/rumca-js.github.io/projects/mud`.

## 2. Planned Directory Structure

```text
mudder/
├── markdown/               # Project documentation, specs, schemas, and backlog
│   ├── PROJECT.md          # Core vision, design principles, and permanent decisions
│   ├── SPEC.md             # Technical specification and directory layout
│   ├── BACKEND.md          # Server architecture, game loop, and WebSocket transport
│   ├── SCHEMA.md           # SQLite WAL setup and database schema
│   ├── UI.md               # Browser client layout and interaction design
│   ├── BUILD.md            # Setup, dependencies, and run/test commands
│   └── TODO.md             # Open tasks and milestones
├── src/                    # Python backend package (planned)
│   ├── engine/             # Core game loop, command parser, entities, combat
│   ├── db/                 # SQLite WAL connection, single-writer queue, queries
│   ├── server/             # WebSocket server, session management, broadcasting
│   └── main.py             # Application entrypoint
├── static/                 # Browser client assets (planned)
│   ├── index.html
│   ├── css/
│   └── js/
├── data/                   # Static/seed world definitions (rooms, items, NPCs) (planned)
├── tests/                  # Automated unit and integration tests (planned)
└── README.md               # Root project overview and quickstart
```

## 3. Core Architecture

- **Authoritative Server:** All game rules, world state, movement validation, combat, and command parsing run on the Python server.
- **Real-Time Transport:** Clients connect over WebSockets. Player commands are sent as messages; room events, chat, combat logs, and state updates are pushed immediately to relevant clients.
- **Game Loop:** A background tick loop processes periodic world events (NPC actions, status effects, item/respawn timers) alongside player-triggered commands.
- **Persistence:** A single SQLite database (`WAL` mode) stores accounts/characters, inventories, and mutable world state, queried through a single-writer coordination pattern to avoid lock contention.
