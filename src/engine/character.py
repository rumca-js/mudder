"""Character templates (races, classes) and stat calculation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ABILITY_NAMES: tuple[str, ...] = (
    "strength",
    "dexterity",
    "constitution",
    "intelligence",
    "wisdom",
    "charisma",
)
VALID_ROLES: tuple[str, ...] = ("defend", "manual", "passive")
POINT_BUY_MIN = 8
POINT_BUY_MAX = 15
POINT_BUY_POOL = 27
POINT_BUY_COSTS: dict[int, int] = {
    8: 0,
    9: 1,
    10: 2,
    11: 3,
    12: 4,
    13: 5,
    14: 7,
    15: 9,
}
DEFAULT_ATTRIBUTES: dict[str, int] = {name: 10 for name in ABILITY_NAMES}


def ability_modifier(score: int) -> int:
    """Return the standard D&D ability modifier for a score."""
    return (score - 10) // 2


def validate_point_buy(attributes: dict[str, int]) -> dict[str, int]:
    """Validate a 6-stat D&D point-buy allocation and return normalized ints."""
    normalized: dict[str, int] = {}
    total_cost = 0
    for name in ABILITY_NAMES:
        if name not in attributes:
            raise ValueError(f"Missing ability score: {name}.")
        val = attributes[name]
        if isinstance(val, bool) or not isinstance(val, int):
            raise ValueError(f"Ability '{name}' must be an integer.")
        if val < POINT_BUY_MIN or val > POINT_BUY_MAX:
            raise ValueError(
                f"Ability '{name}' must be between {POINT_BUY_MIN} and {POINT_BUY_MAX}."
            )
        normalized[name] = val
        total_cost += POINT_BUY_COSTS[val]

    if total_cost > POINT_BUY_POOL:
        raise ValueError(
            f"Point-buy total ({total_cost}) exceeds maximum pool ({POINT_BUY_POOL})."
        )
    return normalized


@dataclass(frozen=True, slots=True)
class RaceTemplate:
    """Static race definition loaded from data/races.json."""

    id: str
    name: str
    description: str
    hp_bonus: int = 0
    stamina_bonus: int = 0
    mana_bonus: int = 0


@dataclass(frozen=True, slots=True)
class ClassTemplate:
    """Static class definition loaded from data/classes.json."""

    id: str
    name: str
    description: str
    base_hp: int
    base_stamina: int
    base_mana: int


def load_races(races_file: str | Path) -> dict[str, RaceTemplate]:
    """Load race templates keyed by race ID."""
    raw = json.loads(Path(races_file).read_text(encoding="utf-8"))
    return {
        key: RaceTemplate(
            id=val["id"],
            name=val["name"],
            description=val.get("description", ""),
            hp_bonus=int(val.get("hp_bonus", 0)),
            stamina_bonus=int(val.get("stamina_bonus", 0)),
            mana_bonus=int(val.get("mana_bonus", 0)),
        )
        for key, val in raw.items()
    }


def load_classes(classes_file: str | Path) -> dict[str, ClassTemplate]:
    """Load class templates keyed by class ID."""
    raw = json.loads(Path(classes_file).read_text(encoding="utf-8"))
    return {
        key: ClassTemplate(
            id=val["id"],
            name=val["name"],
            description=val.get("description", ""),
            base_hp=int(val["base_hp"]),
            base_stamina=int(val["base_stamina"]),
            base_mana=int(val["base_mana"]),
        )
        for key, val in raw.items()
    }


def compute_starting_stats(
    race: RaceTemplate,
    char_class: ClassTemplate,
    attributes: dict[str, int] | None = None,
) -> tuple[int, int, int]:
    """Return (max_hp, stamina, mana) with a minimum floor of 1 HP."""
    attrs = attributes or DEFAULT_ATTRIBUTES
    con_mod = ability_modifier(attrs.get("constitution", 10))
    dex_mod = ability_modifier(attrs.get("dexterity", 10))
    int_mod = ability_modifier(attrs.get("intelligence", 10))

    max_hp = max(1, char_class.base_hp + race.hp_bonus + con_mod * 2)
    stamina = max(0, char_class.base_stamina + race.stamina_bonus + dex_mod)
    mana = max(0, char_class.base_mana + race.mana_bonus + int_mod)
    return max_hp, stamina, mana
