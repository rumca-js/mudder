import { AudioEngine } from "./audio.js";

const audio = new AudioEngine();

const statusEl = document.getElementById("conn-status");
const charHudEl = document.getElementById("char-hud");
const hudNameEl = document.getElementById("hud-name");
const hudStatsEl = document.getElementById("hud-stats");
const hudHpEl = document.getElementById("hud-hp");
const hudRestEl = document.getElementById("hud-rest");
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
const optAudioSelect = document.getElementById("opt-audio");
const btnOptionsClose = document.getElementById("btn-options-close");

const screenCharacter = document.getElementById("screen-character");
const btnCharBack = document.getElementById("btn-char-back");
const selectForm = document.getElementById("select-form");
const savedCharSelect = document.getElementById("saved-character");
const createForm = document.getElementById("create-form");
const newNameInput = document.getElementById("new-name");
const newRaceSelect = document.getElementById("new-race");
const newClassSelect = document.getElementById("new-class");
const newRoleSelect = document.getElementById("new-role");
const creatorPreviewEl = document.getElementById("creator-preview");
const attrPointsEl = document.getElementById("attr-points");
const attrGridEl = document.getElementById("attr-grid");
const btnAttrReset = document.getElementById("btn-attr-reset");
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
let lastPlayerCoords = null;

const DEFAULT_POINT_BUY = {
  pool: 27,
  min: 8,
  max: 15,
  costs: { 8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9 },
  abilities: ["strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"],
};
const ABILITY_LABELS = {
  strength: "STR",
  dexterity: "DEX",
  constitution: "CON",
  intelligence: "INT",
  wisdom: "WIS",
  charisma: "CHA",
};
let pointBuyConfig = { ...DEFAULT_POINT_BUY };
let creatorAttrs = Object.fromEntries(DEFAULT_POINT_BUY.abilities.map((a) => [a, DEFAULT_POINT_BUY.min]));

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
  const sound = localStorage.getItem("mudder_audio") || "on";
  optThemeSelect.value = theme;
  optMapModeSelect.value = mapMode;
  optAudioSelect.value = sound;
  document.body.dataset.theme = theme;
  audio.setEnabled(sound === "on");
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

