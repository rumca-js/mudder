"""NPC dialog, combat, aggro/chase tick behavior, and player death/respawn."""

from __future__ import annotations

import random
import re
from typing import TYPE_CHECKING

from src.engine.character import VALID_ROLES, ability_modifier
from src.engine.items import ItemTemplate
from src.engine.npc import DialogGraph, NpcTemplate
from src.engine.session import (
    CORPSE_LIFETIME_TICKS,
    DIRECTION_DELTAS,
    EventBroadcaster,
    PlayerSession,
)
from src.engine.views import send_room_view
from src.engine.world import World

if TYPE_CHECKING:
    from src.db.connection import Database

_DICE_RE = re.compile(r"^\s*(\d+)d(\d+)\s*([+-]\s*\d+)?\s*$", re.IGNORECASE)


def parse_dice(expr: str | int) -> tuple[int, int, int]:
    """Parse a D&D dice expression (e.g. '1d6', '2d4+1', or 2) into (count, sides, mod)."""
    if isinstance(expr, int):
        return 0, 0, expr
    text = str(expr).strip()
    if text.lstrip("+-").isdigit():
        return 0, 0, int(text)
    match = _DICE_RE.match(text)
    if not match:
        raise ValueError(f"Invalid dice expression: {expr!r}")
    count = int(match.group(1))
    sides = int(match.group(2))
    mod = int(match.group(3).replace(" ", "")) if match.group(3) else 0
    return count, sides, mod


def roll_dice(expr: str | int, *, multiplier: int = 1, bonus: int = 0) -> int:
    """Roll a dice expression (doubling dice on crits via multiplier) and clamp to >= 1."""
    count, sides, mod = parse_dice(expr)
    total = mod + bonus
    if count > 0 and sides > 0:
        total += sum(random.randint(1, sides) for _ in range(count * max(1, multiplier)))
    return max(1, total)


def _resolve_attack_roll(attack_bonus: int, target_ac: int) -> tuple[bool, bool]:
    """Roll 1d20 + attack_bonus vs target_ac. Returns (hit, is_crit)."""
    d20 = random.randint(1, 20)
    if d20 == 1:
        return False, False
    if d20 == 20:
        return True, True
    return (d20 + attack_bonus >= target_ac), False


async def handle_role_command(
    db: Database | None,
    broadcaster: EventBroadcaster,
    session: PlayerSession,
    target: str | None,
) -> None:
    """View or change a player's combat role (manual, defend, passive)."""
    if not target:
        await broadcaster.send_to_player(
            session.player_id,
            {
                "type": "info",
                "text": (
                    f"Current role: {session.role}. "
                    "Options: defend (auto-retaliate), manual (attack on command), passive (never attack)."
                ),
            },
        )
        return

    new_role = target.strip().lower()
    if new_role not in VALID_ROLES:
        await broadcaster.send_to_player(
            session.player_id,
            {
                "type": "error",
                "text": f"Unknown role '{target}'. Choose from: {', '.join(VALID_ROLES)}.",
            },
        )
        return

    session.role = new_role
    if new_role == "passive":
        session.combat_target_id = None

    if db is not None:
        from src.db.characters import update_character_role

        updated = await update_character_role(db, session.player_id, new_role)
        if updated is not None:
            await broadcaster.send_to_player(
                session.player_id,
                {"type": "character", "character": updated.to_dict()},
            )

    await broadcaster.send_to_player(
        session.player_id,
        {"type": "info", "text": f"Combat role set to '{new_role}'."},
    )


async def _send_dialog_node(
    broadcaster: EventBroadcaster,
    session: PlayerSession,
    npc_name: str,
    graph: DialogGraph,
    node_id: str,
) -> None:
    node = graph.nodes[node_id]
    session.active_dialog = (npc_name, graph.id, node_id)
    await broadcaster.send_to_player(
        session.player_id,
        {
            "type": "dialog",
            "npc": npc_name,
            "text": node.text,
            "choices": [c.label for c in node.choices],
        },
    )


