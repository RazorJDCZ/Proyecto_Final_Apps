const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

let config;
let restaurant = {
  stock: {},
  stock_initial: {},
  daily_plan: { published: false, service: "Cena", published_revision: null },
  orders: {},
  events: [],
  revision: 0,
};
let cluster = {};
let faults = {};
let cart = {};
let scenarioBusy = false;
let activeScenarioRun = null;
let renderedScenarioEvents = 0;
let latestScenarioJob = null;
let lastScenarioPauseId = null;
let lastScenarioSceneSeq = null;
let scenarioContinuePending = false;
let stockDraftDirty = false;
let activeCategory = "all";
let searchQuery = "";
let kitchenStation = "all";

const foodCourses = ["appetizer", "main", "dessert"];
const labels = {
  manager: "Manager",
  waiter: "Estación de mesero",
  kitchen: "Pase de cocina",
  spectator: "Centro de observación",
  appetizer: "Entradas",
  main: "Platos fuertes",
  dessert: "Postres",
  beverage: "Bebidas",
  antipasti: "Antipasti",
  pasta: "Pasta e risotto",
  secondi: "Secondi",
  dolci: "Dolci",
  vini: "Vinos",
  cocktails: "Aperitivi",
  analcolici: "Sin alcohol y café",
  hot: "Línea caliente",
  cold: "Línea fría",
  pastry: "Pastelería",
  bar: "Bar",
  queued: "En cola",
  preparing: "Preparando",
  ready: "Listo",
  served: "Entregado",
};

const suggestedStock = {
  carpaccio: 10,
  polpo: 8,
  ravioli_aragosta: 8,
  risotto_funghi: 12,
  osso_buco: 10,
  branzino: 8,
  bistecca: 6,
  tiramisu: 14,
  barolo: 4,
  brunello: 4,
  prosecco: 8,
};

const scenarioDefinitions = {
  normal: { code: "OK", title: "Operación normal", short: "Las once operaciones, sin fallas.", focus: "Flujo completo" },
  replica: { code: "R1", title: "Caída de réplica", short: "Un seguidor se desconecta, vuelve y recupera el log.", focus: "Recuperación" },
  leader: { code: "LD", title: "Failover del líder", short: "Dos clientes disputan la última botella durante una elección.", focus: "Concurrencia" },
  particion: { code: "PX", title: "Partición de red", short: "Mayoría y minoría muestran capacidades distintas.", focus: "Disponibilidad" },
  limite: { code: "!!", title: "Límite del modelo", short: "Sin mayoría, el cliente no conoce el resultado final.", focus: "Seguridad" },
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
  return payload;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;",
  })[char]);
}

function toast(message, error = false) {
  const node = document.createElement("div");
  node.className = `toast${error ? " error" : ""}`;
  node.textContent = message;
  $("#toast-region").append(node);
  setTimeout(() => node.remove(), 4200);
}

function money(value) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(value);
}

function dateLabel() {
  return new Intl.DateTimeFormat("es-EC", { weekday: "long", day: "numeric", month: "long" }).format(new Date());
}

function pageIntro(kicker, title, description) {
  return `<section class="page-intro" id="overview"><div class="intro-copy"><p class="eyebrow">${kicker}</p><h2>${title}</h2><p>${description}</p></div><div class="date-lockup"><span>Servicio de hoy</span><strong>${escapeHtml(dateLabel())}</strong></div></section>`;
}

function metric(id, label, icon, sub) {
  return `<article class="metric"><div class="metric-label"><span>${label}</span><span class="metric-icon">${icon}</span></div><strong id="${id}">—</strong><small>${sub}</small></article>`;
}

function setupIdentity() {
  const details = {
    manager: ["Administración", "Inventario y servicio"],
    waiter: ["Sala", "Comandas y tiempos"],
    kitchen: ["Operaciones", "Pase y preparación"],
    spectator: ["Defensa", "Escenarios distribuidos"],
  }[config.role];
  $("#role-kicker").textContent = details[0];
  $("#station-name").textContent = config.station;
  $("#station-detail").textContent = details[1];
  $("#header-eyebrow").textContent = `${labels[config.role]} · Osteria Sierra`;
  $("#header-title").textContent = config.role === "manager" ? "Control de servicio" : config.role === "waiter" ? "Sala y comandas" : config.role === "kitchen" ? "Pase de cocina" : "Observación en vivo";

  const nav = {
    manager: [["OV", "Resumen", "overview"], ["ST", "Disponibilidad", "availability-section"], ["OR", "Comandas", "orders-section"]],
    waiter: [["ME", "Carta", "menu-section"], ["CO", "Comanda", "cart-section"], ["MS", "Mis mesas", "tables-section"]],
    kitchen: [["PA", "Pase", "kitchen-board"], ["EV", "Actividad", "activity-section"]],
    spectator: [["SC", "Escenarios", "scenario-picker"], ["EV", "En vivo", "scenario-stage"], ["RS", "Resultado", "scenario-verdict"]],
  }[config.role];
  $("#role-nav").innerHTML = nav.map(([icon, label, target], index) => `<button class="nav-link ${index === 0 ? "active" : ""}" data-scroll="${target}" type="button"><span class="nav-icon">${icon}</span><span>${label}</span></button>`).join("");
  $$('[data-scroll]').forEach(button => button.onclick = () => {
    document.getElementById(button.dataset.scroll)?.scrollIntoView({ behavior: "smooth", block: "start" });
    $$('.nav-link').forEach(item => item.classList.toggle("active", item === button));
  });
}

function setupTerminalDrawer() {
  const drawer = $("#terminal-drawer");
  const host = location.hostname;
  const names = {
    manager: ["MG", "Manager", "Stock y operación"],
    waiter_1: ["M1", "Mesero 1", "Terminal de sala"],
    waiter_2: ["M2", "Mesero 2", "Terminal de sala"],
    waiter_3: ["M3", "Mesero 3", "Terminal de sala"],
    kitchen: ["CK", "Cocina", "Pase y bar"],
    spectator: ["SP", "Espectador", "Defensa y escenarios"],
  };
  $("#terminal-links").innerHTML = Object.entries(config.terminals).map(([name, port]) => {
    const [icon, title, detail] = names[name];
    return `<a class="terminal-link" href="${location.protocol}//${host}:${port}"><span class="terminal-link-icon">${icon}</span><span><strong>${title}</strong><small>${detail}</small></span><span>:${port}</span></a>`;
  }).join("");
  const open = () => { drawer.hidden = false; };
  const close = () => { drawer.hidden = true; };
  $("#terminal-menu").onclick = open;
  $("#drawer-close").onclick = close;
  $("#drawer-backdrop").onclick = close;
}

function renderShell() {
  setupIdentity();
  setupTerminalDrawer();
  if (config.role === "manager") $("#app").innerHTML = managerShell();
  if (config.role === "waiter") $("#app").innerHTML = waiterShell();
  if (config.role === "kitchen") $("#app").innerHTML = kitchenShell();
  if (config.role === "spectator") $("#app").innerHTML = spectatorShell();
  bindActions();
}

