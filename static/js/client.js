const statusEl = document.getElementById("conn-status");
const charHudEl = document.getElementById("char-hud");
const hudNameEl = document.getElementById("hud-name");
const hudStatsEl = document.getElementById("hud-stats");
const btnOptions = document.getElementById("btn-options");
const btnDisconnect = document.getElementById("btn-disconnect");

const screenConnect = document.getElementById("screen-connect");
const connectForm = document.getElementById("connect-form");
const serverHostInput = document.getElementById("server-host");
const serverPortInput = document.getElementById("server-port");
const btnConnectOptions = document.getElementById("btn-connect-options");
const connectErrorEl = document.getElementById("connect-error");

const panelOptions = document.getElementById("panel-options");
const optThemeSelect = document.getElementById("opt-theme");
const optMapModeSelect = document.getElementById("opt-map-mode");
const btnOptionsClose = document.getElementById("btn-options-close");

const screenCharacter = document.getElementById("screen-character");
const btnCharBack = document.getElementById("btn-char-back");
const selectForm = document.getElementById("select-form");
const savedCharSelect = document.getElementById("saved-character");
const createForm = document.getElementById("create-form");
const newNameInput = document.getElementById("new-name");
const newRaceSelect = document.getElementById("new-race");
const newClassSelect = document.getElementById("new-class");
const creatorPreviewEl = document.getElementById("creator-preview");
const charErrorEl = document.getElementById("char-error");

const screenWorld = document.getElementById("screen-world");
const mapPanelEl = document.getElementById("map-panel");
const mapModeLabelEl = document.getElementById("map-mode-label");
const mapGridEl = document.getElementById("map-grid");
const roomTitleEl = document.getElementById("room-title");
const roomCoordsEl = document.getElementById("room-coords");
const roomDescEl = document.getElementById("room-desc");
const roomExitsEl = document.getElementById("room-exits");
const roomItemsEl = document.getElementById("room-items");
const roomNpcsEl = document.getElementById("room-npcs");
const roomPlayersEl = document.getElementById("room-players");
const eventLogEl = document.getElementById("event-log");
const commandForm = document.getElementById("command-form");
const commandInput = document.getElementById("command-input");

const history = [];
let historyIndex = -1;
let socket = null;
let activeScreen = "connect";
let racesById = {};
let classesById = {};
let lastMapState = null;

// Default host/port to current origin
serverHostInput.value = window.location.hostname || "localhost";
serverPortInput.value = window.location.port || (window.location.protocol === "https:" ? "443" : "80");

function getServerOrigin() {
  const host = (serverHostInput.value || window.location.hostname || "localhost").trim();
  const port = (serverPortInput.value || "").trim();
  const proto = window.location.protocol === "https:" ? "https:" : "http:";
  return port ? `${proto}//${host}:${port}` : `${proto}//${host}`;
}

function getWsOrigin() {
  const host = (serverHostInput.value || window.location.hostname || "localhost").trim();
  const port = (serverPortInput.value || "").trim();
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return port ? `${proto}//${host}:${port}` : `${proto}//${host}`;
}

function showScreen(name) {
  activeScreen = name;
  screenConnect.classList.toggle("hidden", name !== "connect");
  screenCharacter.classList.toggle("hidden", name !== "character");
  screenWorld.classList.toggle("hidden", name !== "world");
  charHudEl.classList.toggle("hidden", name !== "world");
  btnDisconnect.classList.toggle("hidden", name !== "world");
}

function setStatus(label, connected) {
  statusEl.textContent = label;
  statusEl.className = `status ${connected ? "status--connected" : "status--disconnected"}`;
}

function showError(el, msg) {
  el.textContent = msg;
  el.classList.toggle("hidden", !msg);
}

function loadOptions() {
  const theme = localStorage.getItem("mudder_theme") || "dark-fantasy";
  const mapMode = localStorage.getItem("mudder_map_mode") || "ascii";
  optThemeSelect.value = theme;
  optMapModeSelect.value = mapMode;
  document.body.dataset.theme = theme;
}

optThemeSelect.addEventListener("change", () => {
  const theme = optThemeSelect.value;
  document.body.dataset.theme = theme;
  localStorage.setItem("mudder_theme", theme);
});

optMapModeSelect.addEventListener("change", () => {
  localStorage.setItem("mudder_map_mode", optMapModeSelect.value);
  renderMap(lastMapState);
});

function toggleOptions(show) {
  panelOptions.classList.toggle("hidden", !show);
}

btnOptions.addEventListener("click", () => toggleOptions(panelOptions.classList.contains("hidden")));
btnConnectOptions.addEventListener("click", () => toggleOptions(true));
btnOptionsClose.addEventListener("click", () => toggleOptions(false));

function appendLog(text, kind = "info") {
  const entry = document.createElement("div");
  entry.className = `log-entry log-entry--${kind}`;
  entry.textContent = text;
  eventLogEl.appendChild(entry);
  eventLogEl.scrollTop = eventLogEl.scrollHeight;
}