async def handle_npc_command(
    world: World,
    db: Database | None,
    broadcaster: EventBroadcaster,
    players: dict[str, PlayerSession],
    npc_templates: dict[str, NpcTemplate],
    dialogs: dict[str, DialogGraph],
    session: PlayerSession,
    verb: str,
    target: str | None,
    item_templates: dict[str, ItemTemplate] | None = None,
) -> None:
    """Handle talk, choose, and attack commands."""
    if db is None:
        await broadcaster.send_to_player(
            session.player_id,
            {"type": "error", "text": "Persistence is not enabled for NPCs."},
        )
        return

    from src.db.items import list_character_items, set_world_flag
    from src.db.npcs import (
        damage_npc,
        list_all_living_npcs,
        update_character_vitals,
    )

    async def _npcs_here() -> list:
        all_npcs = await list_all_living_npcs(db, world_id=world.id)
        if world.tiles and session.x is not None and session.y is not None:
            return [
                n
                for n in all_npcs
                if (n.x == session.x and n.y == session.y)
                or (n.x is None and n.room_id == session.room_id)
            ]
        return [n for n in all_npcs if n.room_id == session.room_id]

    async def _npcs_in_melee() -> list:
        all_npcs = await list_all_living_npcs(db, world_id=world.id)
        return [n for n in all_npcs if _is_in_melee_range(world, session, n)]

    if verb == "talk":
        if not target:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": "Talk to whom?"}
            )
            return
        npcs = await _npcs_here()
        q = target.strip().lower()
        npc = next((n for n in npcs if q in n.name.lower()), None)
        if npc is None:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": f"There is no '{target}' here."}
            )
            return
        tpl = npc_templates.get(npc.template_id)
        if tpl is None or not tpl.dialog_id or tpl.dialog_id not in dialogs:
            await broadcaster.send_to_player(
                session.player_id, {"type": "info", "text": f"{npc.name} has nothing to say."}
            )
            return
        graph = dialogs[tpl.dialog_id]
        await _send_dialog_node(broadcaster, session, npc.name, graph, graph.start_node)
        return

    if verb == "choose":
        if session.active_dialog is None:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": "You are not in a conversation."}
            )
            return
        if not target or not target.strip().isdigit():
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": "Choose a numbered option (e.g. 'choose 1')."}
            )
            return
        npc_name, dialog_id, node_id = session.active_dialog
        graph = dialogs.get(dialog_id)
        node = graph.nodes.get(node_id) if graph else None
        idx = int(target.strip()) - 1
        if graph is None or node is None or idx < 0 or idx >= len(node.choices):
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": "Invalid dialog choice."}
            )
            return

        choice = node.choices[idx]
        flag_key = choice.effects.get("set_flag")
        if isinstance(flag_key, str) and flag_key:
            await set_world_flag(db, flag_key, True)

        if choice.next_node and choice.next_node in graph.nodes:
            await _send_dialog_node(broadcaster, session, npc_name, graph, choice.next_node)
        else:
            session.active_dialog = None
            await broadcaster.send_to_player(
                session.player_id,
                {"type": "info", "text": f"You finish speaking with {npc_name}."},
            )
        return

    if verb == "stop":
        if session.combat_target_id is None:
            await broadcaster.send_to_player(
                session.player_id, {"type": "info", "text": "You are not in combat."}
            )
            return
        session.combat_target_id = None
        await broadcaster.send_to_player(
            session.player_id, {"type": "info", "text": "You stop fighting and disengage."}
        )
        return

    if verb == "attack":
        if session.role == "passive":
            await broadcaster.send_to_player(
                session.player_id,
                {
                    "type": "error",
                    "text": "You are in 'passive' role and will not attack. Use 'role defend' or 'role manual' to fight.",
                },
            )
            return
        if not target:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": "Attack whom?"}
            )
            return
        npcs = await _npcs_in_melee()
        q = target.strip().lower()
        npc = next((n for n in npcs if q in n.name.lower()), None)
        if npc is None:
            await broadcaster.send_to_player(
                session.player_id, {"type": "error", "text": f"There is no '{target}' here."}
            )
            return

        already_fighting = session.combat_target_id == npc.id
        session.combat_target_id = npc.id
        still_alive = await _perform_player_attack(
            world,
            db,
            broadcaster,
            players,
            npc_templates,
            session,
            npc,
            item_templates=item_templates,
        )
        if still_alive and not already_fighting:
            await broadcaster.send_to_player(
                session.player_id,
                {
                    "type": "info",
                    "text": f"You engage {npc.name} in combat! (Type 'stop' to disengage.)",
                },
            )


