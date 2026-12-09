"""NPC templates and dialog graph definitions."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class NpcTemplate:
    """Static NPC definition loaded from data/characters/*.json."""

    template_id: str
    name: str
    max_hp: int
    aggressiveness: str = "neutral"
    aggro_radius: int = 0
    dialog_id: str | None = None
    attack_damage: str | int = 2
    armor_class: int = 10
    attack_bonus: int = 0
    xp_reward: int = 10
    description: str = ""


@dataclass(frozen=True, slots=True)
class DialogChoice:
    """A single selectable player response inside a dialog node."""

    label: str
    next_node: str | None = None
    effects: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class DialogNode:
    """A node in an NPC dialog graph."""

    id: str
    text: str
    choices: list[DialogChoice] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class DialogGraph:
    """A complete NPC conversation tree."""

    id: str
    start_node: str
    nodes: dict[str, DialogNode] = field(default_factory=dict)


def load_npc_templates(characters_dir: str | Path) -> dict[str, NpcTemplate]:
    """Load all NPC templates from JSON files in characters_dir."""
    directory = Path(characters_dir)
    templates: dict[str, NpcTemplate] = {}
    if not directory.exists():
        return templates

    for json_file in sorted(directory.glob("*.json")):
        raw = json.loads(json_file.read_text(encoding="utf-8"))
        for key, val in raw.items():
            tpl_id = val.get("template_id", key)
            aggressiveness = val.get("aggressiveness", "neutral")
            default_aggro = 4 if aggressiveness == "hostile" else 0
            templates[tpl_id] = NpcTemplate(
                template_id=tpl_id,
                name=val["name"],
                max_hp=int(val["max_hp"]),
                aggressiveness=aggressiveness,
                aggro_radius=int(val.get("aggro_radius", default_aggro)),
                dialog_id=val.get("dialog_id"),
                attack_damage=val.get("attack_damage", 2),
                armor_class=int(val.get("armor_class", 10)),
                attack_bonus=int(val.get("attack_bonus", 0)),
                xp_reward=int(val.get("xp_reward", 10)),
                description=val.get("description", ""),
            )
    return templates


def load_dialogs(dialogs_dir: str | Path) -> dict[str, DialogGraph]:
    """Load all dialog graphs from JSON files in dialogs_dir."""
    directory = Path(dialogs_dir)
    dialogs: dict[str, DialogGraph] = {}
    if not directory.exists():
        return dialogs

    for json_file in sorted(directory.glob("*.json")):
        raw = json.loads(json_file.read_text(encoding="utf-8"))
        for key, val in raw.items():
            dialog_id = val.get("id", key)
            nodes: dict[str, DialogNode] = {}
            for node_id, raw_node in val.get("nodes", {}).items():
                choices = [
                    DialogChoice(
                        label=c["label"],
                        next_node=c.get("next_node"),
                        effects=dict(c.get("effects", {})),
                    )
                    for c in raw_node.get("choices", [])
                ]
                nodes[node_id] = DialogNode(
                    id=node_id,
                    text=raw_node["text"],
                    choices=choices,
                )
            dialogs[dialog_id] = DialogGraph(
                id=dialog_id,
                start_node=val["start_node"],
                nodes=nodes,
            )
    return dialogs
