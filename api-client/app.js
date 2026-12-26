(() => {
  "use strict";

  const API_BASE = "/api/game";
  const MAX_LOGS = 400;
  const STATUS_INTERVAL_MS = 4000;
  const WORLD_REFRESH_MS = 5000;
  const TALK_RADIUS = 4096;
  const MOVE_KEYS = new Set([
    "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
    "w", "a", "s", "d", "W", "A", "S", "D",
  ]);

  const state = {
    status: null,
    maps: [],
    mapArea: null,
    world: { catalog: [], npcs: [], pending_respawns: [] },
    catalogSkills: [],
    accounts: [],
    account: null,
    characters: [],
    character: null,
    profile: null,
    position: { x: 0, y: 0, z: 0 },
    speed: 524288,
    targetSerial: null,
    combatSerial: null,
    walk: null,
    playerHp: { life: 100, lifeMax: 100 },
    view: { minX: 0, maxX: 0, minZ: 0, maxZ: 0, scale: 1, ox: 0, oy: 0 },
    logs: [],
    connected: null,
    combatLines: [],
    refreshingWorld: false,
    initializing: true,
    modalOpen: false,
    modalToken: 0,
    lastAutoNpc: null,
    profileSnapshot: null,
    autoAttack: {
      enabled: false,
      timer: null,
      intervalMs: 800,
      inFlight: false,
    },
    preview: {
      serial: null,
      trail: [],
      events: [],
      lines: [],
      lastSeq: 0,
      filter: "player",
      loading: false,
      lastUpdate: null,
    },
  };

  function el(id) {
    return document.getElementById(id);
  }

  function enc(value) {
    return encodeURIComponent(String(value));
  }

  function fmt(value) {
    const n = Number(value);
    if (!Number.isFinite(n)) return "0";
    return Math.round(n).toLocaleString("pt-BR");
  }

  function fmtTime(seconds) {
    if (!Number.isFinite(seconds) || seconds <= 0) return "0s";
    const total = Math.round(seconds);
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    const parts = [];
    if (hours) parts.push(`${hours}h`);
    if (minutes) parts.push(`${minutes}min`);
    if (secs || !parts.length) parts.push(`${secs}s`);
    return parts.join(" ");
  }

  function escapeText(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[ch]));
  }

  function log(message, kind = "info") {
    const stamp = new Date().toLocaleTimeString("pt-BR");
    const prefix = kind === "error" ? "ERRO" : kind === "warn" ? "AVISO" : "INFO";
    state.logs.push(`[${stamp}] ${prefix} ${message}`);
    if (state.logs.length > MAX_LOGS) {
      state.logs.splice(0, state.logs.length - MAX_LOGS);
    }
    el("logBox").textContent = state.logs.join("\n");
    el("logBox").scrollTop = el("logBox").scrollHeight;
  }

  function combatLog(message) {
    const stamp = new Date().toLocaleTimeString("pt-BR");
    state.combatLines.push(`[${stamp}] ${message}`);
    if (state.combatLines.length > 120) {
      state.combatLines.splice(0, state.combatLines.length - 120);
    }
    el("combatLog").textContent = state.combatLines.join("\n");
    el("combatLog").scrollTop = el("combatLog").scrollHeight;
  }

  function setBusy(button, busy) {
    if (!button) return;
    button.disabled = Boolean(busy);
  }

  function fillSelect(select, items, labelFn, valueFn, placeholder) {
    const previous = select.value;
    select.innerHTML = "";
    if (!items.length && placeholder) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = placeholder;
      select.appendChild(option);
      return;
    }
    for (const item of items) {
      const option = document.createElement("option");
      option.value = String(valueFn(item));
      option.textContent = labelFn(item);
      select.appendChild(option);
    }
    if (previous && Array.from(select.options).some((opt) => opt.value === previous)) {
      select.value = previous;
    }
  }

  async function api(method, path, body) {
    const options = { method, headers: {} };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(API_BASE + path, options);
    } catch (error) {
      throw new Error(`falha de rede: ${error.message}`);
    }
    let data = null;
    const text = await response.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (error) {
        throw new Error(`resposta inválida (${response.status})`);
      }
    }
    if (!response.ok || (data && data.ok === false)) {
      const message = (data && data.error) || `HTTP ${response.status}`;
      throw new Error(message);
    }
    return data || { ok: true };
  }

  // -- status -----------------------------------------------------------

  async function refreshStatus() {
    try {
      const data = await api("GET", "/status");
      state.status = data;
      if (state.connected !== true) {
        state.connected = true;
        log(`Conectado à API: jogo na porta ${data.port}, API ${data.api_port ?? "?"}`);
      }
      const badge = el("connBadge");
      badge.textContent = "Online";
      badge.className = "badge online";
      el("statusText").textContent =
        `porta ${data.port} · ${data.players} jogadores · ` +
        `${data.npcs} entidades (${data.monsters} monstros) · ` +
        `catálogo ${data.catalog} · áreas ${(data.areas || []).join(",") || "-"}`;
    } catch (error) {
      if (state.connected !== false) {
        state.connected = false;
        log(`API indisponível: ${error.message}`, "error");
      }
      const badge = el("connBadge");
      badge.textContent = "Offline";
      badge.className = "badge offline";
      el("statusText").textContent = error.message;
    }
  }

  // -- maps / world -----------------------------------------------------

  function currentMap() {
    return state.maps.find((item) => Number(item.area) === Number(state.mapArea)) || null;
  }

  function entitiesOnMap(area = state.mapArea) {
    return state.world.npcs.filter((npc) => Number(npc.area) === Number(area));
  }

  async function loadMaps() {
    const data = await api("GET", "/world/maps");
    state.maps = data.maps || [];
    fillSelect(
      el("mapSelect"),
      state.maps,
      (item) =>
        `${item.name} — área ${item.area} · ` +
        `${item.live_npcs} NPCs/${item.live_monsters} monstros ao vivo · ` +
        `${item.catalog_npcs} NPCs/${item.catalog_monsters} no catálogo`,
      (item) => String(item.area),
    );
    if (
      state.mapArea === null ||
      !state.maps.some((item) => Number(item.area) === Number(state.mapArea))
    ) {
      const preferred =
        state.maps.find((item) => item.live_npcs + item.live_monsters > 0) ||
        state.maps.find(
          (item) => item.catalog_npcs + item.catalog_monsters > 0,
        ) ||
        state.maps[0] ||
        null;
      state.mapArea = preferred ? Number(preferred.area) : null;
    }
    if (state.mapArea !== null) {
      el("mapSelect").value = String(state.mapArea);
    }
    el("mapTitle").textContent = currentMap()
      ? `${currentMap().name} (área ${currentMap().area})`
      : "—";
  }

  async function activateMap(area) {
    if (area === null || area === undefined) return;
    try {
      const result = await api("POST", "/world/activate", {
        area: Number(area),
        position: [state.position.x, state.position.y, state.position.z],
      });
      if (result.count > 0) {
        log(`Mapa ${area} ativado: ${result.count} entidade(s) do catálogo apareceram.`);
      }
    } catch (error) {
      log(`Falha ao ativar mapa ${area}: ${error.message}`, "warn");
    }
  }

  async function loadCatalog() {
    try {
      const data = await api("GET", "/world/catalog");
      state.world.catalog = data.catalog || [];
      updateSpawnCatalog();
    } catch (error) {
      log(`Falha ao carregar catálogo: ${error.message}`, "error");
    }
  }

  async function loadWorld() {
    state.refreshingWorld = true;
    try {
      const data = await api("GET", "/world/npcs");
      state.world.npcs = data.npcs || [];
      state.world.pending_respawns = data.pending_respawns || [];
      renderWorldTable();
      updateTargetSelect();
      updateCombatTargetSelect();
      updateSpawnCatalog();
      renderTargetInfo();
      renderEnemyInfo();
      drawMap();
    } catch (error) {
      log(`Falha ao carregar mundo: ${error.message}`, "error");
    } finally {
      state.refreshingWorld = false;
    }
  }

  async function refreshWorldNow() {
    await loadWorld();
    log("Mundo atualizado.");
  }

  async function selectMap(area) {
    area = Number(area);
    if (!Number.isFinite(area)) return;
    stopWalk();
    closeNpcModal();
    state.lastAutoNpc = null;
    state.mapArea = area;
    state.targetSerial = null;
    state.combatSerial = null;
    const map = currentMap();
    if (map && Array.isArray(map.center)) {
      state.position = { x: map.center[0], y: 0, z: map.center[2] };
    } else {
      state.position = { x: 0, y: 0, z: 0 };
    }
    el("mapTitle").textContent = map ? `${map.name} (área ${map.area})` : "—";
    syncPositionInputs();
    await activateMap(area);
    await loadWorld();
    log(`Mapa selecionado: ${map ? map.name : area} (área ${area})`);
  }

  function renderWorldTable() {
    const body = el("worldTable").querySelector("tbody");
    body.innerHTML = "";
    const rows = entitiesOnMap();
    if (!rows.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 9;
      td.className = "empty";
      td.textContent = state.world.catalog.length
        ? "Nenhuma entidade ao vivo neste mapa — use Ativar mapa ou Spawnar."
        : "Sem catálogo carregado.";
      tr.appendChild(td);
      body.appendChild(tr);
    }
    for (const npc of rows) {
      const tr = document.createElement("tr");
      const cells = [
        `0x${Number(npc.serial).toString(16)}`,
        npc.monster ? "Monstro" : "NPC",
        npc.name,
        npc.level,
        `${npc.life}/${npc.life_max}`,
        npc.area,
        npc.position[0],
        npc.position[1],
        npc.position[2],
      ];
      cells.forEach((value, index) => {
        const td = document.createElement("td");
        td.textContent = String(value);
        if (index === 0 || index >= 6) td.className = "mono";
        tr.appendChild(td);
      });
      if (
        Number(npc.serial) === Number(state.targetSerial) ||
        Number(npc.serial) === Number(state.combatSerial)
      ) {
        tr.className = "selected";
      }
      tr.addEventListener("click", () => {
        state.targetSerial = Number(npc.serial);
        if (npc.monster) state.combatSerial = Number(npc.serial);
        el("targetSelect").value = String(npc.serial);
        if (npc.monster) el("combatTargetSelect").value = String(npc.serial);
        renderWorldTable();
        renderTargetInfo();
        renderEnemyInfo();
        drawMap();
      });
      body.appendChild(tr);
    }
    const pending = state.world.pending_respawns || [];
    const summary = el("worldSummary");
    const map = currentMap();
    summary.textContent =
      `Mapa ${map ? map.name : "?"}: ${rows.filter((n) => !n.monster).length} NPCs, ` +
      `${rows.filter((n) => n.monster).length} monstros; ` +
      `total no servidor ${state.world.npcs.length}; ` +
      `respawns pendentes ${pending.length}; catálogo ${state.world.catalog.length}.` +
      (pending.length
        ? `\nPróximos: ${pending
            .slice(0, 4)
            .map((p) => `${p.name} #${p.serial} em ${p.respawn_at}`)
            .join(" | ")}`
        : "");
  }

  function updateTargetSelect() {
    const rows = entitiesOnMap();
    fillSelect(
      el("targetSelect"),
      rows,
      (npc) =>
        `${npc.monster ? "[MONSTRO]" : "[NPC]"} ${npc.name} · ` +
        `#${npc.serial} · X ${npc.position[0]} Y ${npc.position[1]} Z ${npc.position[2]}`,
      (npc) => String(npc.serial),
      "(nenhuma entidade neste mapa)",
    );
    const exists = rows.some((npc) => Number(npc.serial) === Number(state.targetSerial));
    if (!exists) {
      state.targetSerial = rows.length ? Number(rows[0].serial) : null;
    }
    el("targetSelect").value = state.targetSerial === null ? "" : String(state.targetSerial);
  }

  function updateCombatTargetSelect() {
    const rows = entitiesOnMap().filter((npc) => npc.monster);
    fillSelect(
      el("combatTargetSelect"),
      rows,
      (npc) =>
        `${npc.name} #${npc.serial} · nível ${npc.level} · ` +
        `HP ${npc.life}/${npc.life_max}`,
      (npc) => String(npc.serial),
      "(sem monstros neste mapa)",
    );
    const exists = rows.some((npc) => Number(npc.serial) === Number(state.combatSerial));
    if (!exists) {
      state.combatSerial = rows.length ? Number(rows[0].serial) : null;
    }
    el("combatTargetSelect").value =
      state.combatSerial === null ? "" : String(state.combatSerial);
  }

  function updateSpawnCatalog() {
    fillSelect(
      el("spawnCatalogSelect"),
      state.world.catalog.map((definition, index) => ({ index, ...definition })),
      (item) =>
        `${item.monster ? "[M]" : "[N]"} ${item.name} · nível ${item.level} · índice ${item.index}`,
      (item) => String(item.index),
      "(catálogo vazio)",
    );
  }

  function findTarget() {
    return entitiesOnMap().find(
      (npc) => Number(npc.serial) === Number(state.targetSerial),
    ) || null;
  }

  function npcPos(npc) {
    return {
      x: Number(npc.position[0]),
      y: Number(npc.position[1]),
      z: Number(npc.position[2]),
    };
  }

  // -- NPC modal: shop and quests ---------------------------------------

  function makeEl(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = String(text);
    return node;
  }

  function distance3(a, b) {
    const dx = Number(a.x) - Number(b.x);
    const dy = Number(a.y) - Number(b.y);
    const dz = Number(a.z) - Number(b.z);
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  }

  function nearestNpcInRange(radius = TALK_RADIUS) {
    let best = null;
    let bestDistance = radius + 1;
    for (const npc of entitiesOnMap()) {
      if (npc.monster) continue;
      const distance = distance3(state.position, npcPos(npc));
      if (distance <= radius && distance < bestDistance) {
        best = npc;
        bestDistance = distance;
      }
    }
    return best;
  }

  function modalMessage(text, kind = "") {
    const node = el("modalMsg");
    if (!node) return;
    node.textContent = text || "";
    node.className = "modal-message" + (kind ? ` ${kind}` : "");
  }

  function closeNpcModal() {
    state.modalToken += 1;
    state.modalOpen = false;
    el("npcModal").classList.add("hidden");
    el("modalBody").innerHTML = "";
  }

  function maybeOpenNpcModal(force = false) {
    const npc = nearestNpcInRange();
    if (!npc) {
      state.lastAutoNpc = null;
      return;
    }
    if (!force && Number(state.lastAutoNpc) === Number(npc.serial)) return;
    state.lastAutoNpc = Number(npc.serial);
    openNpcModal(npc);
  }

  function questRewardText(quest) {
    const parts = [];
    if (quest.kill_target && quest.kill_count) {
      parts.push(`Abater ${quest.kill_target} x${quest.kill_count}`);
    }
    if (quest.required_item) {
      parts.push(`Entregar item 0x${Number(quest.required_item).toString(16)}`);
    }
    if (quest.required_quest) {
      parts.push(`Requer quest #${quest.required_quest} concluída`);
    }
    if (quest.reward_money) parts.push(`${fmt(quest.reward_money)} gold`);
    if (quest.reward_item) {
      parts.push(`item 0x${Number(quest.reward_item).toString(16)}`);
    }
    if (quest.reward_life) parts.push(`+${quest.reward_life} vida`);
    if (quest.reward_mana) parts.push(`+${quest.reward_mana} mana`);
    if (quest.reward_stamina) parts.push(`+${quest.reward_stamina} stamina`);
    return parts.join(" · ") || "sem recompensa";
  }

  async function addStatPoints() {
    if (!state.profile || !state.character) {
      log("Entre com um personagem para adicionar status.", "warn");
      return;
    }
    const attribute = el("statAttributeSelect").value;
    const points = Math.floor(Number(el("statPointsInput").value));
    if (!Number.isFinite(points) || points <= 0) {
      el("statusMsg").textContent = "Informe uma quantidade de pontos maior que zero.";
      el("statusMsg").className = "info warn";
      return;
    }
    try {
      const result = await api(
        "POST",
        `/characters/${enc(state.character)}/status/allocate`,
        { attribute, points },
      );
      const label = el("statAttributeSelect").selectedOptions[0].textContent;
      log(
        `Status aumentado: +${points} em ${label} ` +
        `(pontos restantes: ${result.state_point}).`,
      );
      await refreshCharacterProfile();
      el("statusMsg").textContent =
        `+${points} em ${label} aplicado(s). Pontos disponíveis: ${result.state_point}.`;
      el("statusMsg").className = "info";
      el("statPointsInput").value = "1";
    } catch (error) {
      el("statusMsg").textContent = `Erro ao adicionar status: ${error.message}`;
      el("statusMsg").className = "info bad";
      log(`Erro ao adicionar status: ${error.message}`, "error");
    }
  }

  async function refreshCharacterProfile() {
    if (!state.character) return null;
    const profile = await api("GET", `/characters/${enc(state.character)}`);
    state.profile = profile;
    state.profileSnapshot = JSON.stringify(profile);
    renderProfile(profile);
    renderLoginSummary();
    return profile;
  }

  async function pollCharacterProfile() {
    if (!state.character || document.hidden) return;
    try {
      const profile = await api("GET", `/characters/${enc(state.character)}`);
      const snapshot = JSON.stringify(profile);
      if (snapshot !== state.profileSnapshot) {
        state.profile = profile;
        state.profileSnapshot = snapshot;
        renderProfile(profile);
        renderLoginSummary();
        log("Ficha atualizada a partir do servidor.");
      }
    } catch (error) {
      // silent during polling; explicit actions log errors
    }
  }

  async function acceptQuest(quest, npc, token) {
    if (!state.character) {
      modalMessage("Entre com um personagem para aceitar a quest.", "warn");
      return;
    }
    try {
      const result = await api(
        "POST",
        `/characters/${enc(state.character)}/quests/accept`,
        { quest_id: quest.quest_id, giver: npc.definition.name },
      );
      log(`Quest aceita: [${result.quest.quest_id}] ${result.quest.title} (${npc.definition.name}).`);
      await refreshCharacterProfile();
      if (state.modalOpen && token === state.modalToken) {
        await openNpcModal(
          npc,
          `Quest aceita: [${result.quest.quest_id}] ${result.quest.title}`,
        );
      }
    } catch (error) {
      if (token === state.modalToken) {
        modalMessage(`Erro ao aceitar quest: ${error.message}`, "error");
      }
      log(`Erro ao aceitar quest: ${error.message}`, "error");
    }
  }

  function refuseQuest(quest, npc) {
    log(`Quest recusada: [${quest.quest_id}] ${quest.title} (${npc.definition.name}).`);
    closeNpcModal();
  }

  function shopItemDetails(item) {
    if (!item.available) return `0x${Number(item.code).toString(16)} sem dados em OpenItem.`;
    const reqs = [];
    if (item.level) reqs.push(`nível ${item.level}`);
    if (item.strength) reqs.push(`força ${item.strength}`);
    if (item.spirit) reqs.push(`espírito ${item.spirit}`);
    if (item.talent) reqs.push(`talento ${item.talent}`);
    if (item.dexterity) reqs.push(`destreza ${item.dexterity}`);
    if (item.health) reqs.push(`saúde ${item.health}`);
    const restore = [];
    if (item.life_restore) restore.push(`+${item.life_restore} vida`);
    if (item.mana_restore) restore.push(`+${item.mana_restore} mana`);
    if (item.stamina_restore) restore.push(`+${item.stamina_restore} stamina`);
    return (
      `${item.name} — ${fmt(item.price)} gold · peso ${fmt(item.weight)}` +
      (reqs.length ? ` · exige ${reqs.join(", ")}` : "") +
      (restore.length ? ` · ${restore.join(", ")}` : "")
    );
  }

  async function buyShopItem(npc, shop, token) {
    const select = el("modalShopItem");
    const qtyInput = el("modalShopQty");
    if (!select || !qtyInput) return;
    if (!state.character) {
      modalMessage("Entre com um personagem para comprar.", "warn");
      return;
    }
    const item = shop.items.find(
      (entry) => String(entry.code) === select.value,
    );
    const count = Math.max(1, Math.floor(Number(qtyInput.value) || 1));
    if (!item || !item.available) {
      modalMessage("Item indisponível.", "error");
      return;
    }
    try {
      const result = await api(
        "POST",
        `/characters/${enc(state.character)}/shop/buy`,
        {
          serial: Number(npc.serial),
          item_code: Number(item.code),
          count,
        },
      );
      log(
        `Comprou ${result.item.count}x ${result.item.name} de ${npc.definition.name} ` +
        `por ${fmt(result.item.total)} gold (saldo ${fmt(result.money)}).`,
      );
      await refreshCharacterProfile();
      if (state.modalOpen && token === state.modalToken) {
        await openNpcModal(
          npc,
          `Comprado: ${result.item.count}x ${result.item.name} por ${fmt(result.item.total)} gold.`,
        );
      }
    } catch (error) {
      if (token === state.modalToken) {
        modalMessage(`Erro na compra: ${error.message}`, "error");
      }
      log(`Erro na compra: ${error.message}`, "error");
    }
  }

  async function sellShopItem(npc, token) {
    const select = el("modalSellItem");
    if (!select) return;
    if (!state.character) {
      modalMessage("Entre com um personagem para vender.", "warn");
      return;
    }
    const inventory = (state.profile && state.profile.sheet && state.profile.sheet.inventory) || [];
    const index = Number(select.value);
    const item = inventory[index];
    if (!item) {
      modalMessage("Selecione um item do inventário.", "warn");
      return;
    }
    try {
      const result = await api(
        "POST",
        `/characters/${enc(state.character)}/shop/sell`,
        {
          serial: Number(npc.serial),
          item_code: Number(item.code),
          item_index: index,
        },
      );
      log(
        `Vendeu ${result.item.name} para ${npc.definition.name} por ` +
        `${fmt(result.item.price)} gold (saldo ${fmt(result.money)}).`,
      );
      await refreshCharacterProfile();
      if (state.modalOpen && token === state.modalToken) {
        await openNpcModal(
          npc,
          `Vendido: ${result.item.name} por ${fmt(result.item.price)} gold.`,
        );
      }
    } catch (error) {
      if (token === state.modalToken) {
        modalMessage(`Erro na venda: ${error.message}`, "error");
      }
      log(`Erro na venda: ${error.message}`, "error");
    }
  }

  async function warehouseAction(npc, token, endpoint, payload, success) {
    if (!state.character) {
      modalMessage("Entre com um personagem para usar o baú.", "warn");
      return;
    }
    try {
      const result = await api(
        "POST",
        `/characters/${enc(state.character)}/warehouse/${endpoint}`,
        { serial: Number(npc.serial), ...payload },
      );
      log(`${success} (baú: ${fmt(result.warehouse.money)} gold, ${result.warehouse.items.length} item(ns)).`);
      await refreshCharacterProfile();
      if (state.modalOpen && token === state.modalToken) {
        const notice = endpoint === "money"
          ? `${payload.action === "deposit" ? "Depositado" : "Retirado"} ${fmt(payload.amount)} gold do baú.`
          : success;
        await openNpcModal(npc, notice);
      }
    } catch (error) {
      if (token === state.modalToken) {
        modalMessage(`Erro no baú: ${error.message}`, "error");
      }
      log(`Erro no baú: ${error.message}`, "error");
    }
  }

  async function openNpcModal(npc, notice = "") {
    const token = state.modalToken + 1;
    state.modalToken = token;
    state.modalOpen = true;
    const modal = el("npcModal");
    modal.classList.remove("hidden");
    el("modalTitle").textContent = `${npc.monster ? "Monstro" : "NPC"}: ${npc.name}`;
    const body = el("modalBody");
    body.innerHTML = "";
    const message = makeEl("div", "modal-message", notice);
    message.id = "modalMsg";
    body.appendChild(message);
    const loading = makeEl("div", "info", "Carregando loja e missões do NPC…");
    body.appendChild(loading);

    let shop = null;
    let quests = null;
    let warehouse = null;
    try {
      const requests = [
        api(
          "GET",
          `/world/npcs/${Number(npc.serial)}/quests?character=${enc(state.character || "")}`,
        ).then((value) => {
          quests = value;
        }),
      ];
      if ((npc.definition.shop_items || []).length > 0) {
        requests.push(
          api("GET", `/world/npcs/${Number(npc.serial)}/shop`).then((value) => {
            shop = value;
          }),
        );
      }
      if (npc.definition.warehouse && state.character) {
        requests.push(
          api(
            "GET",
            `/world/npcs/${Number(npc.serial)}/warehouse?character=${enc(state.character)}`,
          ).then((value) => {
            warehouse = value;
          }),
        );
      }
      await Promise.all(requests);
    } catch (error) {
      if (token !== state.modalToken) return;
      loading.textContent = `Falha ao carregar NPC: ${error.message}`;
      loading.className = "info bad";
      return;
    }
    if (token !== state.modalToken || !state.modalOpen) return;
    body.innerHTML = "";
    body.appendChild(message);
    if (notice) modalMessage(notice);
    const currentNpc = npc;

    // -- quests ----------------------------------------------------------
    const questSection = makeEl("section", "modal-section");
    questSection.appendChild(makeEl("h3", "", "Missões (quests)"));
    const offers = (quests && quests.offers) || [];
    const active = (quests && quests.active) || [];
    if (!offers.length && !active.length) {
      questSection.appendChild(
        makeEl("div", "info", "Este NPC não tem missões disponíveis para este personagem."),
      );
    }
    for (const quest of offers) {
      const card = makeEl("div", "quest-card");
      card.appendChild(
        makeEl("div", "quest-title", `[${quest.quest_id}] ${quest.title}`),
      );
      card.appendChild(makeEl("div", "quest-desc", quest.description));
      card.appendChild(
        makeEl("div", "quest-reward", `Recompensa: ${questRewardText(quest)}`),
      );
      const row = makeEl("div", "row");
      const acceptBtn = makeEl("button", "primary", "Aceitar quest");
      acceptBtn.type = "button";
      acceptBtn.addEventListener("click", () =>
        acceptQuest(quest, currentNpc, token),
      );
      const refuseBtn = makeEl("button", "", "Recusar");
      refuseBtn.type = "button";
      refuseBtn.addEventListener("click", () => refuseQuest(quest, currentNpc));
      row.appendChild(acceptBtn);
      row.appendChild(refuseBtn);
      card.appendChild(row);
      questSection.appendChild(card);
    }
    for (const quest of active) {
      const card = makeEl("div", "quest-card");
      const progress =
        quest.progress && quest.progress[1]
          ? ` — progresso ${quest.progress[0]}/${quest.progress[1]}`
          : "";
      card.appendChild(
        makeEl(
          "div",
          "quest-title",
          `[${quest.quest_id}] ${quest.title} (em andamento${progress})`,
        ),
      );
      card.appendChild(makeEl("div", "quest-desc", quest.description));
      questSection.appendChild(card);
    }
    body.appendChild(questSection);

    // -- shop ------------------------------------------------------------
    const items = (shop && shop.items) || [];
    if (items.length) {
      const shopSection = makeEl("section", "modal-section");
      shopSection.appendChild(makeEl("h3", "", "Loja — itens para comprar"));
      const label = makeEl("label", "", "Item");
      label.setAttribute("for", "modalShopItem");
      shopSection.appendChild(label);
      const select = makeEl("select");
      select.id = "modalShopItem";
      for (const item of items) {
        const option = document.createElement("option");
        option.value = String(item.code);
        option.textContent = item.available
          ? `${item.name} — ${fmt(item.price)} gold (peso ${fmt(item.weight)})`
          : `0x${Number(item.code).toString(16)} (sem dados)`;
        option.disabled = !item.available;
        select.appendChild(option);
      }
      shopSection.appendChild(select);
      const details = makeEl("div", "info");
      details.id = "modalShopDetails";
      shopSection.appendChild(details);
      const refreshDetails = () => {
        const selected = items.find(
          (entry) => String(entry.code) === select.value,
        );
        details.textContent = selected
          ? shopItemDetails(selected)
          : "Nenhum item selecionado.";
      };
      select.addEventListener("change", refreshDetails);
      refreshDetails();
      const row = makeEl("div", "row");
      const qtyLabel = makeEl("label", "", "Qtd.");
      qtyLabel.setAttribute("for", "modalShopQty");
      qtyLabel.style.margin = "0";
      qtyLabel.style.flex = "0 0 auto";
      const qty = document.createElement("input");
      qty.id = "modalShopQty";
      qty.type = "number";
      qty.min = "1";
      qty.value = "1";
      qty.style.maxWidth = "90px";
      const buyBtn = makeEl("button", "primary", "Comprar");
      buyBtn.type = "button";
      buyBtn.addEventListener("click", () =>
        buyShopItem(currentNpc, shop, token),
      );
      row.appendChild(qtyLabel);
      row.appendChild(qty);
      row.appendChild(buyBtn);
      shopSection.appendChild(row);
      if (!state.character) {
        shopSection.appendChild(
          makeEl("div", "info warn", "Entre com um personagem para comprar (o saldo e o inventário vêm do record)."),
        );
      } else {
        const header = (state.profile && state.profile.sheet && state.profile.sheet.header) || {};
        shopSection.appendChild(
          makeEl(
            "div",
            "info",
            `Personagem: ${state.character} · dinheiro ${fmt(header.money ?? 0)} · ` +
            `peso ${fmt(header.weight ?? 0)}/${fmt(header.weight_max ?? 0)}`,
          ),
        );
      }
      const inventory = (state.profile && state.profile.sheet && state.profile.sheet.inventory) || [];
      const sellable = inventory
        .map((entry, index) => ({ ...entry, index }))
        .filter((entry) => !["potion", "quest", "money"].includes(entry.category));
      if (sellable.length) {
        const sellLabel = makeEl("label", "", "Vender item do inventário");
        sellLabel.setAttribute("for", "modalSellItem");
        shopSection.appendChild(sellLabel);
        const sellSelect = document.createElement("select");
        sellSelect.id = "modalSellItem";
        for (const entry of sellable) {
          const option = document.createElement("option");
          option.value = String(entry.index);
          option.textContent =
            `${entry.name || "(sem nome)"} · 0x${Number(entry.code).toString(16)} · ` +
            `${entry.count}x · venda ${fmt(Math.floor(Number(entry.price) / 4))} gold`;
          sellSelect.appendChild(option);
        }
        shopSection.appendChild(sellSelect);
        const sellRow = makeEl("div", "row");
        const sellBtn = makeEl("button", "", "Vender item selecionado");
        sellBtn.type = "button";
        sellBtn.addEventListener("click", () =>
          sellShopItem(currentNpc, token),
        );
        sellRow.appendChild(sellBtn);
        shopSection.appendChild(sellRow);
      } else {
        shopSection.appendChild(
          makeEl("div", "info", "Nenhum item vendável no inventário (poções/quests não são vendidas)."),
        );
      }
      body.appendChild(shopSection);
    }

    // -- warehouse (bau) -------------------------------------------------
    if (npc.definition.warehouse) {
      const whSection = makeEl("section", "modal-section");
      whSection.appendChild(makeEl("h3", "", "Baú / Armazém"));
      if (!state.character) {
        whSection.appendChild(
          makeEl("div", "info warn", "Entre com um personagem para abrir o baú."),
        );
      } else if (!warehouse) {
        whSection.appendChild(
          makeEl("div", "info bad", "Não foi possível carregar o baú."),
        );
      } else {
        const wh = warehouse.warehouse || { money: 0, items: [] };
        whSection.appendChild(
          makeEl(
            "div",
            "info",
            `Dinheiro no baú: ${fmt(wh.money)} gold · ${wh.items.length} item(ns) guardado(s).`,
          ),
        );
        const inventory = (state.profile && state.profile.sheet && state.profile.sheet.inventory) || [];
        if (inventory.length) {
          const depLabel = makeEl("label", "", "Depositar item do inventário");
          depLabel.setAttribute("for", "modalWarehouseDeposit");
          whSection.appendChild(depLabel);
          const depSelect = document.createElement("select");
          depSelect.id = "modalWarehouseDeposit";
          inventory.forEach((entry, index) => {
            const option = document.createElement("option");
            option.value = String(index);
            option.textContent =
              `${entry.name || "(sem nome)"} · 0x${Number(entry.code).toString(16)} · ` +
              `${entry.count}x · ${entry.slot || ""}`;
            depSelect.appendChild(option);
          });
          whSection.appendChild(depSelect);
          const depRow = makeEl("div", "row");
          const depBtn = makeEl("button", "", "Depositar no baú");
          depBtn.type = "button";
          depBtn.addEventListener("click", () => {
            const index = Number(el("modalWarehouseDeposit").value);
            const entry = inventory[index];
            if (!entry) return;
            warehouseAction(
              currentNpc,
              token,
              "deposit",
              { item_index: index },
              `Depositado no baú: ${entry.name}.`,
            );
          });
          depRow.appendChild(depBtn);
          whSection.appendChild(depRow);
        } else {
          whSection.appendChild(makeEl("div", "info", "Inventário vazio para depositar."));
        }
        if ((wh.items || []).length) {
          const witLabel = makeEl("label", "", "Retirar item do baú");
          witLabel.setAttribute("for", "modalWarehouseWithdraw");
          whSection.appendChild(witLabel);
          const witSelect = document.createElement("select");
          witSelect.id = "modalWarehouseWithdraw";
          for (const item of wh.items) {
            const option = document.createElement("option");
            option.value = String(item.index);
            option.textContent =
              `${item.name} · 0x${Number(item.code).toString(16)} · slot ${item.index} · ` +
              `peso ${fmt(item.weight)}`;
            witSelect.appendChild(option);
          }
          whSection.appendChild(witSelect);
          const witRow = makeEl("div", "row");
          const witBtn = makeEl("button", "", "Retirar do baú");
          witBtn.type = "button";
          witBtn.addEventListener("click", () => {
            const slot = Number(el("modalWarehouseWithdraw").value);
            const item = wh.items.find((entry) => Number(entry.index) === slot);
            warehouseAction(
              currentNpc,
              token,
              "withdraw",
              { slot_index: slot },
              `Retirado do baú: ${item ? item.name : slot}.`,
            );
          });
          witRow.appendChild(witBtn);
          whSection.appendChild(witRow);
        }
        const moneyLabel = makeEl("label", "", "Dinheiro (depositar/retirar do baú)");
        moneyLabel.setAttribute("for", "modalWarehouseMoney");
        whSection.appendChild(moneyLabel);
        const moneyRow = makeEl("div", "row");
        const moneyInput = document.createElement("input");
        moneyInput.id = "modalWarehouseMoney";
        moneyInput.type = "number";
        moneyInput.min = "1";
        moneyInput.value = "100";
        const depMoney = makeEl("button", "", "Depositar ouro");
        depMoney.type = "button";
        depMoney.addEventListener("click", () => {
          const amount = Math.floor(Number(el("modalWarehouseMoney").value));
          if (!(amount > 0)) return;
          warehouseAction(
            currentNpc,
            token,
            "money",
            { action: "deposit", amount },
            `Depositado ${fmt(amount)} gold no baú.`,
          );
        });
        const witMoney = makeEl("button", "", "Retirar ouro");
        witMoney.type = "button";
        witMoney.addEventListener("click", () => {
          const amount = Math.floor(Number(el("modalWarehouseMoney").value));
          if (!(amount > 0)) return;
          warehouseAction(
            currentNpc,
            token,
            "money",
            { action: "withdraw", amount },
            `Retirado ${fmt(amount)} gold do baú.`,
          );
        });
        moneyRow.appendChild(moneyInput);
        moneyRow.appendChild(depMoney);
        moneyRow.appendChild(witMoney);
        whSection.appendChild(moneyRow);
      }
      body.appendChild(whSection);
    }
  }

  function findCombatTarget() {
    return entitiesOnMap().find(
      (npc) => npc.monster && Number(npc.serial) === Number(state.combatSerial),
    ) || null;
  }

  // -- positioning / routing --------------------------------------------

  function syncPositionInputs() {
    el("coordX").value = String(state.position.x);
    el("coordZ").value = String(state.position.z);
  }

  function updatePositionDisplay() {
    const p = state.position;
    el("posReadout").textContent =
      `X ${fmt(p.x)} · Y ${fmt(p.y)} · Z ${fmt(p.z)}`;
  }

  function speedValue() {
    const value = Number(el("speedSelect").value);
    state.speed = Number.isFinite(value) ? value : 524288;
    return state.speed;
  }

  function computeRoute(from, to, speed) {
    const dx = Number(to.x) - Number(from.x);
    const dy = Number(to.y) - Number(from.y);
    const dz = Number(to.z) - Number(from.z);
    const distance = Math.sqrt(dx * dx + dy * dy + dz * dz);
    const seconds = speed > 0 ? distance / speed : 0;
    const n = Math.max(1, Math.min(20, Math.ceil(distance / 2048) || 1));
    const waypoints = [];
    for (let i = 1; i <= n; i += 1) {
      const frac = i / n;
      waypoints.push({
        x: Math.round(Number(from.x) + dx * frac),
        y: Math.round(Number(from.y) + dy * frac),
        z: Math.round(Number(from.z) + dz * frac),
      });
    }
    return { distance, seconds, waypoints };
  }

  function renderRoutePreview() {
    const list = el("routeList");
    list.innerHTML = "";
    const target = findTarget();
    if (!target) {
      const li = document.createElement("li");
      li.textContent = "Selecione um destino para calcular a rota.";
      list.appendChild(li);
      return;
    }
    const route = computeRoute(state.position, npcPos(target), speedValue());
    route.waypoints.forEach((point, index) => {
      const li = document.createElement("li");
      li.textContent =
        `Ponto ${index + 1}: X ${point.x}, Y ${point.y}, Z ${point.z}`;
      list.appendChild(li);
    });
    el("targetInfo").innerHTML =
      `<strong>${escapeText(target.name)}</strong> (${target.monster ? "monstro" : "NPC"}) ` +
      `#${target.serial} · nível ${target.level}\n` +
      `Alvo: X ${fmt(target.position[0])} · Y ${fmt(target.position[1])} · Z ${fmt(target.position[2])}\n` +
      `Distância: ${fmt(route.distance)} u · tempo estimado: ${fmtTime(route.seconds)} ` +
      `(${fmt(state.speed)} u/s) · ${route.waypoints.length} ponto(s) de rota`;
  }

  function renderTargetInfo() {
    renderRoutePreview();
    drawMap();
  }

  function startWalkTo(destination, label) {
    if (!destination) return;
    const speed = speedValue();
    const startPos = { ...state.position };
    const dest = {
      x: Math.round(Number(destination.x) || 0),
      y: Math.round(Number(destination.y) || 0),
      z: Math.round(Number(destination.z) || 0),
    };
    const route = computeRoute(startPos, dest, speed);
    if (route.distance <= 0) {
      log(`Já está em ${label}.`);
      return;
    }
    stopWalk();
    const duration = speed > 0 ? route.seconds * 1000 : 0;
    state.walk = {
      label,
      startPos,
      dest,
      route,
      speed,
      started: performance.now(),
      duration,
      timer: null,
    };
    log(
      `Caminhando até ${label}: ${fmt(route.distance)} u, ` +
      `${fmtTime(route.seconds)}, rota com ${route.waypoints.length} pontos.`,
    );
    el("walkInfo").textContent =
      `Indo para ${label} — ${fmtTime(route.seconds)} restantes.`;
    if (!Number.isFinite(duration) || duration <= 0) {
      finishWalk();
      return;
    }
    state.walk.timer = window.setInterval(tickWalk, 50);
    tickWalk();
  }

  function tickWalk() {
    const walk = state.walk;
    if (!walk) return;
    const elapsed = performance.now() - walk.started;
    const frac = Math.min(1, elapsed / walk.duration);
    state.position.x = Math.round(
      walk.startPos.x + (walk.dest.x - walk.startPos.x) * frac,
    );
    state.position.y = Math.round(
      walk.startPos.y + (walk.dest.y - walk.startPos.y) * frac,
    );
    state.position.z = Math.round(
      walk.startPos.z + (walk.dest.z - walk.startPos.z) * frac,
    );
    el("walkProgress").style.width = `${(frac * 100).toFixed(1)}%`;
    el("walkInfo").textContent =
      `Indo para ${walk.label} — ${(frac * 100).toFixed(0)}% · ` +
      `restante ${fmtTime(walk.route.seconds * (1 - frac))}`;
    updatePositionDisplay();
    drawMap();
    if (frac >= 1) {
      finishWalk();
    }
  }

  function finishWalk() {
    const walk = state.walk;
    if (!walk) return;
    if (walk.timer) window.clearInterval(walk.timer);
    state.position = { ...walk.dest };
    state.walk = null;
    el("walkProgress").style.width = "100%";
    el("walkInfo").textContent =
      `Chegou em ${walk.label} (${fmt(state.position.x)}, ${fmt(state.position.y)}, ${fmt(state.position.z)}).`;
    log(`Chegou em ${walk.label}.`);
    updatePositionDisplay();
    renderTargetInfo();
    drawMap();
    maybeOpenNpcModal(true);
  }

  function stopWalk() {
    const walk = state.walk;
    if (!walk) return;
    if (walk.timer) window.clearInterval(walk.timer);
    state.walk = null;
    el("walkProgress").style.width = "0%";
    el("walkInfo").textContent = "Parado.";
    log(`Caminhada interrompida em (${fmt(state.position.x)}, ${fmt(state.position.y)}, ${fmt(state.position.z)}).`);
    updatePositionDisplay();
    renderTargetInfo();
    drawMap();
  }

  function manualMove(dx, dz) {
    stopWalk();
    state.position.x += dx;
    state.position.z += dz;
    updatePositionDisplay();
    syncPositionInputs();
    renderRoutePreview();
    drawMap();
    el("walkInfo").textContent =
      `Movimento manual: (${fmt(state.position.x)}, ${fmt(state.position.y)}, ${fmt(state.position.z)}).`;
    maybeOpenNpcModal(false);
  }

  // -- canvas map -------------------------------------------------------

  function canvasPointTransform(canvas) {
    const rect = canvas.getBoundingClientRect();
    return {
      scaleX: canvas.width / (rect.width || 1),
      scaleY: canvas.height / (rect.height || 1),
      rect,
    };
  }

  function drawMap() {
    const canvas = el("mapCanvas");
    const ctx = canvas.getContext("2d");
    const width = canvas.width;
    const height = canvas.height;
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#070c18";
    ctx.fillRect(0, 0, width, height);

    const rows = entitiesOnMap();
    const target = findTarget();
    const points = [
      { x: state.position.x, z: state.position.z },
      ...rows.map((npc) => ({ x: npc.position[0], z: npc.position[2] })),
    ];
    if (target) points.push({ x: target.position[0], z: target.position[2] });
    let minX = Math.min(...points.map((p) => Number(p.x)));
    let maxX = Math.max(...points.map((p) => Number(p.x)));
    let minZ = Math.min(...points.map((p) => Number(p.z)));
    let maxZ = Math.max(...points.map((p) => Number(p.z)));
    if (minX === maxX) { minX -= 100000; maxX += 100000; }
    if (minZ === maxZ) { minZ -= 100000; maxZ += 100000; }
    const spanX = maxX - minX;
    const spanZ = maxZ - minZ;
    const pad = 36;
    const scale = Math.min(
      (width - pad * 2) / spanX,
      (height - pad * 2) / spanZ,
    );
    const drawW = spanX * scale;
    const drawH = spanZ * scale;
    const ox = (width - drawW) / 2;
    const oy = (height - drawH) / 2;
    state.view = { minX, maxX, minZ, maxZ, scale, ox, oy };

    const toCanvas = (x, z) => ({
      cx: ox + (Number(x) - minX) * scale,
      cy: oy + (Number(z) - minZ) * scale,
    });
    const toWorld = (cx, cy) => ({
      x: Math.round(minX + (cx - ox) / scale),
      z: Math.round(minZ + (cy - oy) / scale),
    });

    // grid
    ctx.strokeStyle = "rgba(38, 52, 92, 0.55)";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 8; i += 1) {
      const gx = ox + (drawW * i) / 8;
      ctx.beginPath();
      ctx.moveTo(gx, oy);
      ctx.lineTo(gx, oy + drawH);
      ctx.stroke();
      const gy = oy + (drawH * i) / 8;
      ctx.beginPath();
      ctx.moveTo(ox, gy);
      ctx.lineTo(ox + drawW, gy);
      ctx.stroke();
    }

    // axis hints
    ctx.fillStyle = "#93a0c7";
    ctx.font = "12px monospace";
    ctx.fillText("X →", width - 44, height - 10);
    ctx.fillText("Z ↓", 10, 18);

    // route
    if (target) {
      const dest = npcPos(target);
      const route = computeRoute(state.position, dest, speedValue());
      ctx.strokeStyle = "rgba(199, 146, 234, 0.85)";
      ctx.lineWidth = 2;
      ctx.setLineDash([6, 5]);
      ctx.beginPath();
      const start = toCanvas(state.position.x, state.position.z);
      ctx.moveTo(start.cx, start.cy);
      for (const wp of route.waypoints) {
        const pt = toCanvas(wp.x, wp.z);
        ctx.lineTo(pt.cx, pt.cy);
      }
      ctx.stroke();
      ctx.setLineDash([]);
      for (const wp of route.waypoints) {
        const pt = toCanvas(wp.x, wp.z);
        ctx.fillStyle = "#c792ea";
        ctx.beginPath();
        ctx.arc(pt.cx, pt.cy, 3, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // entities
    for (const npc of rows) {
      const pt = toCanvas(npc.position[0], npc.position[2]);
      const isTarget =
        Number(npc.serial) === Number(state.targetSerial) ||
        Number(npc.serial) === Number(state.combatSerial);
      ctx.fillStyle = npc.monster ? "#ff6b6b" : "#5db2ff";
      ctx.beginPath();
      ctx.arc(pt.cx, pt.cy, npc.monster ? 5 : 4.5, 0, Math.PI * 2);
      ctx.fill();
      if (isTarget) {
        ctx.strokeStyle = "#ffd166";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(pt.cx, pt.cy, 10, 0, Math.PI * 2);
        ctx.stroke();
      }
      if (isTarget || !npc.monster) {
        ctx.fillStyle = isTarget ? "#ffe7a3" : "#c7d2f0";
        ctx.font = isTarget ? "bold 12px sans-serif" : "11px sans-serif";
        ctx.fillText(
          isTarget
            ? `${npc.name} #${npc.serial} (${npc.life}/${npc.life_max})`
            : `${npc.name} (${npc.life}/${npc.life_max})`,
          pt.cx + 8,
          pt.cy - 7,
        );
      }
    }

    // player
    const me = toCanvas(state.position.x, state.position.z);
    ctx.fillStyle = "#6ef0a0";
    ctx.beginPath();
    ctx.arc(me.cx, me.cy, 7, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#0b1020";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#e6ecff";
    ctx.font = "bold 12px sans-serif";
    ctx.fillText("Você", me.cx + 10, me.cy + 4);
  }

  // -- accounts / characters --------------------------------------------

  async function loadAccounts() {
    try {
      const data = await api("GET", "/accounts");
      state.accounts = data.accounts || [];
      fillSelect(
        el("accountSelect"),
        state.accounts,
        (account) => account,
        (account) => account,
        "(nenhuma conta — crie uma)",
      );
      if (!state.account || !state.accounts.includes(state.account)) {
        state.account = state.accounts[0] || null;
      }
      el("accountSelect").value = state.account || "";
      await loadAccountCharacters();
    } catch (error) {
      log(`Falha ao carregar contas: ${error.message}`, "error");
    }
  }

  async function loadAccountCharacters() {
    if (!state.account) {
      state.characters = [];
      fillSelect(
        el("characterSelect"),
        [],
        (item) => item.name,
        (item) => item.name,
        "(crie uma conta primeiro)",
      );
      state.character = null;
      renderLoginSummary();
      return;
    }
    try {
      const data = await api("GET", `/accounts/${enc(state.account)}`);
      state.characters = data.characters || [];
      fillSelect(
        el("characterSelect"),
        state.characters,
        (item) =>
          `${item.name} · nível ${item.level} · ${item.model_name || "modelo ?"}`,
        (item) => item.name,
        "(nenhum personagem — crie um)",
      );
      const names = state.characters.map((item) => item.name);
      if (!state.character || !names.includes(state.character)) {
        state.character = names[0] || null;
      }
      el("characterSelect").value = state.character || "";
      renderLoginSummary();
    } catch (error) {
      log(`Falha ao carregar personagens: ${error.message}`, "error");
    }
  }

  function renderLoginSummary() {
    const lines = [];
    lines.push(`Conta selecionada: ${state.account || "—"}`);
    lines.push(
      `Personagens: ${
        state.characters.length
          ? state.characters
              .map((item) => `${item.name} (Nv ${item.level})`)
              .join(", ")
          : "nenhum"
      }`,
    );
    if (state.character && state.profile) {
      lines.push(`Em uso: ${state.character} (${state.profile.summary?.model_name || "—"})`);
    }
    el("loginSummary").textContent = lines.join("\n");
  }

  async function createAccount() {
    const input = el("newAccountInput");
    const account = input.value.trim();
    if (!account) {
      log("Digite um nome de conta.", "warn");
      return;
    }
    try {
      await api("POST", "/accounts", { account });
      input.value = "";
      state.account = account;
      log(`Conta criada: ${account}`);
      await loadAccounts();
    } catch (error) {
      log(`Erro ao criar conta: ${error.message}`, "error");
    }
  }

  async function createCharacter() {
    if (!state.account) {
      log("Crie/selecione uma conta primeiro.", "warn");
      return;
    }
    const input = el("newCharacterInput");
    const name = input.value.trim();
    if (!name) {
      log("Digite um nome de personagem.", "warn");
      return;
    }
    try {
      await api(
        "POST",
        `/accounts/${enc(state.account)}/characters`,
        { name, starter: true },
      );
      input.value = "";
      state.character = name;
      log(`Personagem criado com record inicial: ${name} (conta ${state.account}).`);
      await loadAccountCharacters();
    } catch (error) {
      log(`Erro ao criar personagem: ${error.message}`, "error");
    }
  }

  async function deleteCharacter() {
    if (!state.account || !state.character) {
      log("Nenhum personagem selecionado para excluir.", "warn");
      return;
    }
    if (!window.confirm(`Excluir o personagem ${state.character} da conta ${state.account}?`)) {
      return;
    }
    try {
      await api(
        "DELETE",
        `/accounts/${enc(state.account)}/characters/${enc(state.character)}`,
      );
      log(`Personagem excluído: ${state.character}`);
      if (state.profile && state.profile.name === state.character) {
        state.profile = null;
        state.details = null;
      }
      state.character = null;
      await loadAccountCharacters();
    } catch (error) {
      log(`Erro ao excluir personagem: ${error.message}`, "error");
    }
  }

  async function loginCharacter() {
    const name = el("characterSelect").value || state.character;
    if (!name) {
      log("Selecione ou crie um personagem.", "warn");
      return;
    }
    state.character = name;
    try {
      closeNpcModal();
      state.lastAutoNpc = null;
      const profile = await api("GET", `/characters/${enc(name)}`);
      state.profile = profile;
      state.profileSnapshot = JSON.stringify(profile);
      const header = profile.sheet && profile.sheet.header;
      const summary = profile.summary || {};
      const lifeMax = Math.max(1, Number(header?.life_max) || 100);
      const life = Math.max(1, Number(header?.life) || lifeMax);
      state.playerHp = { life, lifeMax };
      const startArea = Number(summary.start_field);
      if (
        Number.isFinite(startArea) &&
        state.maps.some((item) => Number(item.area) === startArea)
      ) {
        state.mapArea = startArea;
        el("mapSelect").value = String(startArea);
      }
      const map = currentMap();
      const px = Number(header?.pos_x ?? summary.pos_x) || 0;
      const pz = Number(header?.pos_z ?? summary.pos_z) || 0;
      if (px || pz) {
        state.position = { x: px, y: 0, z: pz };
      } else if (map && Array.isArray(map.center)) {
        state.position = { x: map.center[0], y: 0, z: map.center[2] };
      } else {
        state.position = { x: 0, y: 0, z: 0 };
      }
      el("mapTitle").textContent = map
        ? `${map.name} (área ${map.area})`
        : "—";
      syncPositionInputs();
      updatePositionDisplay();
      await activateMap(state.mapArea);
      await loadWorld();
      renderProfile(profile);
      renderLoginSummary();
      log(`Entrou como ${name} (nível ${header?.level ?? summary.level ?? "?"}) na área ${state.mapArea}.`);
      drawMap();
    } catch (error) {
      log(`Erro ao entrar com ${name}: ${error.message}`, "error");
    }
  }

  function statCard(label, value) {
    const wrap = document.createElement("div");
    wrap.className = "stat";
    const labelEl = document.createElement("div");
    labelEl.className = "label";
    labelEl.textContent = label;
    const valueEl = document.createElement("div");
    valueEl.className = "value";
    valueEl.textContent = String(value);
    wrap.appendChild(labelEl);
    wrap.appendChild(valueEl);
    return wrap;
  }

  function renderProfile(profile) {
    const container = el("charStats");
    container.innerHTML = "";
    if (!profile) {
      container.appendChild(statCard("Personagem", "—"));
      el("statusPointsInfo").textContent = "Entre com um personagem para ver os pontos de status.";
      el("statusMsg").textContent = "";
      el("addStatBtn").disabled = true;
      el("inventoryInfo").textContent = "Entre com um personagem para ver o inventário.";
      el("inventoryTable").querySelector("tbody").innerHTML = "";
      el("warehouseInfo").textContent = "Entre com um personagem para ver o baú.";
      el("warehouseTable").querySelector("tbody").innerHTML = "";
      el("skillsInfo").textContent = "Entre com um personagem para ver habilidades.";
      el("skillMsg").textContent = "";
      el("learnSkillBtn").disabled = true;
      el("extrasInfo").textContent = "";
      renderBuffs(null);
      return;
    }
    const header = (profile.sheet && profile.sheet.header) || {};
    const summary = profile.summary || {};
    const status = profile.status || null;
    const freePoints = status && !status.error
      ? status.state_point
      : header.state_point;
    const cards = [
      ["Nome", header.name || summary.name || profile.name],
      ["Nível", header.level ?? summary.level ?? "—"],
      ["Job", header.job_code ?? summary.job_code ?? "—"],
      ["Brood", header.brood ?? summary.brood ?? "—"],
      ["Pontos livres", freePoints ?? "—"],
      ["Vida", `${header.life ?? "—"}/${header.life_max ?? "—"}`],
      ["Mana", `${header.mana ?? "—"}/${header.mana_max ?? "—"}`],
      ["Stamina", `${header.stamina ?? "—"}/${header.stamina_max ?? "—"}`],
      ["Força", header.strength ?? "—"],
      ["Espírito", header.spirit ?? "—"],
      ["Talento", header.talent ?? "—"],
      ["Destreza", header.dexterity ?? "—"],
      ["Saúde", header.health ?? "—"],
      ["Peso", `${header.weight ?? "—"}/${header.weight_max ?? "—"}`],
      ["Dinheiro", fmt(header.money ?? 0)],
      ["Modelo", header.model_name || summary.model_name || "—"],
      ["Posição X", fmt(header.pos_x ?? summary.pos_x ?? 0)],
      ["Posição Z", fmt(header.pos_z ?? summary.pos_z ?? 0)],
      ["Campo inicial", header.start_field ?? summary.start_field ?? "—"],
      ["Save time", header.save_time ?? "—"],
    ];
    cards.forEach(([label, value]) => container.appendChild(statCard(label, value)));
    if (status && !status.error) {
      const attr = status.attributes || {};
      el("statusPointsInfo").textContent =
        `Pontos disponíveis: ${fmt(status.state_point)} · orçamento total: ${fmt(status.state_point_budget)} ` +
        `(nível ${status.level} · bônus de quest ${fmt(status.quest_state_points ?? 0)}) · ` +
        `usado em atributos: ${fmt(status.stats_total)}\n` +
        `Força ${fmt(attr.strength)} · Espírito ${fmt(attr.spirit)} · Talento ${fmt(attr.talent)} · ` +
        `Destreza ${fmt(attr.dexterity)} · Saúde ${fmt(attr.health)}` +
        (status.online
          ? `\nOnline no jogo (3D): ${(status.live || [])
              .map((live) => `#${live.serial} área ${live.area} X ${live.position[0]} Z ${live.position[2]}`)
              .join(" · ")}`
          : "\nOffline no jogo (3D).");
      el("addStatBtn").disabled = Number(status.state_point) <= 0;
    } else {
      el("statusPointsInfo").textContent = status && status.error
        ? `Status indisponível: ${status.error}`
        : "Status do record não disponível.";
      el("addStatBtn").disabled = true;
    }

    // inventory
    const inventory = (profile.sheet && profile.sheet.inventory) || [];
    el("inventoryInfo").textContent =
      `${summary.name || profile.name}: ${inventory.length} tipo(s) no record` +
      (profile.sheet && profile.sheet.inventory_error
        ? ` · erro: ${profile.sheet.inventory_error}`
        : "") +
      `\nPeso: ${header.weight ?? "—"}/${header.weight_max ?? "—"} · ` +
      `Espaço de poções: ${header.potion_space ?? "—"} · ` +
      `Dinheiro do record: ${fmt(header.money ?? 0)}`;
    const invBody = el("inventoryTable").querySelector("tbody");
    invBody.innerHTML = "";
    if (!inventory.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 7;
      td.className = "empty";
      td.textContent = "Inventário vazio no record.";
      tr.appendChild(td);
      invBody.appendChild(tr);
    }
    inventory.forEach((item, index) => {
      const tr = document.createElement("tr");
      const values = [
        `${item.name || "(sem nome)"} · 0x${Number(item.code).toString(16)}`,
        item.slot,
        item.category,
        item.count,
        item.weight,
        item.price,
      ];
      values.forEach((value, column) => {
        const td = document.createElement("td");
        td.textContent = String(value);
        if (column === 0) td.className = "mono";
        tr.appendChild(td);
      });
      const action = document.createElement("td");
      if (item.usable) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = "Usar";
        const restore = [];
        if (item.life_restore) restore.push(`+${item.life_restore} vida`);
        if (item.mana_restore) restore.push(`+${item.mana_restore} mana`);
        if (item.stamina_restore) restore.push(`+${item.stamina_restore} stamina`);
        btn.title = restore.join(" · ");
        btn.addEventListener("click", () => useInventoryItem(index));
        action.appendChild(btn);
      } else {
        action.textContent = "—";
      }
      tr.appendChild(action);
      invBody.appendChild(tr);
    });

    // warehouse (bau)
    const warehouse = profile.warehouse || { exists: false, items: [], money: 0 };
    const warehouseItems = warehouse.items || [];
    el("warehouseInfo").textContent =
      `Baú (armazém): ${warehouse.exists ? "existe" : "ainda não criado"} · ` +
      `${warehouseItems.length} item(ns) · dinheiro guardado: ${fmt(warehouse.money)}` +
      (warehouse.corrupt ? " · arquivo corrompido" : "");
    const whBody = el("warehouseTable").querySelector("tbody");
    whBody.innerHTML = "";
    if (!warehouseItems.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "empty";
      td.textContent = "Baú vazio.";
      tr.appendChild(td);
      whBody.appendChild(tr);
    }
    for (const item of warehouseItems) {
      const tr = document.createElement("tr");
      const values = [
        item.index,
        item.name || "(sem nome)",
        `0x${Number(item.code).toString(16)}`,
        item.weight,
        item.price,
      ];
      values.forEach((value, index) => {
        const td = document.createElement("td");
        td.textContent = String(value);
        if (index === 2) td.className = "mono";
        tr.appendChild(td);
      });
      whBody.appendChild(tr);
    }

    // skills / progress
    const ledgerSkills = profile.skills || null;
    const recordSkills = (profile.sheet && profile.sheet.skills) || null;
    const orb = profile["force-orb"] || null;
    const lines = [];
    if (ledgerSkills) {
      lines.push(
        `Ledger de skills: pontos ${ledgerSkills.skill_points}, ` +
        `tier5 ${ledgerSkills.tier5_points}, ` +
        `habilidades ${(ledgerSkills.skills || []).length}`,
      );
      for (const skill of ledgerSkills.skills || []) {
        const def = state.catalogSkills.find((item) => item.code === skill.code);
        lines.push(
          `  - ${def ? def.name : "skill"} (0x${Number(skill.code).toString(16)}) rank ${skill.rank}`,
        );
      }
    } else {
      lines.push("Ledger de skills ainda não criado.");
    }
    if (recordSkills) {
      const trained = recordSkills.points
        .map((points, index) => ({ index, points }))
        .filter((item) => item.points > 0);
      lines.push(
        `Record skills: ${trained.length} slot(s) com pontos; ` +
        `regular ${recordSkills.regular}, elite ${recordSkills.elite}`,
      );
      for (const item of trained) {
        lines.push(`  - slot ${item.index}: ${item.points} ponto(s)`);
      }
    }
    lines.push(
      `Force orb: ${
        orb
          ? `${orb.active ? "ativo" : "inativo"} · ${orb.seconds_left}s restantes · bônus ${(Number(orb.damage_bonus) * 100).toFixed(0)}%`
          : "nenhum"
      }`,
    );
    el("skillsInfo").textContent = lines.join("\n");
    renderLearnedSkillSummary(ledgerSkills);
    const extras = {
      currency: profile.currency,
      prestige: profile.prestige,
      quests: profile.quests,
      force_orba: orb,
      summary: profile.summary,
    };
    el("extrasInfo").textContent = JSON.stringify(extras, null, 2);
    renderBuffs(profile.buffs || null);
  }

  function buffPauseReasonText(reason) {
    const labels = {
      city: "na cidade",
      no_combat: "aguardando atacar monstro",
      idle: "5 min sem atacar (pausado)",
      manual: "pausa manual",
      offline: "offline",
      expired: "expirado",
      none: "",
    };
    return labels[String(reason || "none")] || String(reason || "");
  }

  function renderBuffBox(kind, buff) {
    const info = el(`${kind}BuffInfo`);
    const playBtn = el(`${kind}BuffPlayBtn`);
    const pauseBtn = el(`${kind}BuffPauseBtn`);
    if (!info) return;
    const active = Boolean(buff && buff.active);
    const characterReady = Boolean(state.character && state.profile);
    if (!active) {
      info.textContent = buff && buff.paused_reason === "expired"
        ? "Buff expirado."
        : "Sem buff ativo.";
      if (playBtn) playBtn.disabled = true;
      if (pauseBtn) pauseBtn.disabled = true;
      return;
    }
    const running = Boolean(buff.running);
    const reason = buffPauseReasonText(buff.paused_reason);
    const stateLine = running
      ? "▶ Ativo (contando)"
      : `⏸ Pausado${reason ? ` — ${reason}` : ""}`;
    const lines = [
      `${buff.helper_name || "Helper"}'s ${buff.tier_name || ""} blessing · ${stateLine}`,
      `Tempo restante: ${fmtTime(buff.remaining_seconds)} (${fmt(buff.remaining_seconds)} s)`,
      `EXP +${buff.exp ?? 0}% · drop +${buff.drop ?? 0}% · HP +${buff.hp ?? 0} · MP +${buff.mp ?? 0} · absorção +${buff.absorption ?? 0}`,
    ];
    if (buff.manual_paused) lines.push("Pausa manual ativa; clique em Play para retomar.");
    if (buff.in_city) lines.push("Na cidade os buffs ficam pausados; ataque monstros em campo.");
    else if (buff.paused_reason === "no_combat") lines.push("Clique em Play/Ataque um monstro para começar a contar.");
    else if (buff.paused_reason === "idle") lines.push("Sem ataques há 5 min; o tempo pausou até voltar a atacar.");
    info.textContent = lines.join("\n");
    if (playBtn) playBtn.disabled = !characterReady || (running && !buff.manual_paused);
    if (pauseBtn) pauseBtn.disabled = !characterReady || !running;
  }

  function renderBuffs(buffs) {
    renderBuffBox("beginner", buffs ? buffs.beginner : null);
    renderBuffBox("xmas", buffs ? buffs.xmas : null);
    const box = el("buffsMsg");
    if (!box) return;
    const online = buffs && buffs.online;
    const city = buffs && buffs.in_city;
    if (!buffs) {
      box.textContent = "";
    } else if (buffs.online === false) {
      box.textContent = "Personagem offline: buffs pausados; entre no jogo para controlar Play/Pause.";
    } else if (city) {
      box.textContent = "Cidade detectada: contagem pausada automaticamente. Vá para campo e bata em monstros para contar.";
    } else {
      box.textContent = "Em campo: ataque monstros para contar; 5 min sem atacar pausa o tempo.";
    }
  }

  async function toggleBuff(kind, action) {
    if (!state.character) {
      log("Entre com um personagem para controlar os buffs.", "warn");
      return;
    }
    try {
      const result = await api(
        "POST",
        `/characters/${enc(state.character)}/buffs/${kind}/${action}`,
      );
      const label = kind === "beginner" ? "Bênção de iniciante" : "Chapéu de Natal";
      const msg = `${label}: ${action === "pause" ? "pausado manualmente" : "play (retomar)"}.`;
      log(msg);
      el("buffsMsg").textContent = msg;
      if (result.buffs) {
        renderBuffs({ ...result.buffs, online: true });
        if (state.profile) state.profile.buffs = { ...result.buffs, online: true };
      }
      await refreshCharacterProfile();
    } catch (error) {
      el("buffsMsg").textContent = `Erro no buff: ${error.message}`;
      log(`Erro no buff: ${error.message}`, "error");
    }
  }

  async function refreshBuffs() {
    if (!state.character) {
      renderBuffs(null);
      return;
    }
    try {
      const data = await api("GET", `/characters/${enc(state.character)}/buffs`);
      if (state.profile) state.profile.buffs = data;
      renderBuffs(data);
      log("Buffs atualizados.");
    } catch (error) {
      log(`Erro ao atualizar buffs: ${error.message}`, "error");
    }
  }

  // -- combat -----------------------------------------------------------

  function renderCombatSkills() {
    const select = el("skillSelect");
    const previous = select.value;
    select.innerHTML = "";
    const basic = document.createElement("option");
    basic.value = "";
    basic.textContent = "Ataque básico (x1.0)";
    select.appendChild(basic);
    for (const skill of state.catalogSkills) {
      const option = document.createElement("option");
      option.value = String(skill.code);
      option.textContent =
        `${skill.name} · tier ${skill.tier} · x${Number(skill.damage_multiplier).toFixed(1)} · ` +
        `nv ${skill.level_required} · ${skill.cooldown_seconds}s`;
      select.appendChild(option);
    }
    if (previous && Array.from(select.options).some((opt) => opt.value === previous)) {
      select.value = previous;
    }
  }

  function renderSkillLearnOptions() {
    const select = el("learnSkillSelect");
    if (!select) return;
    const previous = select.value;
    select.innerHTML = "";
    for (const skill of state.catalogSkills) {
      const option = document.createElement("option");
      option.value = String(skill.code);
      option.textContent =
        `${skill.name} · tier ${skill.tier} · nv ${skill.level_required} · ` +
        `custo ${skill.sp_cost} SP · x${Number(skill.damage_multiplier).toFixed(1)}`;
      select.appendChild(option);
    }
    if (previous && Array.from(select.options).some((opt) => opt.value === previous)) {
      select.value = previous;
    }
  }

  function renderLearnedSkillSummary(ledgerSkills) {
    const btn = el("learnSkillBtn");
    if (!btn) return;
    btn.disabled = !state.character || !state.profile;
    renderSkillLearnOptions();
    if (!ledgerSkills || !ledgerSkills.skills) return;
    const learned = new Map(
      (ledgerSkills.skills || []).map((skill) => [Number(skill.code), skill]),
    );
    for (const option of Array.from(el("learnSkillSelect").options)) {
      const skill = learned.get(Number(option.value));
      if (skill) {
        option.textContent += ` · rank ${skill.rank}`;
      }
    }
  }

  async function learnSelectedSkill() {
    if (!state.character) {
      log("Entre com um personagem para aprender skills.", "warn");
      return;
    }
    const code = Number(el("learnSkillSelect").value);
    if (!Number.isFinite(code)) {
      log("Selecione uma skill para aprender.", "warn");
      return;
    }
    try {
      const result = await api(
        "POST",
        `/characters/${enc(state.character)}/skills/learn`,
        { code },
      );
      const message =
        `Skill aprendida: ${result.skill.name} rank ${result.skill.rank}/${result.skill.max_rank} ` +
        `(custo ${result.skill.sp_cost} SP, restam ${result.skills.skill_points} SP).`;
      log(message);
      el("skillMsg").textContent = message;
      el("skillMsg").className = "info";
      await refreshCharacterProfile();
    } catch (error) {
      el("skillMsg").textContent = `Erro ao aprender skill: ${error.message}`;
      el("skillMsg").className = "info bad";
      log(`Erro ao aprender skill: ${error.message}`, "error");
    }
  }

  async function loadSkillsCatalog() {
    try {
      const data = await api("GET", "/skills");
      state.catalogSkills = data.skills || [];
      renderCombatSkills();
      renderSkillLearnOptions();
    } catch (error) {
      log(`Falha ao carregar catálogo de skills: ${error.message}`, "warn");
    }
  }

  async function useInventoryItem(index) {
    if (!state.character || !state.profile) {
      log("Entre com um personagem para usar itens.", "warn");
      return;
    }
    const inventory = (state.profile.sheet && state.profile.sheet.inventory) || [];
    const item = inventory[index];
    if (!item) {
      log("Item do inventário não encontrado.", "warn");
      return;
    }
    try {
      const result = await api(
        "POST",
        `/characters/${enc(state.character)}/items/use`,
        { item_index: index },
      );
      const parts = [];
      if (result.restored.life) parts.push(`+${result.restored.life} vida`);
      if (result.restored.mana) parts.push(`+${result.restored.mana} mana`);
      if (result.restored.stamina) parts.push(`+${result.restored.stamina} stamina`);
      const message =
        `Usou ${result.item.name} (restam ${result.item.remaining}): ` +
        `${parts.join(" · ") || "vitais já estavam cheios"} · ` +
        `vida ${result.vitals.life}/${result.vitals.life_max} · ` +
        `mana ${result.vitals.mana}/${result.vitals.mana_max} · ` +
        `stamina ${result.vitals.stamina}/${result.vitals.stamina_max}`;
      log(message);
      if (typeof combatLog === "function") combatLog(message);
      state.playerHp = {
        life: Number(result.vitals.life) || 0,
        lifeMax: Math.max(1, Number(result.vitals.life_max) || 1),
      };
      refreshPlayerHpBar();
      await refreshCharacterProfile();
    } catch (error) {
      log(`Erro ao usar item: ${error.message}`, "error");
    }
  }

  async function usePotionFromCombat() {
    if (!state.profile) {
      log("Entre com um personagem para usar poção.", "warn");
      return;
    }
    const inventory = (state.profile.sheet && state.profile.sheet.inventory) || [];
    const index = inventory.findIndex((item) => item.usable);
    if (index < 0) {
      log("Nenhuma poção utilizável no inventário.", "warn");
      return;
    }
    await useInventoryItem(index);
  }

  function renderEnemyInfo() {
    const target = findCombatTarget();
    const info = el("enemyInfo");
    if (!target) {
      info.textContent = state.profile
        ? "Nenhum monstro selecionado neste mapa (use Spawnar ou troque de mapa)."
        : "Entre com um personagem e selecione um monstro.";
      el("enemyHpBar").style.width = "0%";
      el("playerHpBar").style.width = "100%";
      return;
    }
    const route = computeRoute(state.position, npcPos(target), speedValue());
    const pct = target.life_max > 0 ? (target.life / target.life_max) * 100 : 0;
    el("enemyHpBar").style.width = `${Math.max(0, Math.min(100, pct))}%`;
    const pending = (state.world.pending_respawns || []).find(
      (item) => Number(item.serial) === Number(target.serial),
    );
    info.textContent =
      `${target.name} #${target.serial} (0x${Number(target.serial).toString(16)})\n` +
      `Nível ${target.level} · HP ${target.life}/${target.life_max} (${pct.toFixed(0)}%)\n` +
      `Posição X ${fmt(target.position[0])} Y ${fmt(target.position[1])} Z ${fmt(target.position[2])}\n` +
      `Distância ${fmt(route.distance)} u · tempo ${fmtTime(route.seconds)}\n` +
      `Poder de ataque ${target.definition?.attack_power ?? "—"} · ` +
      `defesa ${target.definition?.defence ?? "—"} · ` +
      `respawn ${target.definition?.respawn_seconds ?? 0}s` +
      (pending ? `\nRespawn pendente em ${pending.respawn_at}` : "");
    const pctPlayer =
      state.playerHp.lifeMax > 0
        ? (state.playerHp.life / state.playerHp.lifeMax) * 100
        : 0;
    el("playerHpBar").style.width = `${Math.max(0, Math.min(100, pctPlayer))}%`;
  }

  function refreshPlayerHpBar() {
    const pct =
      state.playerHp.lifeMax > 0
        ? (state.playerHp.life / state.playerHp.lifeMax) * 100
        : 0;
    el("playerHpBar").style.width = `${Math.max(0, Math.min(100, pct))}%`;
  }

  async function attackSelected() {
    if (state.autoAttack.inFlight) return;
    if (!state.profile) {
      log("Entre com um personagem para lutar.", "warn");
      stopAutoAttack();
      return;
    }
    const target = findCombatTarget();
    if (!target) {
      log("Selecione um monstro no combo ou spawn um.", "warn");
      stopAutoAttack();
      return;
    }
    const header = (state.profile.sheet && state.profile.sheet.header) || {};
    const level = Number(header.level) || 1;
    const skillCode = el("skillSelect").value;
    const skill = state.catalogSkills.find(
      (item) => String(item.code) === skillCode,
    ) || null;
    const multiplier = skill ? Number(skill.damage_multiplier) || 1 : 1;
    const base = Math.max(1, 10 + level * 2 + Math.floor((Number(header.strength) || 0) / 4));
    const damage = Math.max(1, Math.round(base * multiplier));
    state.autoAttack.inFlight = true;
    try {
      let result;
      if (skill) {
        result = await api(
          "POST",
          `/characters/${enc(state.character)}/skills/use`,
          {
            code: Number(skill.code),
            target_serial: Number(target.serial),
            base_damage: base,
            now: Math.floor(Date.now() / 1000),
          },
        );
      } else {
        result = await api("POST", "/world/damage", {
          serial: Number(target.serial),
          amount: damage,
          now: Math.floor(Date.now() / 1000),
        });
      }
      const outcome = result.result;
      combatLog(
        `${state.character} usou ${skill ? skill.name : "Ataque básico"} em ${outcome.name}: ` +
        `${outcome.damage} de dano · HP restante ${outcome.life}` +
        (outcome.killed ? " · MORTO!" : "") +
        (result.skill ? ` · cooldown ${result.skill.cooldown_seconds}s` : ""),
      );
      if (!outcome.killed) {
        const atk = Number(target.definition?.attack_power) || 1;
        state.playerHp.life = Math.max(0, state.playerHp.life - Math.max(1, Math.round(atk / 2)));
        combatLog(`${outcome.name} contra-atacou (simulado): -${Math.max(1, Math.round(atk / 2))} HP.`);
        if (state.playerHp.life <= 0) {
          combatLog("Você caiu! Curando para continuar o teste...");
          state.playerHp.life = state.playerHp.lifeMax;
        }
      } else {
        state.combatSerial = null;
        log(`Monstro ${outcome.name} #${outcome.serial} derrotado.`);
      }
      refreshPlayerHpBar();
      await loadWorld();
      renderEnemyInfo();
      if (state.autoAttack.enabled && !findCombatTarget()) {
        const next = entitiesOnMap().find((npc) => npc.monster);
        if (next) {
          state.combatSerial = Number(next.serial);
          state.targetSerial = Number(next.serial);
          el("combatTargetSelect").value = String(next.serial);
          el("targetSelect").value = String(next.serial);
          renderEnemyInfo();
          drawMap();
        } else {
          log("Auto ataque: nenhum monstro disponível no mapa; desligando.", "warn");
          stopAutoAttack();
        }
      }
    } catch (error) {
      log(`Erro no ataque: ${error.message}`, "error");
      if (state.autoAttack.enabled && /cooldown|not learned|skill/i.test(error.message)) {
        stopAutoAttack();
        log("Auto ataque desligado por erro de skill.", "warn");
      }
    } finally {
      state.autoAttack.inFlight = false;
    }
  }

  function startAutoAttack() {
    if (state.autoAttack.enabled) return;
    state.autoAttack.enabled = true;
    combatLog(
      `Auto ataque ligado (${state.autoAttack.intervalMs} ms).`,
    );
    attackSelected();
    state.autoAttack.timer = window.setInterval(() => {
      if (state.autoAttack.enabled) attackSelected();
    }, state.autoAttack.intervalMs);
  }

  function stopAutoAttack() {
    const auto = state.autoAttack;
    auto.enabled = false;
    if (auto.timer) {
      window.clearInterval(auto.timer);
      auto.timer = null;
    }
    const checkbox = el("autoAttackCheck");
    if (checkbox && checkbox.checked) {
      checkbox.checked = false;
    }
  }

  function toggleAutoAttack(enabled) {
    if (enabled) startAutoAttack();
    else {
      stopAutoAttack();
      combatLog("Auto ataque desligado.");
    }
  }

  function healSimulated() {
    state.playerHp.life = state.playerHp.lifeMax;
    refreshPlayerHpBar();
    combatLog(`Vida restaurada (simulado): ${state.playerHp.life}/${state.playerHp.lifeMax}.`);
  }

  // -- admin ------------------------------------------------------------

  async function spawnSelected() {
    if (state.mapArea === null) {
      log("Selecione um mapa primeiro.", "warn");
      return;
    }
    const index = Number(el("spawnCatalogSelect").value);
    if (!Number.isFinite(index) || el("spawnCatalogSelect").value === "") {
      log("Nenhuma definição do catálogo selecionada.", "warn");
      return;
    }
    const xInput = el("spawnX").value.trim();
    const zInput = el("spawnZ").value.trim();
    const x = xInput === "" ? state.position.x : Number(xInput);
    const z = zInput === "" ? state.position.z : Number(zInput);
    if (!Number.isFinite(x) || !Number.isFinite(z)) {
      log("Coordenadas de spawn inválidas.", "warn");
      return;
    }
    try {
      const result = await api("POST", "/world/spawn", {
        index,
        position: [Math.round(x), state.position.y, Math.round(z)],
        area: state.mapArea,
      });
      log(`Spawn: ${result.npc.name} #${result.npc.serial} em (${fmt(x)}, ${fmt(state.position.y)}, ${fmt(z)}).`);
      await loadWorld();
    } catch (error) {
      log(`Erro no spawn: ${error.message}`, "error");
    }
  }

  async function despawnSelected() {
    const serial = state.combatSerial ?? state.targetSerial;
    if (serial === null || serial === undefined) {
      log("Selecione uma entidade para despawnar.", "warn");
      return;
    }
    try {
      await api("DELETE", `/world/npcs/${Number(serial)}`);
      log(`Entidade #${serial} removida do mundo.`);
      if (Number(serial) === Number(state.combatSerial)) state.combatSerial = null;
      if (Number(serial) === Number(state.targetSerial)) state.targetSerial = null;
      await loadWorld();
    } catch (error) {
      log(`Erro ao despawnar: ${error.message}`, "error");
    }
  }

  async function tickWorld() {
    try {
      const result = await api("POST", "/world/tick", {
        now: Math.floor(Date.now() / 1000),
      });
      log(`Tick do mundo executado (now=${result.now}).`);
      await loadWorld();
    } catch (error) {
      log(`Erro no tick: ${error.message}`, "error");
    }
  }

  async function respawnDue() {
    try {
      const result = await api("POST", "/world/respawn", {
        now: Math.floor(Date.now() / 1000),
      });
      log(`Respawn devidos: ${result.respawned.length} entidade(s).`);
      await loadWorld();
    } catch (error) {
      log(`Erro no respawn: ${error.message}`, "error");
    }
  }

  // -- admin preview observer -------------------------------------------

  function previewLogLine(text) {
    const preview = state.preview;
    preview.lines.push(text);
    if (preview.lines.length > 400) {
      preview.lines.splice(0, preview.lines.length - 400);
    }
    const box = el("previewEvents");
    box.textContent = preview.lines.join("\n");
    box.scrollTop = box.scrollHeight;
  }

  function resetPreviewStream() {
    const preview = state.preview;
    preview.trail = [];
    preview.events = [];
    preview.lines = [];
    preview.lastSeq = 0;
    preview.lastUpdate = null;
    el("previewEvents").textContent = "";
  }

  function previewEventText(event) {
    const time = Number(event.time)
      ? new Date(Number(event.time) * 1000).toLocaleTimeString("pt-BR")
      : "--:--:--";
    const labels = {
      enter: "ENTROU",
      leave: "SAIU",
      move: "MOVEU",
      area: "ÁREA",
      life: "VIDA",
      chat: "CHAT",
      command: "CMD",
      status: "STATUS",
      inventory: "INVENTÁRIO",
      party: "PARTY",
      trade: "TROCA",
    };
    const label = labels[event.type] || String(event.type || "EVENTO").toUpperCase();
    const who =
      `${event.name || "?"}#${event.serial}` +
      (event.account ? ` (conta ${event.account})` : "");
    const pos = Array.isArray(event.position)
      ? `pos(${event.position.join(",")})`
      : "";
    const parts = [`[${time}] ${label} ${who}`, `área ${event.area}`, pos];
    if (event.type === "life") {
      parts.push(`HP ${event.life}/${event.life_max}`);
    }
    if (event.text !== undefined && event.text !== null && event.text !== "") {
      parts.push(`"${event.text}"`);
    }
    return parts.filter(Boolean).join(" · ");
  }

  function previewDraw(player) {
    const canvas = el("previewCanvas");
    const ctx = canvas.getContext("2d");
    const width = canvas.width;
    const height = canvas.height;
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#070c18";
    ctx.fillRect(0, 0, width, height);
    if (!player) {
      ctx.fillStyle = "#93a0c7";
      ctx.font = "14px sans-serif";
      ctx.fillText(
        "Nenhum jogador online para acompanhar.",
        24,
        36,
      );
      return;
    }
    const area = Number(player.area);
    const entities = state.world.npcs.filter(
      (npc) => Number(npc.area) === area,
    );
    const trail = state.preview.trail || [];
    const positions = [
      player.position,
      ...trail.map((point) => point.position),
      ...entities.map((npc) => npc.position),
    ];
    let minX = Math.min(...positions.map((p) => Number(p[0])));
    let maxX = Math.max(...positions.map((p) => Number(p[0])));
    let minZ = Math.min(...positions.map((p) => Number(p[2])));
    let maxZ = Math.max(...positions.map((p) => Number(p[2])));
    if (minX === maxX) { minX -= 2000; maxX += 2000; }
    if (minZ === maxZ) { minZ -= 2000; maxZ += 2000; }
    const pad = 34;
    const scale = Math.min(
      (width - pad * 2) / (maxX - minX),
      (height - pad * 2) / (maxZ - minZ),
    );
    const drawW = (maxX - minX) * scale;
    const drawH = (maxZ - minZ) * scale;
    const ox = (width - drawW) / 2;
    const oy = (height - drawH) / 2;
    const toCanvas = (x, z) => ({
      cx: ox + (Number(x) - minX) * scale,
      cy: oy + (Number(z) - minZ) * scale,
    });
    ctx.strokeStyle = "rgba(38, 52, 92, 0.55)";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 8; i += 1) {
      const gx = ox + (drawW * i) / 8;
      ctx.beginPath();
      ctx.moveTo(gx, oy);
      ctx.lineTo(gx, oy + drawH);
      ctx.stroke();
      const gy = oy + (drawH * i) / 8;
      ctx.beginPath();
      ctx.moveTo(ox, gy);
      ctx.lineTo(ox + drawW, gy);
      ctx.stroke();
    }
    ctx.fillStyle = "#93a0c7";
    ctx.font = "12px monospace";
    ctx.fillText(`área ${area} · X →`, width - 130, height - 10);
    ctx.fillText("Z ↓", 10, 18);

    for (const npc of entities) {
      const pt = toCanvas(npc.position[0], npc.position[2]);
      ctx.fillStyle = npc.monster ? "rgba(255, 107, 107, .65)" : "rgba(93, 178, 255, .65)";
      ctx.beginPath();
      ctx.arc(pt.cx, pt.cy, npc.monster ? 3.5 : 3, 0, Math.PI * 2);
      ctx.fill();
    }

    if (trail.length >= 2) {
      ctx.strokeStyle = "rgba(199, 146, 234, .9)";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      trail.forEach((point, index) => {
        const pt = toCanvas(point.position[0], point.position[2]);
        if (index === 0) ctx.moveTo(pt.cx, pt.cy);
        else ctx.lineTo(pt.cx, pt.cy);
      });
      ctx.stroke();
    }
    for (const point of trail) {
      const pt = toCanvas(point.position[0], point.position[2]);
      ctx.fillStyle = "rgba(199, 146, 234, .75)";
      ctx.beginPath();
      ctx.arc(pt.cx, pt.cy, 2.2, 0, Math.PI * 2);
      ctx.fill();
    }
    const me = toCanvas(player.position[0], player.position[2]);
    ctx.fillStyle = "#6ef0a0";
    ctx.beginPath();
    ctx.arc(me.cx, me.cy, 7, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#0b1020";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#e6ecff";
    ctx.font = "bold 12px sans-serif";
    ctx.fillText(`${player.name} #${player.serial}`, me.cx + 10, me.cy + 4);
  }

  function previewInfoText(player, trail) {
    const lastTrail = trail.length ? trail[trail.length - 1] : null;
    const lastTime = lastTrail && Number(lastTrail.time)
      ? new Date(Number(lastTrail.time) * 1000).toLocaleTimeString("pt-BR")
      : "—";
    return (
      `Jogador: ${player.name} #${player.serial} (0x${Number(player.serial).toString(16)}) · ` +
      `conta ${player.account || "—"} · IP ${player.ip || "—"}\n` +
      `Nível ${player.level ?? "—"} · job ${player.job_code ?? "—"} · ` +
      `HP ${player.life ?? "—"}/${player.life_max ?? "—"} · estado ${player.state ?? "—"}\n` +
      `Área ${player.area} · posição X ${fmt(player.position[0])} Y ${fmt(player.position[1])} Z ${fmt(player.position[2])} · ` +
      `ângulo ${(player.angle || []).join(",")} · visíveis ${(player.visible || []).length}\n` +
      `Trilha: ${trail.length} ponto(s) · último movimento ${lastTime} · ` +
      `eventos recebidos: ${state.preview.events.length}`
    );
  }

  async function refreshPreview() {
    const preview = state.preview;
    if (preview.loading) return;
    preview.loading = true;
    try {
      const playersData = await api("GET", "/preview/players");
      const players = playersData.players || [];
      const select = el("previewPlayerSelect");
      select.innerHTML = "";
      if (!players.length) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "(nenhum jogador online)";
        select.appendChild(option);
      }
      for (const player of players) {
        const option = document.createElement("option");
        option.value = String(player.serial);
        option.textContent =
          `${player.name} #${player.serial} · conta ${player.account || "—"} · ` +
          `área ${player.area} · X ${player.position[0]} Z ${player.position[2]} · ` +
          `HP ${player.life}/${player.life_max}`;
        select.appendChild(option);
      }
      const exists = players.some(
        (player) => Number(player.serial) === Number(preview.serial),
      );
      if (!exists) {
        preview.serial = players.length ? Number(players[0].serial) : null;
        resetPreviewStream();
      }
      select.value = preview.serial === null ? "" : String(preview.serial);
      if (preview.serial === null) {
        el("previewInfo").textContent = "Nenhum jogador online para acompanhar.";
        el("previewEvents").textContent = preview.lines.join("\n");
        previewDraw(null);
        return;
      }
      const detail = await api(
        "GET",
        `/preview/players/${Number(preview.serial)}`,
      );
      const player = detail.player;
      preview.trail = detail.trail || [];
      const filter = preview.filter === "all"
        ? ""
        : `&serial=${Number(preview.serial)}`;
      const eventsData = await api(
        "GET",
        `/preview/events?after=${preview.lastSeq}&limit=200${filter}`,
      );
      preview.lastSeq = eventsData.last_seq ?? preview.lastSeq;
      for (const event of eventsData.events || []) {
        preview.events.push(event);
        previewLogLine(previewEventText(event));
      }
      if (preview.events.length > 500) {
        preview.events.splice(0, preview.events.length - 500);
      }
      preview.lastUpdate = new Date().toLocaleTimeString("pt-BR");
      el("previewInfo").textContent =
        previewInfoText(player, preview.trail) +
        `\nAtualizado em ${preview.lastUpdate}`;
      previewDraw(player);
    } catch (error) {
      el("previewInfo").textContent =
        `Falha no admin preview: ${error.message}`;
    } finally {
      preview.loading = false;
    }
  }

  async function previewSendMessage() {
    const preview = state.preview;
    if (preview.serial === null) {
      log("Selecione um jogador online para enviar mensagem.", "warn");
      return;
    }
    const input = el("previewMessageInput");
    const text = input.value.trim();
    if (!text) {
      log("Digite uma mensagem.", "warn");
      return;
    }
    try {
      await api(
        "POST",
        `/players/${Number(preview.serial)}/message`,
        { text },
      );
      previewLogLine(`[${new Date().toLocaleTimeString("pt-BR")}] >> mensagem enviada: "${text}"`);
      input.value = "";
      log(`Mensagem enviada ao jogador #${preview.serial}.`);
    } catch (error) {
      el("previewCmdOut").textContent = `Erro ao enviar mensagem: ${error.message}`;
      log(`Erro ao enviar mensagem: ${error.message}`, "error");
    }
  }

  async function previewSendAdminCommand() {
    const input = el("previewCommandInput");
    const command = input.value.trim();
    if (!command) {
      el("previewCmdOut").textContent = "Digite um comando GM (ex.: /where).";
      return;
    }
    el("previewCmdOut").textContent = "Executando comando admin...";
    try {
      const result = await api("POST", "/admin/command", { command });
      const response = result.response || result.lines?.join("\n") || "(sem resposta)";
      el("previewCmdOut").textContent = `Comando: ${command}\n${response}`;
      previewLogLine(
        `[${new Date().toLocaleTimeString("pt-BR")}] >> comando admin: ${command} -> ` +
        response.replace(/\n/g, " | "),
      );
      log(`Comando admin enviado: ${command}`);
      input.value = "";
      await refreshPreview();
    } catch (error) {
      el("previewCmdOut").textContent = `Erro no comando admin: ${error.message}`;
      log(`Erro no comando admin: ${error.message}`, "error");
    }
  }

  // -- event wiring -----------------------------------------------------

  function bindEvents() {
    el("refreshAll").addEventListener("click", refreshAll);
    el("refreshWorldBtn").addEventListener("click", refreshWorldNow);
    el("previewRefreshBtn").addEventListener("click", () => refreshPreview());
    el("clearLogBtn").addEventListener("click", () => {
      state.logs = [];
      el("logBox").textContent = "";
    });

    el("accountSelect").addEventListener("change", async (event) => {
      state.account = event.target.value || null;
      state.character = null;
      state.profile = null;
      renderProfile(null);
      await loadAccountCharacters();
    });
    el("characterSelect").addEventListener("change", (event) => {
      state.character = event.target.value || null;
      renderLoginSummary();
    });
    el("createAccountBtn").addEventListener("click", () => createAccount());
    el("createCharacterBtn").addEventListener("click", () => createCharacter());
    el("deleteCharacterBtn").addEventListener("click", () => deleteCharacter());
    el("loginBtn").addEventListener("click", () => loginCharacter());
    el("addStatBtn").addEventListener("click", () => addStatPoints());
    el("learnSkillBtn").addEventListener("click", () => learnSelectedSkill());
    el("usePotionBtn").addEventListener("click", () => usePotionFromCombat());
    el("buffsRefreshBtn").addEventListener("click", () => refreshBuffs());
    el("beginnerBuffPlayBtn").addEventListener("click", () => toggleBuff("beginner", "play"));
    el("beginnerBuffPauseBtn").addEventListener("click", () => toggleBuff("beginner", "pause"));
    el("xmasBuffPlayBtn").addEventListener("click", () => toggleBuff("xmas", "play"));
    el("xmasBuffPauseBtn").addEventListener("click", () => toggleBuff("xmas", "pause"));
    bindSocialEvents();

    el("mapSelect").addEventListener("change", (event) => {
      selectMap(event.target.value);
    });
    el("speedSelect").addEventListener("change", () => {
      speedValue();
      renderTargetInfo();
      renderEnemyInfo();
    });
    el("targetSelect").addEventListener("change", (event) => {
      state.targetSerial = event.target.value ? Number(event.target.value) : null;
      renderWorldTable();
      renderTargetInfo();
      renderEnemyInfo();
      drawMap();
    });
    el("goTargetBtn").addEventListener("click", () => {
      const target = findTarget();
      if (!target) {
        log("Selecione um destino válido.", "warn");
        return;
      }
      startWalkTo(npcPos(target), target.name);
    });
    el("stopWalkBtn").addEventListener("click", () => stopWalk());
    el("interactBtn").addEventListener("click", () => {
      const npc = nearestNpcInRange();
      if (!npc) {
        log(
          `Nenhum NPC ao alcance (até ${fmt(TALK_RADIUS)} u). ` +
          "Selecione o NPC como destino e clique em Ir até o selecionado.",
          "warn",
        );
        return;
      }
      state.lastAutoNpc = Number(npc.serial);
      openNpcModal(npc);
    });
    el("modalClose").addEventListener("click", () => closeNpcModal());
    el("npcModal").addEventListener("click", (event) => {
      if (event.target === el("npcModal")) closeNpcModal();
    });
    el("walkCoordsBtn").addEventListener("click", () => {
      const x = Number(el("coordX").value);
      const z = Number(el("coordZ").value);
      if (!Number.isFinite(x) || !Number.isFinite(z)) {
        log("Informe X e Z numéricos.", "warn");
        return;
      }
      startWalkTo({ x, y: state.position.y, z }, `X=${Math.round(x)} Z=${Math.round(z)}`);
    });
    el("goCenterBtn").addEventListener("click", () => {
      const map = currentMap();
      if (!map || !Array.isArray(map.center)) {
        log("Mapa sem centro conhecido.", "warn");
        return;
      }
      startWalkTo(
        { x: map.center[0], y: 0, z: map.center[2] },
        `centro de ${map.name}`,
      );
    });

    el("combatTargetSelect").addEventListener("change", (event) => {
      state.combatSerial = event.target.value ? Number(event.target.value) : null;
      if (state.combatSerial !== null) state.targetSerial = state.combatSerial;
      el("targetSelect").value = state.targetSerial === null ? "" : String(state.targetSerial);
      renderWorldTable();
      renderTargetInfo();
      renderEnemyInfo();
      drawMap();
    });
    el("attackBtn").addEventListener("click", () => attackSelected());
    el("healBtn").addEventListener("click", () => healSimulated());
    el("autoAttackCheck").addEventListener("change", (event) => {
      toggleAutoAttack(event.target.checked);
    });
    el("refreshCombatBtn").addEventListener("click", async () => {
      await loadWorld();
      log("Lista de monstros atualizada.");
    });

    el("previewPlayerSelect").addEventListener("change", (event) => {
      state.preview.serial = event.target.value ? Number(event.target.value) : null;
      resetPreviewStream();
      refreshPreview();
    });
    el("previewFilter").addEventListener("change", (event) => {
      state.preview.filter = event.target.value;
      resetPreviewStream();
      refreshPreview();
    });
    el("previewSendMsgBtn").addEventListener("click", () => previewSendMessage());
    el("previewAdminBtn").addEventListener("click", () => previewSendAdminCommand());

    el("spawnBtn").addEventListener("click", () => spawnSelected());
    el("despawnBtn").addEventListener("click", () => despawnSelected());
    el("tickBtn").addEventListener("click", () => tickWorld());
    el("respawnBtn").addEventListener("click", () => respawnDue());

    el("mapCanvas").addEventListener("click", (event) => {
      const canvas = el("mapCanvas");
      const rect = canvas.getBoundingClientRect();
      const { scaleX, scaleY } = canvasPointTransform(canvas);
      const cx = (event.clientX - rect.left) * scaleX;
      const cy = (event.clientY - rect.top) * scaleY;
      const view = state.view;
      if (!view || !view.scale) return;
      const x = Math.round(view.minX + (cx - view.ox) / view.scale);
      const z = Math.round(view.minZ + (cy - view.oy) / view.scale);
      el("coordX").value = String(x);
      el("coordZ").value = String(z);
      startWalkTo({ x, y: state.position.y, z }, `ponto do mapa (${x}, ${z})`);
    });

    window.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && state.modalOpen) {
        closeNpcModal();
        return;
      }
      if (!MOVE_KEYS.has(event.key)) return;
      if (state.modalOpen) return;
      const tag = (event.target && event.target.tagName) || "";
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      if (document.activeElement && document.activeElement !== document.body) return;
      event.preventDefault();
      const speed = speedValue();
      const step = speed > 0 ? Math.max(256, Math.round(speed * 0.04)) : 4096;
      if (event.key === "ArrowUp" || event.key === "w" || event.key === "W") {
        manualMove(0, -step);
      } else if (event.key === "ArrowDown" || event.key === "s" || event.key === "S") {
        manualMove(0, step);
      } else if (event.key === "ArrowLeft" || event.key === "a" || event.key === "A") {
        manualMove(-step, 0);
      } else if (event.key === "ArrowRight" || event.key === "d" || event.key === "D") {
        manualMove(step, 0);
      }
    });
  }

  function fillOnlineSelect(select, players) {
    const previous = select.value;
    select.innerHTML = "";
    if (!players.length) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "(nenhum jogador online)";
      select.appendChild(option);
      return;
    }
    for (const player of players) {
      const option = document.createElement("option");
      option.value = String(player.serial);
      option.textContent =
        `${player.name} #${player.serial} · nível ${player.level} · ` +
        `área ${player.area} · HP ${player.life}/${player.life_max}`;
      select.appendChild(option);
    }
    if (previous && Array.from(select.options).some((opt) => opt.value === previous)) {
      select.value = previous;
    }
  }

  async function refreshSocial() {
    if (document.hidden) return;
    try {
      const [playersData, partiesData, tradesData] = await Promise.all([
        api("GET", "/players"),
        api("GET", "/parties"),
        api("GET", "/trades"),
      ]);
      const players = playersData.players || [];
      const actorSelect = el("socialActorSelect");
      const targetSelect = el("socialTargetSelect");
      fillOnlineSelect(actorSelect, players);
      fillOnlineSelect(targetSelect, players);
      if (
        players.length > 1 &&
        actorSelect.value &&
        targetSelect.value === actorSelect.value
      ) {
        const other = players.find(
          (player) => String(player.serial) !== actorSelect.value,
        );
        if (other) targetSelect.value = String(other.serial);
      }
      const lines = [];
      const parties = partiesData.parties || [];
      const invites = partiesData.invites || [];
      lines.push(
        parties.length
          ? `Parties: ${parties
              .map((party) => `líder #${party.master} [${party.members.join(", ")}]`)
              .join(" · ")}`
          : "Parties: nenhuma",
      );
      if (invites.length) {
        lines.push(
          `Convites pendentes: ${invites
            .map((invite) => `#${invite.inviter} → #${invite.target}`)
            .join(" · ")}`,
        );
      }
      const pairs = tradesData.pairs || [];
      const pending = tradesData.pending || [];
      lines.push(
        pairs.length
          ? `Trocas ativas: ${pairs
              .map((pair) => `#${pair.first} ↔ #${pair.second}`)
              .join(" · ")}`
          : "Trocas ativas: nenhuma",
      );
      if (pending.length) {
        lines.push(
          `Pedidos de troca: ${pending
            .map((pair) => `#${pair.requester} → #${pair.target}`)
            .join(" · ")}`,
        );
      }
      el("socialInfo").textContent = lines.join("\n");
    } catch (error) {
      el("socialInfo").textContent = `Social indisponível: ${error.message}`;
    }
  }

  function socialSerials(requireTarget = true) {
    const actor = Number(el("socialActorSelect").value);
    const target = Number(el("socialTargetSelect").value);
    if (!Number.isFinite(actor) || !el("socialActorSelect").value) {
      throw new Error("selecione o jogador A");
    }
    if (requireTarget && (!Number.isFinite(target) || !el("socialTargetSelect").value)) {
      throw new Error("selecione o jogador B");
    }
    return { actor, target };
  }

  async function socialRequest(label, path, body, describe) {
    try {
      const payload = typeof body === "function" ? body() : body;
      const result = await api("POST", path, payload);
      const message = describe(result);
      el("socialMsg").textContent = message;
      el("socialMsg").className = "info";
      log(message);
      await refreshSocial();
      await refreshPreview();
      return true;
    } catch (error) {
      el("socialMsg").textContent = `Erro (${label}): ${error.message}`;
      el("socialMsg").className = "info bad";
      log(`Erro (${label}): ${error.message}`, "error");
      return false;
    }
  }

  function bindSocialEvents() {
    el("partyInviteBtn").addEventListener("click", () =>
      socialRequest(
        "convite party",
        "/parties/invite",
        () => {
          const { actor, target } = socialSerials();
          return { inviter: actor, target };
        },
        (result) =>
          `Convite de party enviado: #${result.invite.inviter} → #${result.invite.target}.`,
      ),
    );
    el("partyAcceptBtn").addEventListener("click", () =>
      socialRequest(
        "aceitar party",
        "/parties/accept",
        () => {
          const { actor, target } = socialSerials();
          return { inviter: target, target: actor };
        },
        (result) =>
          `Party de #${result.party.master}: membros ${result.party.members.join(", ")}.`,
      ),
    );
    el("partyLeaveBtn").addEventListener("click", () =>
      socialRequest(
        "sair da party",
        "/parties/leave",
        () => ({ serial: socialSerials(false).actor }),
        (result) =>
          result.disbanded
            ? `Party desfeita; membros restantes: ${result.remaining.join(", ") || "nenhum"}.`
            : `Saiu da party; restam ${result.remaining.join(", ")}.`,
      ),
    );
    el("partyKickBtn").addEventListener("click", () =>
      socialRequest(
        "expulsar da party",
        "/parties/kick",
        () => {
          const { actor, target } = socialSerials();
          return { master: actor, target };
        },
        (result) =>
          `Expulso da party; membros restantes: ${result.party.members.join(", ")}.`,
      ),
    );
    el("partyTransferBtn").addEventListener("click", () =>
      socialRequest(
        "transferir líder",
        "/parties/transfer",
        () => {
          const { actor, target } = socialSerials();
          return { master: actor, target };
        },
        (result) =>
          `Liderança transferida: novo líder #${result.party.master}.`,
      ),
    );
    el("partyChatBtn").addEventListener("click", async () => {
      const text = el("partyChatInput").value;
      const ok = await socialRequest(
        "chat party",
        "/parties/chat",
        () => ({ serial: socialSerials(false).actor, text }),
        (result) => `Chat de party enviado para ${result.sent} membro(s).`,
      );
      if (ok && el("partyChatInput").value === text) {
        el("partyChatInput").value = "";
      }
    });
    el("tradeRequestBtn").addEventListener("click", () =>
      socialRequest(
        "pedir troca",
        "/trades/request",
        () => {
          const { actor, target } = socialSerials();
          return { sender: actor, target };
        },
        (result) =>
          `Troca solicitada: #${result.pending.requester} → #${result.pending.target}.`,
      ),
    );
    el("tradeAcceptBtn").addEventListener("click", () =>
      socialRequest(
        "aceitar troca",
        "/trades/accept",
        () => {
          const { actor, target } = socialSerials();
          return { acceptor: actor, requester: target };
        },
        (result) =>
          `Troca aceita entre #${result.pair.first} e #${result.pair.second}.`,
      ),
    );
    el("tradeConfirmBtn").addEventListener("click", () =>
      socialRequest(
        "confirmar troca",
        "/trades/confirm",
        () => {
          const { actor, target } = socialSerials();
          return { sender: actor, target };
        },
        (result) =>
          `Troca confirmada entre #${result.pair.first} e #${result.pair.second}.`,
      ),
    );
    el("tradeCancelBtn").addEventListener("click", () =>
      socialRequest(
        "cancelar troca",
        "/trades/cancel",
        () => ({ serial: socialSerials(false).actor }),
        (result) =>
          `Troca cancelada com #${result.peer}` +
          (result.cancelled_pair ? " (par ativo desfeito)." : " (pedido pendente removido)."),
      ),
    );
  }

  async function refreshAll() {
    await refreshStatus();
    await loadMaps();
    await loadSkillsCatalog();
    await loadCatalog();
    await loadWorld();
    await loadAccounts();
    renderProfile(state.profile);
    updatePositionDisplay();
    drawMap();
    await refreshPreview();
    await refreshSocial();
    log("Tudo atualizado.");
  }

  async function init() {
    bindEvents();
    renderProfile(null);
    renderCombatSkills();
    syncPositionInputs();
    updatePositionDisplay();
    drawMap();
    log("Cliente simples iniciado; consumindo /api/game.");
    await refreshStatus();
    await Promise.all([loadMaps(), loadSkillsCatalog(), loadAccounts(), loadCatalog()]);
    if (state.mapArea !== null) {
      el("mapSelect").value = String(state.mapArea);
      await activateMap(state.mapArea);
    }
    await loadWorld();
    await refreshPreview();
    await refreshSocial();
    log("Pronto. Selecione conta/personagem e entre, ou use o mapa e o combate.");
    window.setInterval(refreshStatus, STATUS_INTERVAL_MS);
    window.setInterval(async () => {
      if (!state.refreshingWorld) {
        await loadWorld();
      }
    }, WORLD_REFRESH_MS);
    window.setInterval(() => {
      if (!document.hidden) refreshPreview();
    }, 1000);
    window.setInterval(() => {
      if (!document.hidden) refreshSocial();
    }, 4000);
    window.setInterval(() => {
      pollCharacterProfile();
    }, 5000);
  }

  window.addEventListener("DOMContentLoaded", () => {
    init().catch((error) => {
      log(`Falha na inicialização: ${error.message}`, "error");
    });
  });
})();