optAudioSelect.addEventListener("change", () => {
  const sound = optAudioSelect.value;
  localStorage.setItem("mudder_audio", sound);
  audio.setEnabled(sound === "on");
  if (sound === "on") audio.play("ui");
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
  const hpRatio = char.max_hp > 0 ? char.hp / char.max_hp : 0;
  hudHpEl.textContent = `HP ${char.hp}/${char.max_hp}`;
  hudHpEl.classList.toggle("hud-hp--high", hpRatio > 0.9);
  hudHpEl.classList.toggle("hud-hp--low", hpRatio < 0.1);
  hudRestEl.textContent = ` | STA ${char.stamina} | MANA ${char.mana} | XP ${char.xp}`;
}

const TERRAIN_GLYPHS = {
  grass: "·",
  floor: "▫",
  road: "═",
  wall: "🧱",
  water: "🌊",
  tree: "🌲",
  door: "🚪",
  chair: "🪑",
  wardrobe: "🗄",
  portal: "🌀",
};

const VIEWPORT_W = 11;
const VIEWPORT_H = 9;

function renderMap(mapState) {
  const mode = optMapModeSelect.value || "ascii";
  mapModeLabelEl.textContent = mode;
  mapPanelEl.classList.toggle("hidden", mode === "none");
  if (mode === "none" || !mapState || !mapState.tiles || !mapState.tiles.length) {
    mapGridEl.innerHTML = "";
    return;
  }

  const px = mapState.player_x ?? 0;
  const py = mapState.player_y ?? 0;
  const halfW = Math.floor(VIEWPORT_W / 2);
  const halfH = Math.floor(VIEWPORT_H / 2);
  const startX = px - halfW;
  const startY = py - halfH;

  const byCoord = new Map(mapState.tiles.map((t) => [`${t.x},${t.y}`, t]));
  mapGridEl.style.gridTemplateColumns = `repeat(${VIEWPORT_W}, 20px)`;
  mapGridEl.innerHTML = "";

  for (let dy = 0; dy < VIEWPORT_H; dy++) {
    const y = startY + dy;
    for (let dx = 0; dx < VIEWPORT_W; dx++) {
      const x = startX + dx;
      const cell = document.createElement("div");
      const tile = byCoord.get(`${x},${y}`);

      if (!tile) {
        cell.className = "map-cell map-cell--void";
        cell.textContent = " ";
        cell.title = `Outside world (${x}, ${y})`;
        mapGridEl.appendChild(cell);
        continue;
      }

      const isPlayer = x === px && y === py;
      if (isPlayer) {
        cell.className = "map-cell map-cell--player";
        cell.textContent = mode === "glyph" ? "🧙" : "@";
        cell.title = `You (${x}, ${y})`;
      } else if (tile.npc) {
        const aggrCls = tile.npc_aggr === "hostile" ? "map-cell--hostile" : "map-cell--friendly";
        cell.className = `map-cell ${aggrCls}`;
        cell.textContent = mode === "glyph" ? (tile.npc_aggr === "hostile" ? "👺" : "🧑") : "N";
        cell.title = `${tile.npc} (${x}, ${y})`;
      } else if (tile.has_item) {
        cell.className = "map-cell map-cell--item";
        cell.textContent = mode === "glyph" ? "✨" : "*";
        cell.title = `Item(s) (${x}, ${y})`;
      } else {
        cell.className = `map-cell map-cell--${tile.terrain}`;
        cell.textContent = mode === "glyph" ? (TERRAIN_GLYPHS[tile.terrain] || "·") : tile.symbol;
        cell.title = `${tile.terrain} (${x}, ${y})`;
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

function playEventSound(event) {
  if (event.sound) {
    audio.play(event.sound);
    return;
  }
  if (event.type === "dialog") {
    audio.play("dialog");
  } else if (event.type === "say") {
    audio.play("say");
  } else if (event.type === "shout") {
    audio.play("shout");
  } else if (event.type === "error") {
    const txt = (event.text || "").toLowerCase();
    audio.play(txt.includes("strikes you") || txt.includes("damage") ? "hurt" : "error");
  } else if (event.type === "info" && event.text) {
    const txt = event.text.toLowerCase();
    if (txt.includes("pick up")) audio.play("pickup");
    else if (txt.includes("drink")) audio.play("potion");
    else if (txt.includes("hits ")) audio.play("hit");
  }
}

function handleServerEvent(event) {
  if (event.type === "character" && event.character) {
    updateCharacterHud(event.character);
    return;
  }

  if (event.type === "room") {
    const moved =
      lastPlayerCoords !== null &&
      event.x !== undefined &&
      event.y !== undefined &&
      (lastPlayerCoords.x !== event.x || lastPlayerCoords.y !== event.y);
    if (event.x !== undefined && event.y !== undefined) {
      lastPlayerCoords = { x: event.x, y: event.y };
    }
    if (moved) {
      audio.play("step");
    }
    updateLocationBanner(event);
    const exits = event.exits && event.exits.length ? event.exits.join(", ") : "none";
    appendLog(`[${event.title}] ${event.description} (Exits: ${exits})`, "room");
    return;
  }

  playEventSound(event);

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

function abilityModifier(score) {
  return Math.floor((score - 10) / 2);
}

function formatMod(mod) {
  return mod >= 0 ? `+${mod}` : `${mod}`;
}

function getSpentPoints() {
  return pointBuyConfig.abilities.reduce((sum, name) => {
    const score = creatorAttrs[name] ?? pointBuyConfig.min;
    const cost = pointBuyConfig.costs[score] ?? pointBuyConfig.costs[String(score)] ?? 0;
    return sum + cost;
  }, 0);
}

function resetCreatorAttributes() {
  creatorAttrs = Object.fromEntries(pointBuyConfig.abilities.map((a) => [a, pointBuyConfig.min]));
  renderAttributeGrid();
  updateCreatorPreview();
}

function renderAttributeGrid() {
  const spent = getSpentPoints();
  const remaining = pointBuyConfig.pool - spent;
  attrPointsEl.textContent = `Points remaining: ${remaining} / ${pointBuyConfig.pool}`;
  attrGridEl.innerHTML = "";

  for (const name of pointBuyConfig.abilities) {
    const score = creatorAttrs[name] ?? pointBuyConfig.min;
    const currentCost = pointBuyConfig.costs[score] ?? pointBuyConfig.costs[String(score)] ?? 0;
    const nextCost = pointBuyConfig.costs[score + 1] ?? pointBuyConfig.costs[String(score + 1)];
    const canDec = score > pointBuyConfig.min;
    const canInc = score < pointBuyConfig.max && nextCost !== undefined && nextCost - currentCost <= remaining;

    const row = document.createElement("div");
    row.className = "attr-row";

    const label = document.createElement("span");
    label.className = "attr-label";
    label.textContent = ABILITY_LABELS[name] || name.slice(0, 3).toUpperCase();
    label.title = name;

    const controls = document.createElement("div");
    controls.className = "attr-controls";

    const decBtn = document.createElement("button");
    decBtn.type = "button";
    decBtn.className = "attr-btn";
    decBtn.textContent = "-";
    decBtn.disabled = !canDec;
    decBtn.addEventListener("click", () => {
      if (creatorAttrs[name] > pointBuyConfig.min) {
        creatorAttrs[name] -= 1;
        renderAttributeGrid();
        updateCreatorPreview();
      }
    });

    const scoreEl = document.createElement("span");
    scoreEl.className = "attr-score";
    scoreEl.textContent = String(score);

    const incBtn = document.createElement("button");
    incBtn.type = "button";
    incBtn.className = "attr-btn";
    incBtn.textContent = "+";
    incBtn.disabled = !canInc;
    incBtn.addEventListener("click", () => {
      const rem = pointBuyConfig.pool - getSpentPoints();
      const cur = creatorAttrs[name];
      const curC = pointBuyConfig.costs[cur] ?? pointBuyConfig.costs[String(cur)] ?? 0;
      const nxtC = pointBuyConfig.costs[cur + 1] ?? pointBuyConfig.costs[String(cur + 1)];
      if (cur < pointBuyConfig.max && nxtC !== undefined && nxtC - curC <= rem) {
        creatorAttrs[name] += 1;
        renderAttributeGrid();
        updateCreatorPreview();
      }
    });

    const modEl = document.createElement("span");
    modEl.className = "attr-mod";
    modEl.textContent = `(${formatMod(abilityModifier(score))})`;

    controls.append(decBtn, scoreEl, incBtn, modEl);
    row.append(label, controls);
    attrGridEl.appendChild(row);
  }
}

btnAttrReset.addEventListener("click", resetCreatorAttributes);

function updateCreatorPreview() {
  const race = racesById[newRaceSelect.value];
  const cls = classesById[newClassSelect.value];
  if (!race || !cls) {
    creatorPreviewEl.textContent = "";
    return;
  }
  const conMod = abilityModifier(creatorAttrs.constitution ?? 10);
  const dexMod = abilityModifier(creatorAttrs.dexterity ?? 10);
  const intMod = abilityModifier(creatorAttrs.intelligence ?? 10);
  const hp = Math.max(1, cls.base_hp + race.hp_bonus + conMod * 2);
  const sta = Math.max(0, cls.base_stamina + race.stamina_bonus + dexMod);
  const mana = Math.max(0, cls.base_mana + race.mana_bonus + intMod);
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

    const { races, classes, point_buy: pointBuy } = await tplRes.json();
    racesById = Object.fromEntries(races.map((r) => [r.id, r]));
    classesById = Object.fromEntries(classes.map((c) => [c.id, c]));
    if (pointBuy) {
      pointBuyConfig = pointBuy;
    }
    resetCreatorAttributes();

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

    if (newRoleSelect) {
      newRoleSelect.value = "defend";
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
  lastPlayerCoords = null;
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
  const role = newRoleSelect ? newRoleSelect.value : "defend";
  if (!name) return;

  try {
    const res = await fetch(`${getServerOrigin()}/api/characters`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, race, class: charClass, role, attributes: creatorAttrs }),
    });
    const data = await res.json();
    if (!res.ok) {
      showError(charErrorEl, data.detail || "Could not create character.");
      return;
    }

    const created = data.character;
    newNameInput.value = "";
    if (newRoleSelect) {
      newRoleSelect.value = "defend";
    }
    resetCreatorAttributes();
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
