# Mudder — Technical Specification

## 1. Overview

Mudder is a lightweight, real-time Multi-User Dungeon (MUD) engine written in Python. It uses WebSockets for bidirectional client-server communication, a single SQLite database in WAL mode for persistence, and a browser-based terminal/map client inspired by `/home/hunter/WorkDir/git/rumca-js.github.io/projects/mud`.

## 2. Directory Structure

See [DIRSTRUCT.md](file:///home/hunter/WorkDir/git/mudder/markdown/DIRSTRUCT.md) for the full repository and `data/` layout.

## 3. Core Architecture

- **Authoritative Server:** All game rules, world state, movement validation, combat, and command parsing run on the Python server.
- **Real-Time Transport:** Clients connect over WebSockets. Player commands are sent as messages; room events, chat, combat logs, and state updates are pushed immediately to relevant clients.
- **Game Loop:** A background tick loop processes periodic world events (NPC actions, status effects, item/respawn timers) alongside player-triggered commands.
- **Persistence:** A single SQLite database (`WAL` mode) stores accounts/characters, inventories, and mutable world state, queried through a single-writer coordination pattern to avoid lock contention.
