"""Command parser translating raw player input into structured actions."""

from __future__ import annotations

from dataclasses import dataclass

DIRECTION_ALIASES: dict[str, str] = {
    "n": "north",
    "north": "north",
    "s": "south",
    "south": "south",
    "e": "east",
    "east": "east",
    "w": "west",
    "west": "west",
}


@dataclass(frozen=True, slots=True)
class ParsedCommand:
    """Normalized representation of a player's text command."""

    verb: str
    target: str | None = None
    raw: str = ""


def parse_command(raw_input: str) -> ParsedCommand:
    """Parse a raw command string into a normalized ParsedCommand."""
    cleaned = raw_input.strip()
    if not cleaned:
        return ParsedCommand(verb="empty", raw=raw_input)

    parts = cleaned.split(maxsplit=1)
    head = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else None

    if head in DIRECTION_ALIASES:
        return ParsedCommand(verb="move", target=DIRECTION_ALIASES[head], raw=cleaned)

    if head == "go" and rest:
        direction = DIRECTION_ALIASES.get(rest.lower())
        if direction:
            return ParsedCommand(verb="move", target=direction, raw=cleaned)

    if head in {"look", "l"}:
        return ParsedCommand(verb="look", target=rest, raw=cleaned)

    if head in {"help", "?", "commands"}:
        return ParsedCommand(verb="help", raw=cleaned)

    if head in {"inventory", "inv", "i"}:
        return ParsedCommand(verb="inventory", raw=cleaned)

    if head in {"stats", "status"}:
        return ParsedCommand(verb="stats", raw=cleaned)

    if head in {"examine", "x", "inspect"}:
        return ParsedCommand(verb="examine", target=rest, raw=cleaned)

    if head in {"take", "get"}:
        return ParsedCommand(verb="take", target=rest, raw=cleaned)

    if head == "drop":
        return ParsedCommand(verb="drop", target=rest, raw=cleaned)

    if head in {"equip", "wield"}:
        return ParsedCommand(verb="equip", target=rest, raw=cleaned)

    if head == "use":
        return ParsedCommand(verb="use", target=rest, raw=cleaned)

    if head in {"talk", "speak"}:
        return ParsedCommand(verb="talk", target=rest, raw=cleaned)

    if head in {"choose", "reply"}:
        return ParsedCommand(verb="choose", target=rest, raw=cleaned)

    if head in {"attack", "hit", "fight"}:
        return ParsedCommand(verb="attack", target=rest, raw=cleaned)

    if head in {"stop", "disengage", "flee", "peace"}:
        return ParsedCommand(verb="stop", raw=cleaned)

    if head in {"role", "stance"}:
        return ParsedCommand(verb="role", target=rest, raw=cleaned)

    if head in {"say", "shout"}:
        return ParsedCommand(verb=head, target=rest, raw=cleaned)

    return ParsedCommand(verb="unknown", target=head, raw=cleaned)
