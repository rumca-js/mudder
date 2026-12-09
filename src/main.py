"""Mudder application entrypoint."""

from __future__ import annotations

import argparse
import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from src.db import Database, seed_room_items, seed_room_npcs, sync_world
from src.db.connection import reset_full_database, reset_world_state
from src.engine.character import load_classes, load_races
from src.engine.items import load_item_templates
from src.engine.loop import GameEngine, GameTickLoop
from src.engine.npc import load_dialogs, load_npc_templates
from src.engine.world import load_world, load_worlds
from src.server.api import create_api_router
from src.server.ws import RoomBroadcaster, create_ws_router

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = BASE_DIR / "data"
STARTER_WORLD_FILE = DATA_DIR / "worlds" / "starter" / "world.json"
WORLDS_DIR = DATA_DIR / "worlds"
RACES_FILE = DATA_DIR / "races.json"
CLASSES_FILE = DATA_DIR / "classes.json"
ITEMS_DIR = DATA_DIR / "items"
CHARACTERS_DIR = DATA_DIR / "characters"
DIALOGS_DIR = DATA_DIR / "dialogs"
DEFAULT_DB_PATH = BASE_DIR / "mudder.db"


def create_app(
    world_file: Path = STARTER_WORLD_FILE,
    worlds_dir: Path | None = WORLDS_DIR,
    races_file: Path = RACES_FILE,
    classes_file: Path = CLASSES_FILE,
    items_dir: Path = ITEMS_DIR,
    characters_dir: Path = CHARACTERS_DIR,
    dialogs_dir: Path = DIALOGS_DIR,
    db_path: Path = DEFAULT_DB_PATH,
    tick_interval: float = 1.0,
    reset: bool = False,
    reset_full: bool = False,
) -> FastAPI:
    """Create and configure the FastAPI application, engine, DB, and tick loop."""
    if reset_full:
        reset_full_database(db_path)
    elif reset:
        tmp_db = Database(db_path)
        reset_world_state(tmp_db)
        tmp_db.close()

    world = load_world(world_file)
    worlds = load_worlds(worlds_dir) if worlds_dir else {}
    worlds[world.id] = world
    races = load_races(races_file)
    classes = load_classes(classes_file)
    item_templates = load_item_templates(items_dir)
    npc_templates = load_npc_templates(characters_dir)
    dialogs = load_dialogs(dialogs_dir)
    db = Database(db_path)
    broadcaster = RoomBroadcaster()
    engine = GameEngine(
        world=world,
        broadcaster=broadcaster,
        db=db,
        item_templates=item_templates,
        npc_templates=npc_templates,
        dialogs=dialogs,
        worlds=worlds,
    )
    broadcaster.set_room_lookup(
        lambda pid: engine.players[pid].room_id if pid in engine.players else None
    )
    tick_loop = GameTickLoop(tick_interval=tick_interval, on_tick=engine.process_tick)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        db.initialize()
        for w in worlds.values():
            await sync_world(db, w)
            await seed_room_items(db, w, item_templates)
            await seed_room_npcs(db, w, npc_templates)
        tick_loop.start()
        try:
            yield
        finally:
            await tick_loop.stop()
            db.close()

    app = FastAPI(title="Mudder", version="0.1.0", lifespan=lifespan)
    app.state.engine = engine
    app.state.broadcaster = broadcaster
    app.state.tick_loop = tick_loop
    app.state.db = db

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Basic health check endpoint."""
        return {"status": "ok"}

    app.include_router(create_api_router(db, world, races, classes))
    app.include_router(create_ws_router(engine, broadcaster, db=db, races=races, classes=classes))

    if STATIC_DIR.exists():
        app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

    return app


app = create_app(
    db_path=Path(os.environ.get("MUDDER_DB_PATH", str(DEFAULT_DB_PATH))),
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for launching the Mudder server."""
    parser = argparse.ArgumentParser(description="Run the Mudder server.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="SQLite DB path")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset world NPCs, ground items, and flags while keeping characters",
    )
    parser.add_argument(
        "--reset-full",
        action="store_true",
        help="Delete the SQLite database and recreate everything from scratch",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """CLI entrypoint supporting --reset and --reset-full startup flags."""
    args = parse_args(argv)
    os.environ["MUDDER_DB_PATH"] = str(args.db)

    if args.reset_full:
        reset_full_database(args.db)
    elif args.reset:
        tmp_db = Database(args.db)
        reset_world_state(tmp_db)
        tmp_db.close()

    uvicorn.run(
        "src.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