def _is_in_melee_range(world: World, session: PlayerSession, npc) -> bool:
    """Return True if session is within melee range (<= 1 tile or same room) of npc."""
    if world.tiles and session.x is not None and session.y is not None and npc.x is not None and npc.y is not None:
        return abs(session.x - npc.x) + abs(session.y - npc.y) <= 1
    return npc.room_id == session.room_id


async def _perform_player_attack(
    world: World,
    db: Database,
    broadcaster: EventBroadcaster,
    players: dict[str, PlayerSession],
    npc_templates: dict[str, NpcTemplate],
    session: PlayerSession,
    npc,
    *,
    item_templates: dict[str, ItemTemplate] | None = None,
    npc_cache: dict[str, object] | None = None,
) -> bool:
    """Execute one melee strike from session against npc. Returns True if npc survives."""
    from src.db.characters import get_character_by_id
    from src.db.items import list_character_items
    from src.db.npcs import damage_npc, update_character_vitals

    char = await get_character_by_id(db, session.player_id)
    str_mod = ability_modifier(char.strength) if char is not None else 0
    npc_tpl = npc_templates.get(npc.template_id)
    target_ac = npc_tpl.armor_class if npc_tpl else 10

    hit, is_crit = _resolve_attack_roll(str_mod, target_ac)
    if not hit:
        await broadcaster.broadcast_to_room(
            session.room_id,
            {
                "type": "info",
                "text": f"{session.name} swings at {npc.name} and misses.",
            },
        )
        return True

    inv = await list_character_items(db, session.player_id)
    weapon = next((it for it in inv if it.equipped_slot == "main_hand"), None)
    dmg_expr: str | int = "1"
    if weapon is not None:
        tpl = item_templates.get(weapon.template_id) if item_templates else None
        dmg_expr = tpl.properties.get("damage", "1d6") if tpl else "1d6"

    dmg = roll_dice(dmg_expr, multiplier=2 if is_crit else 1, bonus=str_mod)
    updated_npc = await damage_npc(db, npc.id, dmg)
    if updated_npc is None:
        session.combat_target_id = None
        if npc_cache is not None:
            npc_cache.pop(npc.id, None)
        return False

    if updated_npc.hp <= 0:
        if npc_cache is not None:
            npc_cache.pop(updated_npc.id, None)
        for p in players.values():
            if p.combat_target_id == updated_npc.id:
                p.combat_target_id = None
        tpl = npc_templates.get(updated_npc.template_id)
        xp_gain = tpl.xp_reward if tpl else 10
        updated_char = await update_character_vitals(
            db, session.player_id, xp_delta=xp_gain
        )
        await broadcaster.broadcast_to_room(
            session.room_id,
            {
                "type": "info",
                "text": f"{session.name} defeats {updated_npc.name}! (+{xp_gain} XP)",
            },
        )
        if updated_char is not None:
            await broadcaster.send_to_player(
                session.player_id,
                {"type": "character", "character": updated_char.to_dict()},
            )
        await send_room_view(world, db, broadcaster, players, session)
        return False

    if npc_cache is not None:
        npc_cache[updated_npc.id] = updated_npc

    hit_verb = "critically hits" if is_crit else "hits"
    end_punct = "!" if is_crit else "."
    await broadcaster.broadcast_to_room(
        session.room_id,
        {
            "type": "info",
            "text": f"{session.name} {hit_verb} {updated_npc.name} for {dmg} damage ({updated_npc.hp}/{updated_npc.max_hp} HP){end_punct}",
        },
    )
    return True


