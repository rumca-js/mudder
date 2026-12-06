# UI Overview

Inspired by `/home/hunter/WorkDir/git/rumca-js.github.io/projects/mud/markdown/UI.md`, adapted for a live WebSocket-connected multiplayer client.

## Screens (3-View Flow)

1. **Connect Screen (`#screen-connect`):**
   - Server `Host` and `Port` inputs (defaulting to the current origin), **Connect** button, and **Options** button.
   - Verifies `/health` and loads `/api/templates` + `/api/characters` before transitioning to the Character screen.
2. **Character Select & Creator Screen (`#screen-character`):**
   - Saved character selector (**Enter World**) and new character creator (`Name`, `Race`, `Class`, `Role` (`manual`, `defend`, `passive`), D&D 27-point buy Ability Scores (`STR`, `DEX`, `CON`, `INT`, `WIS`, `CHA`) with live `HP`/`Stamina`/`Mana` preview, **Create & Enter World**).
   - **Back** button returns to the Connect screen.
3. **World View (`#screen-world`):**
   - Primary play view opened once a WebSocket connection (`/ws?character_id=...`) is established.

## Options Panel (`#panel-options`)

- Accessible from both the Connect screen and the World View top bar.
- **UI Theme:** `dark-fantasy`, `retro-amber` (persisted in `localStorage`).
- **Map Mode:** `ascii`, `glyph`, `none` (persisted in `localStorage`).
- **Sound:** `on`, `off` (persisted in `localStorage`; zero-asset Web Audio API synthesizer in `static/js/audio.js`).

## World View Elements

- **Top HUD:** Connection status badge, character name/race/class/level, `HP` (green when `>90%`, red when `<10%`), `Stamina`, `Mana`, `XP`, **Options** button, and **Disconnect** button.
- **Location Banner (`#location-banner`):** Current room title, `(x, y)` coordinates, description, exits, ground items, NPCs, and nearby players.
- **Map Panel (`#map-panel`):** Centered `11x9` 2D tile-grid viewport over the `16x12` world map (with out-of-bounds tiles rendered black), supporting `ascii` (`@` player, `*` item, `N` NPC, `#`, `,`, `=`, `.`, `~`, `T`, `+`, `h`, `W`, `>`) and `glyph` modes.
- **Event Log (`#event-log`):** Auto-scrolling narrative output for room descriptions, dialogs (`choose <n>`), `say`/`shout`, combat, and system messages.
- **Quick Bar & Command Input (`#command-form`):** Quick action buttons (`Look`, `Stats`, `Inventory`, `Help`) and terminal prompt with command history (`ArrowUp` / `ArrowDown`).