function managerShell() {
  const limited = config.menu.filter(item => item.limited);
  const kitchenItems = limited.filter(item => item.category !== "vini");
  const cellarItems = limited.filter(item => item.category === "vini");
  return `${pageIntro("Dirección de operaciones", "Una apertura impecable comienza aquí", "Define la disponibilidad del día y supervisa el inventario, las comandas y la salud del servicio distribuido.")}
    <section id="availability-section" class="service-setup">
      <div><span class="section-kicker">Apertura de turno</span><h3>Publica la disponibilidad diaria</h3><p>Las cantidades se aplican juntas en una única operación linearizable. Los meseros verán inmediatamente qué especiales y botellas pueden vender.</p></div>
      <div class="service-setup-actions">
        <div class="field-compact"><label for="service-select">Servicio</label><select id="service-select"><option>Cena</option><option>Almuerzo</option><option>Brunch</option></select></div>
        <button id="preset-stock" class="button ghost" type="button">Cargar sugeridos</button>
        <button id="publish-stock" class="button primary" type="button">Publicar disponibilidad</button>
      </div>
    </section>

    <section class="metrics">
      ${metric("metric-configured", "Especiales configurados", "ST", "De 11 artículos limitados")}
      ${metric("metric-sold", "Unidades vendidas", "VD", "Reservadas en comandas")}
      ${metric("metric-orders", "Comandas abiertas", "OR", "En el servicio actual")}
      ${metric("metric-cluster", "Réplicas disponibles", "CL", "Mayoría requerida: 2")}
    </section>

    <div class="grid-main">
      <section class="panel">
        <header class="panel-header"><div><h3>Disponibilidad del día</h3><p>Planificado, vendido y restante para cada producto limitado.</p></div><button id="reset-button" class="button danger small" type="button">Reiniciar jornada</button></header>
        <div class="panel-body">
          ${stockSection("Especiales de cocina", "Platos con producción limitada", kitchenItems)}
          ${stockSection("Bodega limitada", "Botellas contadas para el servicio", cellarItems)}
        </div>
      </section>
      <aside class="stack">
        <section class="panel"><header class="panel-header"><div><h3>Estado del plan</h3><p>Publicación atómica</p></div></header><div class="panel-body"><div id="plan-summary" class="plan-summary draft">Aún no se publicó una disponibilidad para este turno.</div></div></section>
        <section class="panel"><header class="panel-header"><div><h3>Salud del clúster</h3><p>Término, rol y revisión aplicada.</p></div></header><div id="cluster-list" class="panel-body cluster-list"></div></section>
        <section class="panel"><header class="panel-header"><div><h3>Actividad reciente</h3><p>Eventos confirmados por mayoría.</p></div></header><div id="activity-list" class="panel-body activity-list"></div></section>
      </aside>
    </div>

    <section id="orders-section" class="panel my-tables"><header class="panel-header"><div><h3>Comandas del servicio</h3><p>Vista consolidada de todas las estaciones de sala.</p></div></header><div id="manager-orders" class="panel-body order-list"><div class="empty">Todavía no hay comandas.</div></div></section>`;
}

function stockSection(title, subtitle, items) {
  return `<section class="stock-section"><div class="stock-section-head"><div><h4>${title}</h4><span>${subtitle}</span></div><span>${items.length} productos</span></div><div class="stock-planner">${items.map(stockRow).join("")}</div></section>`;
}

function stockRow(item) {
  return `<article class="stock-row" data-stock-row="${item.id}"><span class="food-glyph ${item.category}">${item.glyph}</span><div><h5>${escapeHtml(item.name)}</h5><div class="stock-meta"><span>Plan: <b id="planned-${item.id}">0</b></span><span>Vendidas: <b id="sold-${item.id}">0</b></span><span>Quedan: <b id="remaining-${item.id}">0</b></span></div><div id="progress-${item.id}" class="progress"><span style="width:0%"></span></div></div><div class="stock-quantity"><button class="step-button" data-stock-step="-1" data-stock-id="${item.id}" type="button" aria-label="Restar ${escapeHtml(item.name)}">−</button><input id="stock-${item.id}" class="stock-input" type="number" min="0" max="999" value="0" aria-label="Cantidad diaria de ${escapeHtml(item.name)}"><button class="step-button" data-stock-step="1" data-stock-id="${item.id}" type="button" aria-label="Sumar ${escapeHtml(item.name)}">+</button></div></article>`;
}

function scenarioCard(name) {
  const scenario = scenarioDefinitions[name];
  return `<button class="scenario-card spectator-scenario-card" data-scenario="${name}" type="button"><span class="scenario-code">${scenario.code}</span><span class="scenario-focus">${scenario.focus}</span><h4>${scenario.title}</h4><p>${scenario.short}</p><strong>Iniciar demostración</strong></button>`;
}