def next_step_toward(
    world: World, sx: int, sy: int, tx: int, ty: int
) -> tuple[int, int] | None:
    """Return an adjacent passable tile that reduces Manhattan distance to (tx, ty)."""
    cur_dist = abs(tx - sx) + abs(ty - sy)
    candidates: list[tuple[int, int, int]] = []
    for dx, dy in DIRECTION_DELTAS.values():
        nx, ny = sx + dx, sy + dy
        tile = world.get_tile(nx, ny)
        if tile is None or not tile.passable:
            continue
        new_dist = abs(tx - nx) + abs(ty - ny)
        if new_dist < cur_dist:
            candidates.append((new_dist, nx, ny))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1], candidates[0][2]


async def npc_attack_player(
    world: World,
    db: Database | None,
    broadcaster: EventBroadcaster,
    players: dict[str, PlayerSession],
    npc_name: str,
    dmg_expr: str | int,
    session: PlayerSession,
    *,
    npc_id: str | None = None,
    attack_bonus: int = 0,
) -> None:
    """Apply hostile NPC melee attack (d20 vs player AC) and respawn on death."""
    if db is None:
        return
    from src.db.characters import get_character_by_id
    from src.db.items import drop_all_inventory_and_spawn_corpse
    from src.db.npcs import respawn_character, update_character_vitals

    char = await get_character_by_id(db, session.player_id)
    player_ac = 10 + ability_modifier(char.dexterity) if char is not None else 10
    hit, is_crit = _resolve_attack_roll(attack_bonus, player_ac)
    if not hit:
        await broadcaster.send_to_player(
            session.player_id,
            {"type": "info", "text": f"{npc_name} strikes at you and misses!"},
        )
        if (
            npc_id is not None
            and session.role == "defend"
            and session.combat_target_id is None
        ):
            session.combat_target_id = npc_id
            await broadcaster.send_to_player(
                session.player_id,
                {
                    "type": "info",
                    "text": f"You automatically defend yourself against {npc_name}! (Type 'stop' to disengage.)",
                },
            )
        return

    dmg = roll_dice(dmg_expr, multiplier=2 if is_crit else 1)
    updated_char = await update_character_vitals(
        db, session.player_id, hp_delta=-dmg
    )
    if updated_char is None:
        return
    strike_verb = "critically strikes" if is_crit else "strikes"
    await broadcaster.send_to_player(
        session.player_id,
        {
            "type": "error",
            "text": f"{npc_name} {strike_verb} you for {dmg} damage! (HP {updated_char.hp}/{updated_char.max_hp})",
        },
    )
    if updated_char.hp <= 0:
        death_room = (
            world.room_at(session.x, session.y)
            if world.tiles and session.x is not None and session.y is not None
            else world.get_room(session.room_id)
        )
        await drop_all_inventory_and_spawn_corpse(
            db,
            session.player_id,
            character_name=session.name,
            room_id=death_room.id if death_room else None,
            x=session.x,
            y=session.y,
            ticks_remaining=CORPSE_LIFETIME_TICKS,
            world_id=world.id,
        )
        spawn_room_id, spawn_x, spawn_y = world.spawn_point()
        respawned = await respawn_character(
            db,
            session.player_id,
            room_id=spawn_room_id,
            world_id=world.id,
            x=spawn_x,
            y=spawn_y,
        )
        if respawned is None:
            return
        session.world_id = world.id
        session.room_id = spawn_room_id
        session.x = spawn_x
        session.y = spawn_y
        session.active_dialog = None
        session.combat_target_id = None
        spawn_room = world.get_room(spawn_room_id)
        spawn_label = spawn_room.title if spawn_room else spawn_room_id
        await broadcaster.send_to_player(
            session.player_id,
            {
                "type": "error",
                "sound": "hurt",
                "text": f"You were slain by {npc_name}! You awaken at {spawn_label}.",
            },
        )
        await broadcaster.send_to_player(
            session.player_id,
            {"type": "character", "character": respawned.to_dict()},
        )
        await send_room_view(world, db, broadcaster, players, session)
        return

    await broadcaster.send_to_player(
        session.player_id,
        {"type": "character", "character": updated_char.to_dict()},
    )
    if (
        npc_id is not None
        and session.role == "defend"
        and session.combat_target_id is None
    ):
        session.combat_target_id = npc_id
        await broadcaster.send_to_player(
            session.player_id,
            {
                "type": "info",
                "text": f"You automatically defend yourself against {npc_name}! (Type 'stop' to disengage.)",
            },
        )


