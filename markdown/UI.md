# UI Overview

Inspired by `/home/hunter/WorkDir/git/rumca-js.github.io/projects/mud/markdown/UI.md`, adapted for a live WebSocket-connected multiplayer client.

## Planned Screens

- **Connect / Login Screen:** Server connection status, character selection or creation, and client options.
- **Options:** UI theme (e.g., dark fantasy, retro amber), map display mode (`ascii`, `glyph`, `svg`, `none`), audio toggle, and optional on-screen mobile controls.
- **Main Game Screen:** Primary play view containing the HUD, optional map viewport, room/cell banner, command input, and narrative event log.

## Main Game Elements

- **Top HUD:** Character name, HP, Stamina, Mana, current location, and quick buttons (Stats, Inventory, Commands Help, Options).
- **Map Panel (Optional):** Viewport centered on the player rendering nearby tiles, walls, items, NPCs, and other players.
- **Location Banner:** Current room/cell title, description, exits, visible objects, ground items, and nearby characters/players.
- **Command Input & Suggestions:** Terminal-style text prompt with command history (`ArrowUp` / `ArrowDown`) and contextual suggestions for nearby targets/items.
- **Event Log:** Auto-scrolling narrative output showing command results, room broadcasts (other players entering/speaking/acting), and combat updates.