function spectatorShell() {
  return `${pageIntro("Centro de observación", "La defensa, narrada en vivo", "Ejecuta cada escenario y observa clientes, réplicas, fallas, elecciones, operaciones y verificaciones sin depender de una salida de terminal.")}
    <section id="scenario-picker" class="spectator-picker">
      <header class="spectator-picker-head"><div><span class="section-kicker">Guion de la defensa</span><h3>Elige una demostración</h3><p>Cada botón ejecuta una prueba real contra las tres réplicas y conserva su historial.</p></div><div class="spectator-legend"><span><i class="legend-dot safe"></i>Disponible</span><span><i class="legend-dot danger"></i>Falla inyectada</span><span><i class="legend-dot leader"></i>Líder</span></div></header>
      <div class="guided-mode"><div><span class="guided-mode-icon">PA</span><div><strong>Modo guiado para exposición</strong><p>La ejecución se detiene en los momentos importantes para que expliques qué pasó antes de continuar.</p></div></div><label class="guided-switch" for="guided-mode"><input id="guided-mode" type="checkbox" checked><span></span><b>Pausas activas</b></label></div>
      <div class="scenario-grid spectator-grid">${Object.keys(scenarioDefinitions).map(scenarioCard).join("")}</div>
    </section>

    <section id="scenario-stage" class="panel spectator-stage is-idle">
      <header class="spectator-stage-head">
        <div><span id="scenario-stage-kicker" class="section-kicker">Esperando escenario</span><h3 id="scenario-stage-title">Todo listo para comenzar</h3><p id="scenario-stage-description">Selecciona una demostración. El panel mostrará cada operación y cada cambio del clúster conforme ocurren.</p></div>
        <div class="scenario-runtime"><span id="scenario-runtime-dot"></span><strong id="scenario-runtime-status">En espera</strong><small id="scenario-runtime-clock">00:00.0</small></div>
      </header>
      <div class="scenario-progress"><span id="scenario-progress-bar"></span></div>
      <section id="scenario-teaching-pause" class="teaching-pause" hidden aria-live="polite">
        <div class="teaching-pause-head"><span class="pause-badge">Pausa para explicar</span><span id="teaching-pause-number">Checkpoint</span></div>
        <h4 id="teaching-pause-title"></h4>
        <p id="teaching-pause-happened" class="pause-summary"></p>
        <div class="teaching-pause-grid"><article><span>Por qué importa</span><p id="teaching-pause-meaning"></p></article><article><span>Qué ocurrirá después</span><p id="teaching-pause-next"></p></article></div>
        <div class="teaching-pause-actions"><span>La ejecución está realmente detenida en este punto.</span><button id="continue-scenario" class="button primary" type="button">Continuar demostración</button></div>
      </section>
      <div class="spectator-metrics">
        ${metric("spectator-events", "Pasos narrados", "EV", "Eventos recibidos")}
        ${metric("spectator-operations", "Operaciones", "OP", "Solicitudes completadas")}
        ${metric("spectator-nodes", "Réplicas visibles", "CL", "Estado observado")}
        ${metric("spectator-term", "Periodo actual", "TM", "Elección más reciente")}
      </div>
      <div class="spectator-layout">
        <div class="experiment-canvas">
          <section id="current-scene" class="current-scene"><span class="scene-index">Ahora</span><div><h4>Clúster preparado</h4><p>Tres réplicas esperan la primera operación.</p></div></section>
          <section class="topology-card" aria-label="Topología del experimento">
            <header><div><span class="section-kicker">Topología en vivo</span><h4>Clientes y réplicas</h4></div><span id="topology-mode" class="chip active">Red saludable</span></header>
            <div class="topology-clients"><span id="topology-client-a" class="topology-client">Cliente A</span><span class="topology-router">HTTP</span><span id="topology-client-b" class="topology-client">Cliente B</span></div>
            <div class="topology-bus"><span></span></div>
            <div class="topology-replicas">
              <article id="topology-n1" class="topology-node unknown"><span class="node-orbit"></span><strong>N1</strong><small>Sin datos</small><em>—</em></article>
              <article id="topology-n2" class="topology-node unknown"><span class="node-orbit"></span><strong>N2</strong><small>Sin datos</small><em>—</em></article>
              <article id="topology-n3" class="topology-node unknown"><span class="node-orbit"></span><strong>N3</strong><small>Sin datos</small><em>—</em></article>
            </div>
            <div id="partition-banner" class="partition-banner" hidden>La red está dividida: solo la mayoría puede confirmar escrituras.</div>
          </section>
        </div>
        <section class="experiment-feed-panel">
          <header><div><span class="section-kicker">Narración del experimento</span><h4>Qué está ocurriendo</h4></div><span id="feed-count" class="chip">0 pasos</span></header>
          <div id="scenario-feed" class="scenario-feed"><div class="feed-empty"><span>SP</span><strong>Los eventos aparecerán aquí</strong><p>No es una simulación visual: cada paso proviene de la ejecución real.</p></div></div>
        </section>
      </div>
    </section>

    <section id="scenario-verdict" class="panel scenario-verdict" hidden>
      <header class="verdict-head"><div><span class="section-kicker">Resultado verificable</span><h3 id="verdict-title">Ejecución terminada</h3><p id="verdict-subtitle"></p></div><span id="verdict-badge" class="verdict-badge">Pendiente</span></header>
      <div id="verdict-checks" class="verdict-checks"></div>
      <div class="verdict-grid"><section><h4>Estado final</h4><div id="verdict-state" class="verdict-state"></div></section><section><h4>Costo observado</h4><div id="verdict-costs" class="cost-bars"></div></section></div>
      <details class="technical-evidence"><summary>Ver evidencia técnica completa</summary><pre id="verdict-raw"></pre></details>
    </section>`;
}

function waiterShell() {
  const categories = ["all", "antipasti", "pasta", "secondi", "dolci", "vini", "cocktails", "analcolici"];
  return `${pageIntro("Terminal de sala", "La carta completa, sin perder el ritmo", "Explora cocina y bebidas, arma la comanda por mesa y deja que el clúster reserve cada especial antes de prometerlo al comensal.")}
    <div id="service-ribbon" class="service-ribbon"><div><strong>Disponibilidad pendiente</strong><span> El manager todavía no publica el turno.</span></div><span>Lectura local · revisión <b id="ribbon-revision">0</b></span></div>
    <section class="metrics">
      ${metric("metric-leader", "Líder del servicio", "LD", "Ordena las modificaciones")}
      ${metric("metric-revision", "Revisión local", "RV", "Lectura eventualmente consistente")}
      ${metric("metric-my-orders", "Mis mesas abiertas", "MS", config.station)}
      ${metric("metric-available", "Especiales disponibles", "SP", "Con al menos una unidad")}
    </section>
    <div class="waiter-layout">
      <section id="menu-section" class="panel">
        <header class="panel-header"><div><h3>Carta del servicio</h3><p>28 opciones de cocina, vinos, aperitivos y bebidas.</p></div></header>
        <div class="catalog-toolbar"><div class="search-field"><input id="menu-search" type="search" placeholder="Buscar plato, vino o ingrediente" aria-label="Buscar en la carta"></div><div class="category-tabs">${categories.map(category => `<button class="filter-chip ${category === "all" ? "active" : ""}" data-category="${category}" type="button">${category === "all" ? "Todo" : labels[category]}</button>`).join("")}</div></div>
        <div id="menu-grid" class="menu-grid"></div>
      </section>
      <aside class="stack">
        <section id="cart-section" class="panel cart-panel"><header class="panel-header"><div><h3>Nueva comanda</h3><p>${escapeHtml(config.station)}</p></div><span id="cart-count" class="chip wine">0 ítems</span></header><div class="panel-body">
          <div class="form-row"><div class="field"><label for="table">Mesa</label><select id="table"><option value="">Selecciona</option>${Array.from({length: 24}, (_, index) => `<option value="${index + 1}">Mesa ${index + 1}</option>`).join("")}</select></div><div class="field"><label for="guest-count">Comensales</label><input id="guest-count" type="number" min="1" max="20" value="2"></div></div>
          <div class="field"><label for="notes">Notas de cocina</label><textarea id="notes" placeholder="Alergias, puntos de cocción o indicaciones"></textarea></div>
          <div id="course-summary" class="course-summary"></div><div id="cart-lines" class="cart-lines"></div><div class="cart-total"><span>Total estimado</span><strong id="cart-total">$0</strong></div>
          <button id="submit-order" class="button primary wide" type="button">Confirmar y enviar comanda</button>
        </div></section>
      </aside>
    </div>
    <section id="tables-section" class="panel my-tables"><header class="panel-header"><div><h3>Mis mesas activas</h3><p>Libera el siguiente tiempo cuando los comensales estén listos.</p></div></header><div id="waiter-orders" class="panel-body order-list"></div></section>`;
}