function updateCharacterHud(char) {
  hudNameEl.textContent = `${char.name} (${char.race} ${char.class}, Lv ${char.level})`;
  hudStatsEl.textContent = `HP ${char.hp}/${char.max_hp} | STA ${char.stamina} | MANA ${char.mana} | XP ${char.xp}`;
}

function getRoomSymbol(room, mode) {
  if (mode === "glyph") {
    if (room.terrain === "wood") return "🍺";
    if (room.terrain === "dirt") return "⛩️";
    if (room.title && room.title.toLowerCase().includes("market")) return "⚖️";
    return "⛲";
  }
  if (room.terrain === "wood") return "+";
  if (room.terrain === "dirt") return "v";
  return "#";
}

function renderMap(mapState) {
  const mode = optMapModeSelect.value || "ascii";
  mapModeLabelEl.textContent = mode;
  mapPanelEl.classList.toggle("hidden", mode === "none");
  if (mode === "none" || !mapState || !mapState.rooms || !mapState.rooms.length) {
    mapGridEl.innerHTML = "";
    return;
  }

  const rooms = mapState.rooms;
  const minX = Math.min(...rooms.map((r) => r.x));
  const maxX = Math.max(...rooms.map((r) => r.x));
  const minY = Math.min(...rooms.map((r) => r.y));
  const maxY = Math.max(...rooms.map((r) => r.y));
  const cols = maxX - minX + 1;

  const byCoord = new Map(rooms.map((r) => [`${r.x},${r.y}`, r]));
  mapGridEl.style.gridTemplateColumns = `repeat(${cols}, 24px)`;
  mapGridEl.innerHTML = "";

  for (let y = minY; y <= maxY; y++) {
    for (let x = minX; x <= maxX; x++) {
      const cell = document.createElement("div");
      const room = byCoord.get(`${x},${y}`);
      const isPlayer = x === mapState.player_x && y === mapState.player_y;

      if (isPlayer) {
        cell.className = "map-cell map-cell--player";
        cell.textContent = mode === "glyph" ? "🧑" : "@";
        cell.title = room ? `${room.title} (You)` : "You";
      } else if (room) {
        cell.className = "map-cell map-cell--room";
        cell.textContent = getRoomSymbol(room, mode);
        cell.title = room.title;
      } else {
        cell.className = "map-cell";
        cell.textContent = "·";
      }
      mapGridEl.appendChild(cell);
    }
  }
}

function updateLocationBanner(event) {
  roomTitleEl.textContent = event.title || event.room_id || "Unknown";
  roomCoordsEl.textContent =
    event.x !== null && event.x !== undefined && event.y !== null && event.y !== undefined
      ? `(${event.x}, ${event.y})`
      : "";
  roomDescEl.textContent = event.description || "";
  roomExitsEl.textContent = event.exits && event.exits.length ? event.exits.join(", ") : "none";
  roomItemsEl.textContent = event.items && event.items.length ? event.items.join(", ") : "none";
  roomNpcsEl.textContent = event.npcs && event.npcs.length ? event.npcs.join(", ") : "none";
  roomPlayersEl.textContent =
    event.players && event.players.length ? event.players.join(", ") : "alone";
  if (event.map) {
    lastMapState = event.map;
    renderMap(lastMapState);
  }
}

function handleServerEvent(event) {
  if (event.type === "character" && event.character) {
    updateCharacterHud(event.character);
    return;
  }

  if (event.type === "room") {
    updateLocationBanner(event);
    const exits = event.exits && event.exits.length ? event.exits.join(", ") : "none";
    appendLog(`[${event.title}] ${event.description} (Exits: ${exits})`, "room");
    return;
  }

  if (event.type === "dialog") {
    appendLog(`${event.npc}: "${event.text}"`, "say");
    if (event.choices && event.choices.length) {
      const opts = event.choices.map((c, idx) => `[${idx + 1}] ${c}`).join("  ");
      appendLog(`Choices (type 'choose <n>'): ${opts}`, "info");
    }
    return;
  }

  if (event.text) {
    appendLog(event.text, event.type || "info");
  }
}

function updateCreatorPreview() {
  const race = racesById[newRaceSelect.value];
  const cls = classesById[newClassSelect.value];
  if (!race || !cls) {
    creatorPreviewEl.textContent = "";
    return;
  }
  const hp = Math.max(1, cls.base_hp + race.hp_bonus);
  const sta = Math.max(0, cls.base_stamina + race.stamina_bonus);
  const mana = Math.max(0, cls.base_mana + race.mana_bonus);
  creatorPreviewEl.textContent = `${race.name} ${cls.name}: HP ${hp} | STA ${sta} | MANA ${mana} — ${cls.description}`;
}

newRaceSelect.addEventListener("change", updateCreatorPreview);
newClassSelect.addEventListener("change", updateCreatorPreview);

function renderSavedCharacters(characters) {
  savedCharSelect.innerHTML = '<option value="">-- Select character --</option>';
  for (const ch of characters) {
    const opt = document.createElement("option");
    opt.value = ch.id;
    opt.textContent = `${ch.name} (${ch.race} ${ch.class}, Lv ${ch.level})`;
    savedCharSelect.appendChild(opt);
  }
}

