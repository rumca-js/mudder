# Directory Structure

> [!NOTE]
> `mudder/` separates the Python backend (`src/`), browser client (`static/`), and static data-driven world definitions (`data/`). Mutable runtime state lives in a single SQLite (`WAL`) database file rather than `data/`.

```text
mudder/
├── markdown/                   # Project documentation, specs, schemas, and backlog
│   ├── PROJECT.md              # Core vision, design principles, and permanent decisions
│   ├── DIRSTRUCT.md            # Repository and data directory layout (this file)
│   ├── SPEC.md                 # Technical specification and core architecture
│   ├── BACKEND.md              # Server architecture, game loop, and WebSocket transport
│   ├── SCHEMA.md               # SQLite WAL setup and database schema
│   ├── UI.md                   # Browser client layout and interaction design
│   ├── BUILD.md                # Setup, dependencies, and run/test commands
│   └── TODO.md                 # Open tasks and milestones
├── Makefile                    # Convenience targets (install, run, test)
├── pyproject.toml              # Python project metadata, dependencies, and pytest config
├── src/                        # Python backend package
│   ├── __init__.py
│   ├── engine/                 # Core game loop, command parser, world/room model, combat
│   │   ├── __init__.py
│   │   ├── character.py        # Race/class templates, D&D point-buy validation, stat calculation
│   │   ├── combat.py           # Dialogs, auto-combat, NPC aggro/chase AI, death/respawn
│   │   ├── item_commands.py    # Inventory, examine, take, drop, equip, and use handlers
│   │   ├── items.py            # Item templates and loader
│   │   ├── loop.py             # GameEngine coordinator & async background game tick loop
│   │   ├── npc.py              # NPC templates and dialog graph loader
│   │   ├── parser.py           # Command parser (verb, target)
│   │   ├── session.py          # EventBroadcaster protocol, PlayerSession, constants
│   │   ├── views.py            # Movement, stats, and 2D room/map snapshot builder
│   │   └── world.py            # Hybrid room/grid world model, spawn point, & template loader
│   ├── db/                     # SQLAlchemy ORM models, SQLite WAL engine, single-writer coordination
│   │   ├── __init__.py
│   │   ├── models.py           # SQLAlchemy DeclarativeBase ORM models
│   │   ├── characters.py       # Character & world sync repository helpers
│   │   ├── items.py            # Item, inventory, and world_flag repository helpers
│   │   ├── npcs.py             # NPC & combat vitals repository helpers
│   │   └── connection.py       # WAL PRAGMA setup and single-writer helper
│   ├── server/                 # FastAPI HTTP/WebSocket server, session registry, broadcasting
│   │   ├── __init__.py
│   │   ├── api.py              # REST endpoints (/api/templates, /api/characters)
│   │   └── ws.py               # WebSocket endpoint (/ws) and room-scoped broadcaster
│   └── main.py                 # FastAPI app entrypoint, lifespan, & static file mount
├── static/                     # Browser client assets
│   ├── index.html
│   ├── css/
│   │   └── style.css
│   └── js/
│       ├── audio.js            # Zero-asset Web Audio API sound synthesizer
│       └── client.js           # Browser WebSocket client, HUD, map, and creator UI
├── data/                       # Static world & entity templates (data-driven, themeable)
│   ├── config.json             # Global engine/game settings
│   ├── commands.json           # Command definitions and aliases
│   ├── actions.json            # Interactive actions and skill check rules
│   ├── classes.json            # Character classes
│   ├── races.json              # Character races
│   ├── skills.json             # Skill definitions
│   ├── worlds/                 # Level/world definitions (e.g., worlds/<world_id>/)
│   ├── items/                  # Item templates (namespaced template_ids, e.g., level1:rusty_key)
│   ├── characters/             # NPC/enemy templates
│   └── dialogs/                # NPC dialog trees/graphs
├── tests/                      # Automated unit and integration tests
└── README.md                   # Root project overview and quickstart
```

## Responsibilities

- **`markdown/`**: Living architecture, schema, UI, build, and backlog docs.
- **`src/`**: Authoritative Python server, game engine, and SQLite persistence layer.
- **`static/`**: Thin browser terminal/map client communicating over WebSockets.
- **`data/`**: Version-controlled static definitions (templates) loaded by the engine and editable by hand or future content editors.
- **`tests/`**: Unit and integration tests for parser, engine rules, SQLite WAL concurrency, and WebSocket transport.