function kitchenShell() {
  const filters = [["all", "Todo el pase"], ["hot", "Línea caliente"], ["cold", "Línea fría"], ["pastry", "Pastelería"], ["bar", "Bar y bebidas"]];
  return `${pageIntro("Expo y producción", "Cada ticket en su momento exacto", "Bebidas y primer tiempo entran automáticamente; fuertes y postres aparecen cuando sala los libera.")}
    <section class="expo-banner"><div><span class="section-kicker">Pase abierto</span><h3>Cocina y bar sincronizados</h3><p>Los cambios de estado son confirmados por mayoría antes de reflejarse en todas las estaciones.</p></div><div id="expo-clock" class="expo-clock">--:--</div></section>
    <section class="metrics">
      ${metric("metric-tickets", "Productos activos", "TK", "En las tres etapas")}
      ${metric("metric-queued", "Esperando inicio", "CL", "Tickets en cola")}
      ${metric("metric-preparing", "En preparación", "PR", "Cocina y bar trabajando")}
      ${metric("metric-ready", "Listos para sala", "OK", "Esperando entrega")}
    </section>
    <div class="kitchen-toolbar"><div><p class="eyebrow" style="margin:0">Filtro de estación</p></div><div class="filter-tabs">${filters.map(([value,label]) => `<button class="filter-chip ${value === "all" ? "active" : ""}" data-kitchen-filter="${value}" type="button">${label}</button>`).join("")}</div></div>
    <section id="kitchen-board" class="kitchen-board">${kitchenColumn("queued", "En cola")}${kitchenColumn("preparing", "Preparando")}${kitchenColumn("ready", "Listo para sala")}</section>
    <section id="activity-section" class="panel my-tables"><header class="panel-header"><div><h3>Notificaciones del servicio</h3><p>Nuevas comandas, tiempos liberados y platos listos.</p></div></header><div id="activity-list" class="panel-body activity-list"></div></section>`;
}

function kitchenColumn(status, title) {
  return `<section class="kitchen-column"><header class="kitchen-column-head"><h3>${title}</h3><span id="count-${status}" class="ticket-count">0</span></header><div id="tickets-${status}"></div></section>`;
}

function bindActions() {
  if (config.role === "manager") {
    $$('[data-stock-step]').forEach(button => button.onclick = () => stepStock(button.dataset.stockId, Number(button.dataset.stockStep)));
    $$('.stock-input').forEach(input => input.oninput = () => { stockDraftDirty = true; updateDraftSummary(); });
    $("#preset-stock").onclick = loadSuggestedStock;
    $("#publish-stock").onclick = publishDailyStock;
    $("#reset-button").onclick = async () => {
      const result = await command("reset_demo", {});
      if (result?.accepted) stockDraftDirty = false;
    };
  }
  if (config.role === "waiter") {
    $("#menu-search").oninput = event => { searchQuery = event.target.value.trim().toLowerCase(); renderMenuGrid(); };
    $$('[data-category]').forEach(button => button.onclick = () => {
      activeCategory = button.dataset.category;
      $$('[data-category]').forEach(item => item.classList.toggle("active", item === button));
      renderMenuGrid();
    });
    $("#submit-order").onclick = submitOrder;
    renderMenuGrid();
    renderCart();
  }
  if (config.role === "kitchen") {
    $$('[data-kitchen-filter]').forEach(button => button.onclick = () => {
      kitchenStation = button.dataset.kitchenFilter;
      $$('[data-kitchen-filter]').forEach(item => item.classList.toggle("active", item === button));
      updateKitchen();
    });
    updateClock();
    setInterval(updateClock, 1000);
  }
  if (config.role === "spectator") {
    $$('[data-scenario]').forEach(button => button.onclick = () => runScenario(button.dataset.scenario));
    $("#continue-scenario").onclick = continueScenario;
  }
}

async function command(op, args) {
  try {
    const response = await api("/api/command", { method: "POST", body: JSON.stringify({ op, args }) });
    if (!response.ok) throw new Error(response.error || "La réplica no respondió.");
    const result = response.result;
    toast(result.message, !result.accepted);
    await refresh();
    return result;
  } catch (error) {
    toast(error.message, true);
    return null;
  }
}

function stepStock(itemId, delta) {
  const input = $(`#stock-${itemId}`);
  input.value = Math.max(0, Math.min(999, Number(input.value || 0) + delta));
  stockDraftDirty = true;
  updateDraftSummary();
}

function loadSuggestedStock() {
  Object.entries(suggestedStock).forEach(([itemId, quantity]) => {
    const input = $(`#stock-${itemId}`);
    if (input) input.value = quantity;
  });
  stockDraftDirty = true;
  updateDraftSummary();
  toast("Cantidades sugeridas cargadas. Revísalas y publícalas.");
}

async function publishDailyStock() {
  const stocks = {};
  config.menu.filter(item => item.limited).forEach(item => { stocks[item.id] = Number($(`#stock-${item.id}`).value || 0); });
  const result = await command("configure_daily_stock", { service: $("#service-select").value, stocks });
  if (result?.accepted) stockDraftDirty = false;
}

function updateDraftSummary() {
  const summary = $("#plan-summary");
  if (!summary) return;
  const inputs = $$('.stock-input').map(input => Number(input.value || 0));
  const configured = inputs.filter(value => value > 0).length;
  const total = inputs.reduce((sum, value) => sum + value, 0);
  summary.className = "plan-summary draft";
  summary.innerHTML = `<strong>Borrador sin publicar</strong><br>${configured} productos configurados · ${total} unidades planificadas. Pulsa “Publicar disponibilidad” para replicar el plan.`;
}

function menuCard(item) {
  const qty = cart[item.id] || 0;
  const available = item.limited ? restaurant.stock[item.id] ?? 0 : null;
  const isOut = item.limited && available <= 0;
  const stockText = item.limited ? (available > 0 ? `${available} disponibles` : "Agotado") : "Disponible";
  return `<article class="menu-card"><div class="dish-art ${item.category}"><span class="dish-monogram">${item.glyph}</span><span class="dish-category">${labels[item.category]}</span></div><div class="menu-card-body"><div class="menu-card-title"><h4>${escapeHtml(item.name)}</h4><span class="price">${money(item.price)}</span></div><p>${escapeHtml(item.description)}</p><div class="menu-tags">${item.tags.map(tag => `<span class="menu-tag">${escapeHtml(tag)}</span>`).join("")}</div><div class="card-footer"><span class="availability ${isOut ? "out" : available !== null && available <= 3 ? "low" : ""}">${stockText}</span><div class="qty-controls"><button data-cart-step="-1" data-item-id="${item.id}" type="button" aria-label="Quitar ${escapeHtml(item.name)}">−</button><strong>${qty}</strong><button data-cart-step="1" data-item-id="${item.id}" type="button" aria-label="Agregar ${escapeHtml(item.name)}" ${isOut ? "disabled" : ""}>+</button></div></div></div></article>`;
}

