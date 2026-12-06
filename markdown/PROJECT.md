Introduction

This project is a modern, lightweight, and extensible text-based adventure engine (MUD — Multi-User Dungeon) designed for clean architecture, fast network communication, and an immersive text-driven gaming experience. It brings classic text-based roleplaying mechanics into a clean, modern codebase that is easy to host, modify, and extend.
Core Design Principles

 - Simplicity and Modularity:
    The architecture decouples the game engine core (rules, world state, entity management) from the networking layer (client connections, protocol handlers). This makes it easy to write unit tests or swap out transport layers without breaking game logic.

 - Data-Driven World Design:
    Rooms, items, non-player characters (NPCs), and commands are defined using structured configuration files or clean code abstractions rather than hardcoded scripts. This allows world builders to design maps and expand gameplay content quickly.

 - Responsive Concurrency:
    Built to handle multiple concurrent players smoothly, ensuring real-time text broadcasting (such as player movements, chat messages, and combat updates) happens instantly without lag or race conditions.

 - Extensible Command Parser:
    A robust natural language/command parser that translates raw player strings (e.g., look north, get sword, say hello) into discrete game actions with helpful error handling and feedback loops.

# Architecture Overview

    - Core Engine: Manages the game loop, tick rates, global state, and entity component systems.

    - World State Management: Keeps track of connected players, room layouts, item inventories, and mob behaviors.

    - Network / Transport Layer: Listens for incoming socket connections, handles authentication, and manages session state safely.

    - Scripting / Logic Hooks: Allows custom event triggers (e.g., entering a specific room triggers a trap or a special dialogue).

# Future Roadmap

   - Implementing persistent character storage (database integration).

   - Enhancing combat mechanics with status effects and turn/tick-based cooldowns.

   - Adding a web-based client viewer for easier browser accessibility.