async function connectToServer() {
  showError(connectErrorEl, "");
  const origin = getServerOrigin();

  try {
    const healthRes = await fetch(`${origin}/health`);
    if (!healthRes.ok) throw new Error("Server health check failed.");

    const [tplRes, charsRes] = await Promise.all([
      fetch(`${origin}/api/templates`),
      fetch(`${origin}/api/characters`),
    ]);
    if (!tplRes.ok || !charsRes.ok) throw new Error("Failed to load character data.");

    const { races, classes } = await tplRes.json();
    racesById = Object.fromEntries(races.map((r) => [r.id, r]));
    classesById = Object.fromEntries(classes.map((c) => [c.id, c]));

    newRaceSelect.innerHTML = "";
    for (const r of races) {
      const opt = document.createElement("option");
      opt.value = r.id;
      opt.textContent = r.name;
      newRaceSelect.appendChild(opt);
    }

    newClassSelect.innerHTML = "";
    for (const c of classes) {
      const opt = document.createElement("option");
      opt.value = c.id;
      opt.textContent = c.name;
      newClassSelect.appendChild(opt);
    }

    const { characters } = await charsRes.json();
    renderSavedCharacters(characters);
    updateCreatorPreview();

    setStatus("Connected (Lobby)", true);
    showScreen("character");
  } catch (err) {
    setStatus("Disconnected", false);
    showError(connectErrorEl, err.message || "Could not connect to server.");
  }
}

function enterWorldWithCharacter(characterId, label) {
  if (socket) {
    socket.close();
    socket = null;
  }

  eventLogEl.innerHTML = "";
  const wsUrl = `${getWsOrigin()}/ws?character_id=${encodeURIComponent(characterId)}`;
  socket = new WebSocket(wsUrl);

  socket.addEventListener("open", () => {
    setStatus("In World", true);
    toggleOptions(false);
    showScreen("world");
    appendLog(`Entered world as ${label}.`, "system");
    commandInput.focus();
  });

  socket.addEventListener("message", (msg) => {
    try {
      handleServerEvent(JSON.parse(msg.data));
    } catch {
      appendLog(msg.data, "info");
    }
  });

  socket.addEventListener("close", () => {
    setStatus("Disconnected", false);
    if (activeScreen === "world") {
      appendLog("Disconnected from server.", "system");
    }
  });

  socket.addEventListener("error", () => {
    appendLog("WebSocket connection error.", "error");
  });
}

connectForm.addEventListener("submit", (e) => {
  e.preventDefault();
  connectToServer();
});

btnCharBack.addEventListener("click", () => {
  setStatus("Disconnected", false);
  showScreen("connect");
});

btnDisconnect.addEventListener("click", () => {
  if (socket) {
    socket.close();
    socket = null;
  }
  setStatus("Disconnected", false);
  showScreen("connect");
});

selectForm.addEventListener("submit", (e) => {
  e.preventDefault();
  showError(charErrorEl, "");
  const charId = savedCharSelect.value;
  if (!charId) {
    showError(charErrorEl, "Select a saved character or create a new one.");
    return;
  }
  const label = savedCharSelect.options[savedCharSelect.selectedIndex].textContent;
  enterWorldWithCharacter(charId, label);
});

createForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  showError(charErrorEl, "");
  const name = newNameInput.value.trim();
  const race = newRaceSelect.value;
  const charClass = newClassSelect.value;
  if (!name) return;

  try {
    const res = await fetch(`${getServerOrigin()}/api/characters`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, race, class: charClass }),
    });
    const data = await res.json();
    if (!res.ok) {
      showError(charErrorEl, data.detail || "Could not create character.");
      return;
    }

    const created = data.character;
    newNameInput.value = "";
    enterWorldWithCharacter(created.id, created.name);
  } catch {
    showError(charErrorEl, "Failed to create character.");
  }
});

function sendCommand(cmd) {
  const trimmed = cmd.trim();
  if (!trimmed) return;

  history.push(trimmed);
  historyIndex = history.length;
  appendLog(`> ${trimmed}`, "command");

  if (!socket || socket.readyState !== WebSocket.OPEN) {
    appendLog("Not connected.", "error");
    return;
  }

  socket.send(JSON.stringify({ command: trimmed }));
}

commandForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const cmd = commandInput.value;
  commandInput.value = "";
  sendCommand(cmd);
});

document.querySelectorAll("[data-cmd]").forEach((btn) => {
  btn.addEventListener("click", () => {
    sendCommand(btn.getAttribute("data-cmd") || "");
    commandInput.focus();
  });
});

commandInput.addEventListener("keydown", (e) => {
  if (e.key === "ArrowUp") {
    if (history.length === 0) return;
    e.preventDefault();
    historyIndex = Math.max(0, historyIndex - 1);
    commandInput.value = history[historyIndex];
  } else if (e.key === "ArrowDown") {
    if (history.length === 0) return;
    e.preventDefault();
    historyIndex = Math.min(history.length, historyIndex + 1);
    commandInput.value = historyIndex < history.length ? history[historyIndex] : "";
  }
});

loadOptions();
showScreen("connect");