function renderMenuGrid() {
  const grid = $("#menu-grid");
  if (!grid) return;
  const items = config.menu.filter(item => {
    const categoryOk = activeCategory === "all" || item.category === activeCategory;
    const haystack = `${item.name} ${item.description} ${item.tags.join(" ")}`.toLowerCase();
    return categoryOk && (!searchQuery || haystack.includes(searchQuery));
  });
  grid.innerHTML = items.length ? items.map(menuCard).join("") : '<div class="empty">No encontramos productos con esos filtros.</div>';
  $$('[data-cart-step]', grid).forEach(button => button.onclick = () => changeQty(button.dataset.itemId, Number(button.dataset.cartStep)));
}

function changeQty(itemId, delta) {
  const item = config.menu.find(entry => entry.id === itemId);
  const next = Math.max(0, Math.min(20, (cart[itemId] || 0) + delta));
  const available = item.limited ? restaurant.stock[itemId] ?? 0 : 20;
  if (delta > 0 && next > available) {
    toast("La lectura local no muestra más unidades disponibles.", true);
    return;
  }
  if (next) cart[itemId] = next; else delete cart[itemId];
  renderMenuGrid();
  renderCart();
}

function renderCart() {
  const lines = $("#cart-lines");
  if (!lines) return;
  const entries = Object.entries(cart);
  lines.innerHTML = entries.length ? entries.map(([id, qty]) => {
    const item = config.menu.find(entry => entry.id === id);
    return `<div class="cart-line"><span>${escapeHtml(item.name)}<small>${labels[item.course]} · ${qty} × ${money(item.price)}</small></span><strong>${money(item.price * qty)}</strong></div>`;
  }).join("") : '<div class="empty">Agrega platos y bebidas desde la carta.</div>';
  $("#cart-total").textContent = money(entries.reduce((sum, [id, qty]) => sum + config.menu.find(item => item.id === id).price * qty, 0));
  $("#cart-count").textContent = `${entries.reduce((sum, [, qty]) => sum + qty, 0)} ítems`;
  const courseCounts = {};
  entries.forEach(([id, qty]) => {
    const course = config.menu.find(item => item.id === id).course;
    courseCounts[course] = (courseCounts[course] || 0) + qty;
  });
  $("#course-summary").innerHTML = Object.entries(courseCounts).map(([course, qty]) => `<span class="chip ${course === "beverage" ? "wine" : "active"}">${labels[course]} · ${qty}</span>`).join("");
}

async function submitOrder() {
  const table = $("#table").value;
  const items = Object.entries(cart).map(([menu_id, qty]) => ({ menu_id, qty }));
  if (!table || !items.length) return toast("Selecciona una mesa y al menos un producto.", true);
  const result = await command("submit_order", {
    order_id: `ORD-${Date.now().toString(36).toUpperCase()}`,
    table,
    waiter: config.station,
    guest_count: Number($("#guest-count").value || 2),
    notes: $("#notes").value,
    items,
  });
  if (result?.accepted) {
    cart = {};
    $("#notes").value = "";
    renderMenuGrid();
    renderCart();
  }
}

function nextCourse(order) {
  const present = foodCourses.filter(course => order.items.some(item => item.course === course));
  const released = order.released_courses.filter(course => foodCourses.includes(course));
  return present[released.length] || null;
}

async function fireCourse(orderId, course) {
  await command("fire_course", { order_id: orderId, course });
}

async function moveTicket(orderId, lineId, status) {
  await command("mark_item", { order_id: orderId, line_id: lineId, status });
}

function formatRuntime(milliseconds) {
  const totalTenths = Math.max(0, Math.floor(milliseconds / 100));
  const minutes = String(Math.floor(totalTenths / 600)).padStart(2, "0");
  const seconds = String(Math.floor(totalTenths % 600 / 10)).padStart(2, "0");
  return `${minutes}:${seconds}.${totalTenths % 10}`;
}

function scenarioEventIcon(kind) {
  return ({ phase: "IN", invoke: "→", redirect: "RD", complete: "OK", timeout: "TO", fault: "!!", recovery: "RC", concurrency: "2×", checkpoint: "CP", pause: "PA", resume: "CO", verification: "✓", error: "X" })[kind] || "EV";
}

function scenarioMeta(meta = {}) {
  const labelsByKey = { op: "Operación", client: "Cliente", node: "Nodo", redirect: "Nuevo líder", latency_ms: "Latencia", revision: "Revisión", course: "Tiempo", delay_ms: "Demora", accepted: "Aceptada" };
  return Object.entries(meta).filter(([key, value]) => labelsByKey[key] && value !== null && value !== undefined).map(([key, value]) => {
    const display = key.endsWith("_ms") ? `${value} ms` : typeof value === "boolean" ? (value ? "Sí" : "No") : value;
    return `<span><b>${labelsByKey[key]}</b>${escapeHtml(display)}</span>`;
  }).join("");
}

function appendScenarioEvents(events) {
  const feed = $("#scenario-feed");
  if (!feed) return;
  if (renderedScenarioEvents === 0 && events.length) feed.innerHTML = "";
  for (const event of events.slice(renderedScenarioEvents)) {
    const article = document.createElement("article");
    article.className = `feed-event ${event.kind}`;
    article.innerHTML = `<span class="feed-event-icon">${scenarioEventIcon(event.kind)}</span><div class="feed-event-copy"><div class="feed-event-time">Paso ${event.seq} · +${(event.at_ms / 1000).toFixed(1)} s</div><h5>${escapeHtml(event.title)}</h5><p>${escapeHtml(event.detail)}</p><div class="feed-event-meta">${scenarioMeta(event.meta)}</div></div>`;
    feed.append(article);
  }
  renderedScenarioEvents = events.length;
  $("#feed-count").textContent = `${events.length} ${events.length === 1 ? "paso" : "pasos"}`;
  feed.scrollTop = feed.scrollHeight;
}

function renderScenarioTopology(job) {
  const snapshots = job.events.filter(event => event.cluster);
  const snapshot = snapshots.length ? snapshots[snapshots.length - 1] : { cluster, faults };
  const observedCluster = snapshot.cluster || cluster;
  const observedFaults = snapshot.faults || {};
  const paused = new Set(observedFaults.paused || []);
  const partitioned = Array.isArray(observedFaults.partition) && observedFaults.partition.length > 1;
  const delayed = Object.keys(observedFaults.delay_ms || {}).length > 0;
  ["n1", "n2", "n3"].forEach(name => {
    const node = $(`#topology-${name}`);
    const status = observedCluster[name];
    const unavailable = !status || paused.has(name);
    node.className = `topology-node ${unavailable ? "offline" : status.role || "unknown"}`;
    $("small", node).textContent = unavailable ? "Sin respuesta" : status.role === "leader" ? "Líder" : "Seguidor";
    $("em", node).textContent = unavailable ? "—" : `T${status.term} · R${status.revision}`;
  });
  const banner = $("#partition-banner");
  banner.hidden = !partitioned;
  const mode = $("#topology-mode");
  mode.className = `chip ${partitioned || paused.size ? "danger-chip" : delayed ? "warning-chip" : "active"}`;
  mode.textContent = partitioned ? "Red particionada" : paused.size >= 2 ? "Sin mayoría" : paused.size ? "Réplica caída" : delayed ? "Mensajes retrasados" : "Red saludable";
  const last = job.events[job.events.length - 1];
  const concurrent = last?.kind === "concurrency";
  $("#topology-client-a").classList.toggle("active", ["invoke", "complete", "timeout", "concurrency"].includes(last?.kind));
  $("#topology-client-b").classList.toggle("active", concurrent);
}