async def process_world_tick(
    world: World,
    db: Database | None,
    broadcaster: EventBroadcaster,
    players: dict[str, PlayerSession],
    npc_templates: dict[str, NpcTemplate],
    *,
    item_templates: dict[str, ItemTemplate] | None = None,
    npc_cache: dict[str, object] | None = None,
) -> None:
    """Periodic world tick: expire corpses and run hostile NPC aggro/chase/attacks."""
    if db is None or not players:
        return

    sessions = [s for s in players.values() if s.world_id == world.id]
    if not sessions:
        return

    from src.db.items import tick_corpses
    from src.db.npcs import list_all_living_npcs, update_npc_location

    await tick_corpses(db, world_id=world.id)
    if npc_cache is not None:
        npcs_by_id = npc_cache
    else:
        all_npcs = await list_all_living_npcs(db, world_id=world.id)
        npcs_by_id = {n.id: n for n in all_npcs}

    # 1. Player auto-combat strikes
    for session in sessions:
        if session.combat_target_id is None:
            continue
        target_npc = npcs_by_id.get(session.combat_target_id)
        if target_npc is None or not _is_in_melee_range(world, session, target_npc):
            session.combat_target_id = None
            continue
        await _perform_player_attack(
            world,
            db,
            broadcaster,
            players,
            npc_templates,
            session,
            target_npc,
            item_templates=item_templates,
            npc_cache=npc_cache,
        )

    # 2. NPC aggro, chase, and retaliation
    for npc in list(npcs_by_id.values()):
        tpl = npc_templates.get(npc.template_id)
        dmg_expr = tpl.attack_damage if tpl else 2
        attack_bonus = tpl.attack_bonus if tpl else 0
        aggro_radius = tpl.aggro_radius if tpl else 4

        if npc.aggressiveness != "hostile":
            retaliate_target = next(
                (
                    s
                    for s in sessions
                    if s.combat_target_id == npc.id and _is_in_melee_range(world, s, npc)
                ),
                None,
            )
            if retaliate_target is not None:
                await npc_attack_player(
                    world,
                    db,
                    broadcaster,
                    players,
                    npc.name,
                    dmg_expr,
                    retaliate_target,
                    npc_id=npc.id,
                    attack_bonus=attack_bonus,
                )
            continue

        if world.tiles and npc.x is not None and npc.y is not None:
            grid_players = [
                s for s in sessions if s.x is not None and s.y is not None
            ]
            if not grid_players:
                continue
            target_session = min(
                grid_players,
                key=lambda s: abs(s.x - npc.x) + abs(s.y - npc.y),
            )
            dist = abs(target_session.x - npc.x) + abs(target_session.y - npc.y)
            if dist <= 1:
                await npc_attack_player(
                    world,
                    db,
                    broadcaster,
                    players,
                    npc.name,
                    dmg_expr,
                    target_session,
                    npc_id=npc.id,
                    attack_bonus=attack_bonus,
                )
            elif aggro_radius > 0 and dist <= aggro_radius:
                step = next_step_toward(
                    world, npc.x, npc.y, target_session.x, target_session.y
                )
                if step is not None:
                    nx, ny = step
                    dest_room = world.room_at(nx, ny)
                    moved_npc = await update_npc_location(
                        db,
                        npc.id,
                        room_id=dest_room.id if dest_room else None,
                        x=nx,
                        y=ny,
                    )
                    if npc_cache is not None and moved_npc is not None:
                        npc_cache[moved_npc.id] = moved_npc
                    await broadcaster.send_to_player(
                        target_session.player_id,
                        {
                            "type": "info",
                            "text": f"{npc.name} spots you and rushes closer!",
                        },
                    )
                    await send_room_view(world, db, broadcaster, players, target_session)
        else:
            for session in sessions:
                if session.room_id == npc.room_id:
                    await npc_attack_player(
                        world,
                        db,
                        broadcaster,
                        players,
                        npc.name,
                        dmg_expr,
                        session,
                        npc_id=npc.id,
                        attack_bonus=attack_bonus,
                    )
