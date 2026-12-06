const statusEl = document.getElementById("conn-status");
const hudNameEl = document.getElementById("hud-name");
const hudStatsEl = document.getElementById("hud-stats");
const selectForm = document.getElementById("select-form");
const savedCharSelect = document.getElementById("saved-character");
const createForm = document.getElementById("create-form");
const newNameInput = document.getElementById("new-name");
const newRaceSelect = document.getElementById("new-race");
const newClassSelect = document.getElementById("new-class");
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

function setStatus(connected) {
  statusEl.textContent = connected ? "Connected" : "Disconnected";
  statusEl.className = `status ${connected ? "status--connected" : "status--disconnected"}`;
}

function appendLog(text, kind = "info") {
  const entry = document.createElement("div");
  entry.className = `log-entry log-entry--${kind}`;
  entry.textContent = text;
  eventLogEl.appendChild(entry);
  eventLogEl.scrollTop = eventLogEl.scrollHeight;
}

function updateCharacterHud(char) {
  hudNameEl.textContent = `${char.name} (${char.race} ${char.class}, Lv ${char.level})`;
  hudStatsEl.textContent = `HP ${char.hp}/${char.max_hp} | STA ${char.stamina} | MANA ${char.mana}`;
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

function connectWithCharacterId(characterId, label) {
  if (socket) {
    socket.close();
    socket = null;
  }

  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const wsUrl = `${protocol}//${window.location.host}/ws?character_id=${encodeURIComponent(characterId)}`;

  socket = new WebSocket(wsUrl);

  socket.addEventListener("open", () => {
    setStatus(true);
    appendLog(`Connected as ${label}.`, "system");
    commandInput.focus();
  });

  socket.addEventListener("message", (msg) => {
    try {
      const event = JSON.parse(msg.data);
      handleServerEvent(event);
    } catch {
      appendLog(msg.data, "info");
    }
  });

  socket.addEventListener("close", () => {
    setStatus(false);
    appendLog("Disconnected from server.", "system");
  });

  socket.addEventListener("error", () => {
    appendLog("WebSocket connection error.", "error");
  });
}

async function loadTemplatesAndCharacters() {
  try {
    const [tplRes, charsRes] = await Promise.all([
      fetch("/api/templates"),
      fetch("/api/characters"),
    ]);

    if (tplRes.ok) {
      const { races, classes } = await tplRes.json();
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
    }

    if (charsRes.ok) {
      const { characters } = await charsRes.json();
      renderSavedCharacters(characters);
    }
  } catch {
    appendLog("Failed to load character templates from server.", "error");
  }
}

function renderSavedCharacters(characters) {
  savedCharSelect.innerHTML = '<option value="">-- Select character --</option>';
  for (const ch of characters) {
    const opt = document.createElement("option");
    opt.value = ch.id;
    opt.textContent = `${ch.name} (${ch.race} ${ch.class})`;
    savedCharSelect.appendChild(opt);
  }
}

selectForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const charId = savedCharSelect.value;
  if (!charId) {
    appendLog("Choose a saved character first.", "error");
    return;
  }
  const label = savedCharSelect.options[savedCharSelect.selectedIndex].textContent;
  connectWithCharacterId(charId, label);
});

createForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = newNameInput.value.trim();
  const race = newRaceSelect.value;
  const charClass = newClassSelect.value;
  if (!name) return;

  try {
    const res = await fetch("/api/characters", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, race, class: charClass }),
    });
    const data = await res.json();
    if (!res.ok) {
      appendLog(data.detail || "Could not create character.", "error");
      return;
    }

    const created = data.character;
    newNameInput.value = "";
    const charsRes = await fetch("/api/characters");
    if (charsRes.ok) {
      const listData = await charsRes.json();
      renderSavedCharacters(listData.characters);
      savedCharSelect.value = created.id;
    }
    connectWithCharacterId(created.id, created.name);
  } catch {
    appendLog("Failed to create character.", "error");
  }
});

commandForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const cmd = commandInput.value.trim();
  if (!cmd) return;

  history.push(cmd);
  historyIndex = history.length;
  commandInput.value = "";

  appendLog(`> ${cmd}`, "command");

  if (!socket || socket.readyState !== WebSocket.OPEN) {
    appendLog("Not connected. Select or create a character first.", "error");
    return;
  }

  socket.send(JSON.stringify({ command: cmd }));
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

loadTemplatesAndCharacters();
