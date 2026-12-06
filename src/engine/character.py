"""Character templates (races, classes) and stat calculation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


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
    race: RaceTemplate, char_class: ClassTemplate
) -> tuple[int, int, int]:
    """Return (max_hp, stamina, mana) with a minimum floor of 1 HP."""
    max_hp = max(1, char_class.base_hp + race.hp_bonus)
    stamina = max(0, char_class.base_stamina + race.stamina_bonus)
    mana = max(0, char_class.base_mana + race.mana_bonus)
    return max_hp, stamina, mana