function renderScenarioVerdict(job) {
  const panel = $("#scenario-verdict");
  panel.hidden = false;
  const result = job.result;
  if (!result) {
    $("#verdict-title").textContent = "La demostración no pudo completarse";
    $("#verdict-subtitle").textContent = job.error || "No se recibió un resultado verificable.";
    $("#verdict-badge").className = "verdict-badge failed";
    $("#verdict-badge").textContent = "Revisar";
    $("#verdict-checks").innerHTML = "";
    $("#verdict-state").innerHTML = '<div class="empty">No hay estado final disponible.</div>';
    $("#verdict-costs").innerHTML = "";
    $("#verdict-raw").textContent = job.error || "";
    return;
  }
  const check = result.checker || {};
  const passed = Boolean(result.ok && check.passed);
  $("#verdict-title").textContent = passed ? "Sin violaciones" : "La evidencia requiere revisión";
  $("#verdict-subtitle").textContent = `${result.history} · ${check.operations || 0} operaciones · ${check.responses || 0} respuestas confirmadas · ${check.final_reads || 0} lecturas finales`;
  $("#verdict-badge").className = `verdict-badge ${passed ? "passed" : "failed"}`;
  $("#verdict-badge").textContent = passed ? "APROBADO" : "REVISAR";
  const checks = [
    ["Linearizability", check.linearizable, "Las escrituras pueden ordenarse como una ejecución secuencial válida."],
    ["Convergencia", check.converged, "Las tres réplicas terminaron con el mismo estado."],
    ["Un líder por periodo", check.single_leader, "No se observaron dos líderes en el mismo término."],
  ];
  $("#verdict-checks").innerHTML = checks.map(([title, ok, detail]) => `<article class="verdict-check ${ok ? "pass" : "fail"}"><span>${ok ? "✓" : "×"}</span><div><strong>${title}</strong><small>${detail}</small></div></article>`).join("");
  const state = result.final_state || {};
  const revisions = Object.entries(result.final_revisions || {}).map(([node, revision]) => `<span><b>${node.toUpperCase()}</b> revisión ${revision ?? "—"}</span>`).join("");
  $("#verdict-state").innerHTML = `<div class="final-revisions">${revisions}</div><div class="state-facts"><span><b>${state.orders ?? 0}</b> comandas</span><span><b>${state.events ?? 0}</b> eventos</span><span><b>${state.remaining_barolo ?? "—"}</b> Barolo restante</span><span><b>${state.revision ?? "—"}</b> revisión final</span></div>`;
  const costs = check.costs || [];
  const maxLatency = Math.max(1, ...costs.map(item => item.p50_ms || 0));
  $("#verdict-costs").innerHTML = costs.length ? costs.map(item => `<div class="cost-row"><div><strong>${escapeHtml(item.operation)}</strong><span>${item.p50_ms !== null ? `${item.p50_ms} ms p50` : item.no_response ? "Sin respuesta" : "Sin latencia"}</span></div><span class="cost-track"><i style="width:${item.p50_ms !== null ? Math.max(5, item.p50_ms / maxLatency * 100) : 5}%"></i></span></div>`).join("") : '<div class="empty">No se registraron costos.</div>';
  $("#verdict-raw").textContent = result.check || "";
  panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderScenarioPause(job) {
  const panel = $("#scenario-teaching-pause");
  const pause = job.status === "paused" ? job.pause : null;
  if (!pause) {
    panel.hidden = true;
    return;
  }
  const isNew = pause.id !== lastScenarioPauseId;
  if (isNew) {
    lastScenarioPauseId = pause.id;
    scenarioContinuePending = false;
  }
  panel.hidden = false;
  $("#teaching-pause-number").textContent = `Checkpoint ${pause.number}`;
  $("#teaching-pause-title").textContent = pause.title;
  $("#teaching-pause-happened").textContent = pause.happened;
  $("#teaching-pause-meaning").textContent = pause.meaning;
  $("#teaching-pause-next").textContent = pause.next_step;
  const button = $("#continue-scenario");
  button.disabled = scenarioContinuePending;
  button.textContent = scenarioContinuePending ? "Continuando…" : "Continuar demostración";
  if (isNew) panel.scrollIntoView({ behavior: "smooth", block: "center" });
}

async function continueScenario() {
  const pause = latestScenarioJob?.pause;
  if (!activeScenarioRun || !pause || scenarioContinuePending) return;
  scenarioContinuePending = true;
  renderScenarioPause(latestScenarioJob);
  try {
    await api("/api/scenario/continue", {
      method: "POST",
      body: JSON.stringify({ run_id: activeScenarioRun, pause_id: pause.id }),
    });
  } catch (error) {
    scenarioContinuePending = false;
    renderScenarioPause(latestScenarioJob);
    toast(error.message, true);
  }
}

function renderScenarioJob(job) {
  latestScenarioJob = job;
  const running = job.status === "running";
  const paused = job.status === "paused";
  const active = running || paused;
  $("#scenario-runtime-clock").textContent = formatRuntime(job.elapsed_ms || 0);
  $("#spectator-events").textContent = job.events.length;
  $("#spectator-operations").textContent = job.events.filter(event => ["complete", "timeout"].includes(event.kind)).length;
  const snapshots = job.events.filter(event => event.cluster);
  const observed = snapshots.length ? snapshots[snapshots.length - 1].cluster : cluster;
  const statuses = Object.values(observed || {}).filter(Boolean);
  const leader = statuses.find(status => status.role === "leader");
  $("#spectator-nodes").textContent = statuses.length;
  $("#spectator-term").textContent = leader ? `T${leader.term}` : "—";
  appendScenarioEvents(job.events);
  renderScenarioTopology(job);
  renderScenarioPause(job);
  const last = job.events[job.events.length - 1];
  const currentScene = $("#current-scene");
  if (last && last.seq !== lastScenarioSceneSeq) {
    lastScenarioSceneSeq = last.seq;
    currentScene.innerHTML = `<span class="scene-index">Paso ${last.seq}</span><div><h4>${escapeHtml(last.title)}</h4><p>${escapeHtml(last.detail)}</p></div>`;
    currentScene.classList.remove("scene-pulse");
    if (!paused) requestAnimationFrame(() => currentScene.classList.add("scene-pulse"));
  } else if (paused) {
    currentScene.classList.remove("scene-pulse");
  }
  $("#scenario-runtime-status").textContent = paused ? "Pausa explicativa" : running ? "Ejecutando" : job.status === "complete" ? "Completado" : "Detenido";
  $("#scenario-runtime-dot").className = paused ? "paused" : running ? "running" : job.status === "complete" ? "complete" : "failed";
  $("#scenario-progress-bar").className = paused ? "paused" : running ? "running" : job.status === "complete" ? "complete" : "failed";
  if (!active) renderScenarioVerdict(job);
}

async function pollScenario(runId) {
  while (scenarioBusy && activeScenarioRun === runId) {
    const job = await api(`/api/scenario/status?run_id=${encodeURIComponent(runId)}`);
    renderScenarioJob(job);
    if (!["running", "paused"].includes(job.status)) return job;
    await new Promise(resolve => setTimeout(resolve, 420));
  }
  return null;
}

async function runScenario(name) {
  if (scenarioBusy) return;
  const definition = scenarioDefinitions[name];
  scenarioBusy = true;
  latestScenarioJob = null;
  renderedScenarioEvents = 0;
  lastScenarioPauseId = null;
  lastScenarioSceneSeq = null;
  scenarioContinuePending = false;
  $$('[data-scenario]').forEach(button => { button.disabled = true; button.classList.toggle("selected", button.dataset.scenario === name); });
  $("#guided-mode").disabled = true;
  $("#scenario-feed").innerHTML = '<div class="feed-empty loading"><span>···</span><strong>Conectando con el laboratorio</strong><p>Preparando la primera observación del clúster.</p></div>';
  $("#scenario-verdict").hidden = true;
  $("#scenario-stage").classList.remove("is-idle");
  $("#scenario-stage-kicker").textContent = definition.focus;
  $("#scenario-stage-title").textContent = definition.title;
  $("#scenario-stage-description").textContent = definition.short;
  $("#scenario-runtime-status").textContent = "Iniciando";
  $("#scenario-runtime-dot").className = "running";
  $("#scenario-progress-bar").className = "running";
  $("#scenario-stage").scrollIntoView({ behavior: "smooth", block: "start" });
  try {
    const started = await api("/api/scenario/start", { method: "POST", body: JSON.stringify({ name, guided: $("#guided-mode").checked }) });
    activeScenarioRun = started.id;
    const finished = await pollScenario(started.id);
    if (finished) toast(finished.status === "complete" ? "Demostración verificada sin violaciones." : "La demostración necesita revisión.", finished.status !== "complete");
    await refresh();
  } catch (error) {
    toast(error.message, true);
    $("#scenario-runtime-status").textContent = "Error";
    $("#scenario-runtime-dot").className = "failed";
    $("#current-scene").innerHTML = `<span class="scene-index">Error</span><div><h4>No se pudo iniciar</h4><p>${escapeHtml(error.message)}</p></div>`;
  } finally {
    scenarioBusy = false;
    activeScenarioRun = null;
    $("#guided-mode").disabled = false;
    $$('[data-scenario]').forEach(button => { button.disabled = false; button.classList.remove("selected"); });
  }
}

function updateGlobal() {
  const statuses = Object.values(cluster).filter(Boolean);
  const leader = Object.entries(cluster).find(([, status]) => status?.role === "leader");
  const healthy = statuses.length >= 2 && Boolean(leader);
  const sync = $("#sync-pill");
  sync.classList.toggle("online", healthy);
  $("strong", sync).textContent = healthy ? `Sincronizado · T${leader[1].term}` : "Servicio degradado";
  $("#mini-term").textContent = leader ? `T${leader[1].term}` : "—";
  $("#mini-nodes").innerHTML = Object.entries(cluster).map(([, status]) => `<span class="mini-node ${status?.role || ""}"></span>`).join("");
  const plan = restaurant.daily_plan || { published: false, service: "Cena" };
  const pill = $("#service-pill");
  pill.textContent = config.role === "spectator" ? "Modo defensa" : plan.published ? `${plan.service} · publicado` : "Turno sin publicar";
  pill.classList.toggle("published", config.role === "spectator" || plan.published);
}

function updateSpectatorIdle() {
  if (scenarioBusy || latestScenarioJob || !$("#scenario-stage")) return;
  const statuses = Object.values(cluster).filter(Boolean);
  const leader = statuses.find(status => status.role === "leader");
  setText("spectator-events", 0);
  setText("spectator-operations", 0);
  setText("spectator-nodes", statuses.length);
  setText("spectator-term", leader ? `T${leader.term}` : "—");
  renderScenarioTopology({ events: [] });
}

function setText(id, value) {
  const node = $(`#${id}`);
  if (node) node.textContent = value;
}

function updateManager() {
  const limited = config.menu.filter(item => item.limited);
  const initial = restaurant.stock_initial || {};
  const available = restaurant.stock || {};
  const configured = limited.filter(item => (initial[item.id] || 0) > 0).length;
  const sold = limited.reduce((sum, item) => sum + Math.max(0, (initial[item.id] || 0) - (available[item.id] || 0)), 0);
  const openOrders = Object.values(restaurant.orders || {}).filter(order => order.status === "open");
  setText("metric-configured", configured);
  setText("metric-sold", sold);
  setText("metric-orders", openOrders.length);
  setText("metric-cluster", Object.values(cluster).filter(Boolean).length);
  if (!stockDraftDirty) {
    limited.forEach(item => {
      const input = $(`#stock-${item.id}`);
      if (input && document.activeElement !== input) input.value = initial[item.id] || 0;
    });
    const service = $("#service-select");
    if (service && restaurant.daily_plan?.service) service.value = restaurant.daily_plan.service;
  }
  limited.forEach(item => {
    const planned = initial[item.id] || 0;
    const remaining = available[item.id] || 0;
    const itemSold = Math.max(0, planned - remaining);
    setText(`planned-${item.id}`, planned);
    setText(`sold-${item.id}`, itemSold);
    setText(`remaining-${item.id}`, remaining);
    const progress = $(`#progress-${item.id}`);
    if (progress) {
      const percentage = planned ? Math.max(0, Math.min(100, remaining / planned * 100)) : 0;
      $("span", progress).style.width = `${percentage}%`;
      progress.classList.toggle("low", planned > 0 && percentage <= 30);
    }
  });
  const summary = $("#plan-summary");
  if (summary && !stockDraftDirty) {
    const plan = restaurant.daily_plan || {};
    summary.className = `plan-summary${plan.published ? "" : " draft"}`;
    summary.innerHTML = plan.published
      ? `<strong>${escapeHtml(plan.service)} publicado</strong><br>${configured} productos limitados · ${limited.reduce((sum,item) => sum + (initial[item.id] || 0),0)} unidades planificadas · revisión ${plan.published_revision}.`
      : "Aún no se publicó una disponibilidad para este turno.";
  }
  $("#cluster-list").innerHTML = Object.entries(cluster).map(([name, status]) => status
    ? `<div class="cluster-node"><span class="node-ring ${status.role}"></span><div><strong>${name.toUpperCase()} · ${status.role}</strong><span>Revisión ${status.revision} · commit ${status.commit_index}</span></div><strong>T${status.term}</strong></div>`
    : `<div class="cluster-node"><span class="node-ring"></span><div><strong>${name.toUpperCase()}</strong><span>Sin respuesta</span></div><strong>—</strong></div>`).join("");
  renderActivity();
  const orders = Object.values(restaurant.orders || {}).sort((a,b) => b.created_revision - a.created_revision);
  $("#manager-orders").innerHTML = orders.length ? orders.map(orderCard).join("") : '<div class="empty">Todavía no hay comandas.</div>';
}

function orderCard(order) {
  const totalItems = order.items.reduce((sum,item) => sum + item.qty,0);
  return `<article class="order-card"><div class="order-card-head"><div><h4>Mesa ${escapeHtml(order.table)} · ${escapeHtml(order.order_id)}</h4><p>${escapeHtml(order.waiter)} · ${order.guest_count || 2} comensales · ${totalItems} productos</p></div><span class="chip ${order.status === "open" ? "active" : ""}">${escapeHtml(order.status)}</span></div><div class="chip-row">${["beverage",...foodCourses].filter(course => order.items.some(item => item.course === course)).map(course => `<span class="chip ${order.released_courses.includes(course) ? course === "beverage" ? "wine" : "active" : ""}">${labels[course]}</span>`).join("")}</div></article>`;
}

function renderActivity() {
  const target = $("#activity-list");
  if (!target) return;
  const events = [...(restaurant.events || [])].reverse().slice(0,12);
  target.innerHTML = events.length ? events.map(event => `<article class="event"><p>${escapeHtml(event.message)}</p><small>Revisión ${event.revision} · ${escapeHtml(event.kind)}</small></article>`).join("") : '<div class="empty">No hay eventos confirmados.</div>';
}

function updateWaiter() {
  const leader = Object.entries(cluster).find(([,status]) => status?.role === "leader");
  const openOrders = Object.values(restaurant.orders || {}).filter(order => order.status === "open" && order.waiter === config.station);
  const availableSpecials = config.menu.filter(item => item.limited && (restaurant.stock[item.id] || 0) > 0).length;
  setText("metric-leader", leader ? leader[0].toUpperCase() : "Sin líder");
  setText("metric-revision", restaurant.revision ?? 0);
  setText("metric-my-orders", openOrders.length);
  setText("metric-available", availableSpecials);
  setText("ribbon-revision", restaurant.revision ?? 0);
  const ribbon = $("#service-ribbon");
  const plan = restaurant.daily_plan || {};
  if (ribbon) {
    $("strong", ribbon).textContent = plan.published ? `${plan.service} publicado` : "Disponibilidad pendiente";
    $("span", ribbon).textContent = plan.published ? ` ${availableSpecials} especiales disponibles para vender.` : " El manager todavía no publica el turno.";
  }
  renderMenuGrid();
  $("#waiter-orders").innerHTML = openOrders.length ? openOrders.sort((a,b) => b.created_revision-a.created_revision).map(order => {
    const next = nextCourse(order);
    return `<article class="order-card"><div class="order-card-head"><div><h4>Mesa ${escapeHtml(order.table)}</h4><p>${escapeHtml(order.order_id)} · ${order.guest_count || 2} comensales</p></div><span class="chip active">Abierta</span></div><div class="chip-row">${order.released_courses.map(course => `<span class="chip ${course === "beverage" ? "wine" : "active"}">${labels[course]}</span>`).join("")}</div>${next ? `<button class="button secondary small" style="margin-top:11px" data-fire-order="${order.order_id}" data-fire-course="${next}" type="button">Liberar ${labels[next].toLowerCase()}</button>` : '<p>Todos los tiempos fueron liberados.</p>'}</article>`;
  }).join("") : '<div class="empty">No tienes mesas abiertas en esta estación.</div>';
  $$('[data-fire-order]').forEach(button => button.onclick = () => fireCourse(button.dataset.fireOrder, button.dataset.fireCourse));
}

function updateClock() {
  const clock = $("#expo-clock");
  if (clock) clock.textContent = new Intl.DateTimeFormat("es-EC", { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date());
}

function updateKitchen() {
  const tickets = Object.values(restaurant.orders || {}).flatMap(order => (order.items || [])
    .filter(item => !["held", "served"].includes(item.status))
    .map(item => ({ ...item, order_id: order.order_id, table: order.table, waiter: order.waiter, guest_count: order.guest_count || 2 })));
  setText("metric-tickets", tickets.length);
  setText("metric-queued", tickets.filter(item => item.status === "queued").length);
  setText("metric-preparing", tickets.filter(item => item.status === "preparing").length);
  setText("metric-ready", tickets.filter(item => item.status === "ready").length);
  const visible = kitchenStation === "all" ? tickets : tickets.filter(ticket => ticket.station === kitchenStation);
  for (const status of ["queued","preparing","ready"]) {
    const selected = visible.filter(ticket => ticket.status === status);
    setText(`count-${status}`, selected.length);
    $(`#tickets-${status}`).innerHTML = selected.length ? selected.map(ticketCard).join("") : '<div class="empty">Sin tickets en esta etapa.</div>';
  }
  $$('[data-ticket]').forEach(button => button.onclick = () => moveTicket(button.dataset.order, button.dataset.line, button.dataset.ticket));
  renderActivity();
}

function ticketCard(ticket) {
  const next = { queued: "preparing", preparing: "ready", ready: "served" }[ticket.status];
  const action = { queued: "Comenzar", preparing: "Marcar listo", ready: "Entregar a sala" }[ticket.status];
  return `<article class="ticket ${ticket.station}"><div class="ticket-top"><span>Mesa ${escapeHtml(ticket.table)} · ${ticket.guest_count} pax</span><span class="station-badge">${labels[ticket.station]}</span></div><h4>${ticket.qty} × ${escapeHtml(ticket.name)}</h4><p>${labels[ticket.course]} · ${escapeHtml(ticket.order_id)} · ${escapeHtml(ticket.waiter)}</p><button class="button ${ticket.status === "ready" ? "success" : "secondary"} small" data-ticket="${next}" data-order="${ticket.order_id}" data-line="${ticket.line_id}" type="button">${action}</button></article>`;
}

async function refresh() {
  try {
    const payload = await api("/api/state");
    cluster = payload.cluster || {};
    faults = payload.faults || {};
    if (payload.response?.ok) restaurant = payload.response.result;
    updateGlobal();
    if (config.role === "manager") updateManager();
    if (config.role === "waiter") updateWaiter();
    if (config.role === "kitchen") updateKitchen();
    if (config.role === "spectator") updateSpectatorIdle();
  } catch (error) {
    const sync = $("#sync-pill");
    sync.classList.remove("online");
    $("strong", sync).textContent = "Sin conexión";
  }
}

async function init() {
  try {
    config = await api("/api/config");
    renderShell();
    await refresh();
    setInterval(() => { if (!scenarioBusy) refresh(); }, 1800);
  } catch (error) {
    $("#app").innerHTML = `<section class="panel"><div class="panel-body"><h2>No se pudo iniciar OsteriaFlow</h2><p>${escapeHtml(error.message)}</p></div></section>`;
  }
}

init();
