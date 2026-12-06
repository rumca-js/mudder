"""Item template definitions and loader."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class ItemTemplate:
    """Static item template loaded from data/items/*.json."""

    template_id: str
    name: str
    item_type: str
    description: str = ""
    slot: str | None = None
    properties: dict[str, Any] = field(default_factory=dict)


def load_item_templates(items_dir: str | Path) -> dict[str, ItemTemplate]:
    """Load all item templates from JSON files in items_dir."""
    directory = Path(items_dir)
    templates: dict[str, ItemTemplate] = {}
    if not directory.exists():
        return templates

    for json_file in sorted(directory.glob("*.json")):
        raw = json.loads(json_file.read_text(encoding="utf-8"))
        for key, val in raw.items():
            tpl_id = val.get("template_id", key)
            templates[tpl_id] = ItemTemplate(
                template_id=tpl_id,
                name=val["name"],
                item_type=val["item_type"],
                description=val.get("description", ""),
                slot=val.get("slot"),
                properties=dict(val.get("properties", {})),
            )
    return templates
