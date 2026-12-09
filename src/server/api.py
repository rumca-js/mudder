"""HTTP API routes for character templates, listing, and creation."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from src.db import Database, create_character, get_character_by_name, list_characters
from src.engine.character import (
    ABILITY_NAMES,
    DEFAULT_ATTRIBUTES,
    POINT_BUY_COSTS,
    POINT_BUY_MAX,
    POINT_BUY_MIN,
    POINT_BUY_POOL,
    VALID_ROLES,
    ClassTemplate,
    RaceTemplate,
    compute_starting_stats,
    validate_point_buy,
)
from src.engine.world import World


class CreateCharacterRequest(BaseModel):
    """Payload for creating a new character."""

    name: str = Field(..., min_length=1, max_length=24)
    race: str = Field(..., min_length=1)
    char_class: str = Field(..., alias="class", min_length=1)
    attributes: dict[str, int] | None = None
    role: str = "defend"


def create_api_router(
    db: Database,
    world: World,
    races: dict[str, RaceTemplate],
    classes: dict[str, ClassTemplate],
) -> APIRouter:
    """Build REST endpoints for character selection and creation."""
    router = APIRouter(prefix="/api")

    @router.get("/templates")
    async def get_templates() -> dict:
        return {
            "races": [asdict(r) for r in races.values()],
            "classes": [asdict(c) for c in classes.values()],
            "roles": list(VALID_ROLES),
            "point_buy": {
                "pool": POINT_BUY_POOL,
                "min": POINT_BUY_MIN,
                "max": POINT_BUY_MAX,
                "costs": {str(k): v for k, v in POINT_BUY_COSTS.items()},
                "abilities": list(ABILITY_NAMES),
            },
        }

    @router.get("/characters")
    async def get_characters() -> dict:
        chars = await list_characters(db)
        return {"characters": [c.to_dict() for c in chars]}

    @router.post("/characters", status_code=201)
    async def post_character(payload: CreateCharacterRequest) -> dict:
        clean_name = payload.name.strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Character name cannot be blank.")

        race = races.get(payload.race)
        if race is None:
            raise HTTPException(status_code=400, detail=f"Unknown race: {payload.race}")

        char_class = classes.get(payload.char_class)
        if char_class is None:
            raise HTTPException(status_code=400, detail=f"Unknown class: {payload.char_class}")

        existing = await get_character_by_name(db, clean_name)
        if existing is not None:
            raise HTTPException(status_code=409, detail=f"Character '{clean_name}' already exists.")

        role = payload.role.strip().lower()
        if role not in VALID_ROLES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid role '{payload.role}'. Choose from: {', '.join(VALID_ROLES)}.",
            )

        if payload.attributes is not None:
            try:
                attributes = validate_point_buy(payload.attributes)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        else:
            attributes = dict(DEFAULT_ATTRIBUTES)

        start_room = world.get_room(world.start_room_id)
        max_hp, stamina, mana = compute_starting_stats(race, char_class, attributes)

        try:
            created = await create_character(
                db,
                name=clean_name,
                race=race.id,
                char_class=char_class.id,
                max_hp=max_hp,
                stamina=stamina,
                mana=mana,
                room_id=world.start_room_id,
                world_id=world.id,
                x=start_room.x if start_room else None,
                y=start_room.y if start_room else None,
                attributes=attributes,
                role=role,
            )
        except IntegrityError as exc:
            raise HTTPException(
                status_code=409, detail=f"Character '{clean_name}' already exists."
            ) from exc

        return {"character": created.to_dict()}

    return router
