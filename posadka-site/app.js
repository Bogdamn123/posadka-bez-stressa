"use strict";

const api = async (path, options) => {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try { detail = (await response.json()).detail || detail; } catch (_) {}
    throw new Error(detail);
  }
  return response.json();
};

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
}

async function loadFlights() {
  const body = document.getElementById("flights-body");
  try {
    const { items } = await api("/api/flights");
    body.innerHTML = items.length ? items.map((flight) => `<tr>
      <td><span class="flight-number">${escapeHtml(flight.number)}</span></td>
      <td>${escapeHtml(flight.origin)} → ${escapeHtml(flight.destination)}</td>
      <td>${new Date(flight.dep_at).toLocaleDateString("ru-RU", { day: "numeric", month: "short" })}</td>
      <td><b>${escapeHtml(flight.dep_time)}</b></td>
      <td><span class="flight-gate">${escapeHtml(flight.gate)}</span></td>
    </tr>`).join("") : `<tr><td colspan="5" class="muted">Рейсов пока нет.</td></tr>`;
  } catch (_) {
    body.innerHTML = `<tr><td colspan="5" class="muted">Не удалось получить расписание. Проверьте, запущен ли сервер.</td></tr>`;
  }
}

async function findTicket(number) {
  const box = document.getElementById("ticket-result");
  if (!number) return;
  box.innerHTML = `<p class="muted">Ищем билет в базе…</p>`;
  try {
    const ticket = await api(`/api/tickets/${encodeURIComponent(number)}`);
    box.innerHTML = `<div class="ticket-found">
      <div class="ticket-found-head"><div><b>${escapeHtml(ticket.flight_number)}</b><br><span>${escapeHtml(ticket.origin)} → ${escapeHtml(ticket.destination)}</span></div><span>Место ${escapeHtml(ticket.seat || "—")}</span></div>
      <dl><div><dt>Дата</dt><dd>${new Date(ticket.dep_at).toLocaleDateString("ru-RU")}</dd></div><div><dt>Вылет</dt><dd>${escapeHtml(ticket.dep_time)}</dd></div><div><dt>Посадка с</dt><dd>${escapeHtml(ticket.board_time)}</dd></div><div><dt>Выход / стойка</dt><dd>№ ${escapeHtml(ticket.gate)} / № ${escapeHtml(ticket.desk)}</dd></div></dl>
      ${ticket.ssr_code ? `<p class="ticket-assist"><b>${escapeHtml(ticket.ssr_code)} · ${escapeHtml(ticket.ssr_name)}</b><br>${escapeHtml(ticket.ssr_description)}</p>` : ""}
    </div>`;
  } catch (_) {
    box.innerHTML = `<p class="ticket-error">Билет «${escapeHtml(number)}» не найден. Проверьте номер или используйте один из демонстрационных.</p>`;
  }
}

document.getElementById("ticket-form").addEventListener("submit", (event) => {
  event.preventDefault();
  findTicket(document.getElementById("ticket-number").value.trim());
});
document.querySelectorAll("[data-ticket]").forEach((button) => button.addEventListener("click", () => {
  document.getElementById("ticket-number").value = button.dataset.ticket;
  findTicket(button.dataset.ticket);
}));

async function loadAnnouncements() {
  const box = document.getElementById("announcements");
  try {
    const { items } = await api("/api/announcements");
    box.innerHTML = items.map((item) => `<div class="announcement" role="status"><b>${escapeHtml(item.title)}</b><p>${escapeHtml(item.text)}</p></div>`).join("");
  } catch (_) { box.innerHTML = ""; }
}

async function loadHelpPhone() {
  try {
    const flight = await api("/api/flight");
    const phone = document.getElementById("help-phone");
    phone.textContent = flight.help_phone;
    phone.parentElement.href = `tel:${String(flight.help_phone).replace(/[^+\d]/g, "")}`;
  } catch (_) {}
}

const navigatorState = { terminal: null, route: null, floor: 1 };
const POI_COLORS = {
  gate: "#17665d", desk: "#315d72", help_point: "#b17b15", lift: "#655596",
  stairs: "#655596", board: "#315d72", cafe: "#9a623a", toilet: "#52766e",
  info: "#52766e", security: "#9a623a", entrance: "#17665d", rest: "#52766e", medical: "#a94e47",
};
const POI_GLYPHS = {
  desk: "12", help_point: "?", lift: "↕", stairs: "≡", board: "▦", cafe: "К",
  toilet: "WC", info: "i", security: "✓", entrance: "↓", rest: "II", medical: "+",
};

function selectableNodes() {
  return navigatorState.terminal.nodes.filter((node) => node.kind !== "waypoint");
}

function populateRouteSelects() {
  const from = document.getElementById("route-from");
  const to = document.getElementById("route-to");
  const floors = [...new Set(selectableNodes().map((node) => node.floor))].sort();
  const options = floors.map((floor) => `<optgroup label="${floor} этаж">${selectableNodes().filter((node) => node.floor === floor).map((node) =>
    `<option value="${escapeHtml(node.id)}">${escapeHtml(node.name)}</option>`).join("")}</optgroup>`).join("");
  from.innerHTML = options;
  to.innerHTML = options;
  from.value = "desk_12";
  to.value = "gate_24";
}

function renderFloorTabs() {
  const tabs = document.getElementById("floor-tabs");
  tabs.innerHTML = navigatorState.terminal.floors.map((floor) => `<button type="button" class="floor-tab ${floor.number === navigatorState.floor ? "active" : ""}" data-floor="${floor.number}" aria-pressed="${floor.number === navigatorState.floor}">${floor.number} этаж</button>`).join("");
  tabs.querySelectorAll("[data-floor]").forEach((button) => button.addEventListener("click", () => {
    navigatorState.floor = Number(button.dataset.floor);
    renderFloorTabs();
    renderTerminalMap();
  }));
  const floor = navigatorState.terminal.floors.find((item) => item.number === navigatorState.floor);
  document.getElementById("map-floor-name").textContent = floor ? floor.name : "";
}

function routeSegmentsForFloor(floor) {
  if (!navigatorState.route) return [];
  const nodes = Object.fromEntries(navigatorState.terminal.nodes.map((node) => [node.id, node]));
  return navigatorState.route.edges.map((edge) => ({ edge, from: nodes[edge.from], to: nodes[edge.to] }))
    .filter((segment) => segment.from.floor === floor && segment.to.floor === floor);
}

function renderTerminalMap() {
  const box = document.getElementById("terminal-map");
  const terminal = navigatorState.terminal;
  if (!terminal) return;
  const floor = terminal.floors.find((item) => item.number === navigatorState.floor);
  if (!floor) return;
  const route = navigatorState.route;
  const segments = routeSegmentsForFloor(floor.number);
  const routePaths = segments.map(({ from, to }) => `M ${from.x} ${from.y} L ${to.x} ${to.y}`).join(" ");
  const start = route ? terminal.nodes.find((node) => node.id === route.start) : null;
  const end = route ? terminal.nodes.find((node) => node.id === route.end) : null;
  const nodes = selectableNodes().filter((node) => node.floor === floor.number);
  const areaColors = { public: "#f4f1e9", food: "#f4e8d9", service: "#e8efec", hall: "#f8faf6", secure: "#eee9e2", checkin: "#e8eff0", transport: "#ede9f2", gates: "#e4efe9", lounge: "#edf1e8" };
  const areas = floor.areas.map((area) => `<g><rect x="${area.x}" y="${area.y}" width="${area.width}" height="${area.height}" rx="7" fill="${areaColors[area.kind] || "#f3f4ef"}" stroke="#cbd5cd" stroke-width="1.3"/><text class="zone-label" x="${area.x + 13}" y="${area.y + 23}">${escapeHtml(area.label)}</text></g>`).join("");
  const fixtureColors = { counter: "#adc1c4", wall: "#c2bab0", screen: "#315d72", seat: "#c5d2c1", desk: "#8fb1a0" };
  const fixtures = floor.fixtures.map((fixture) => `<rect x="${fixture.x}" y="${fixture.y}" width="${fixture.width}" height="${fixture.height}" rx="${fixture.kind === "wall" ? 0 : 3}" fill="${fixtureColors[fixture.kind] || "#c5cec7"}"/>`).join("");
  const dots = nodes.map((node) => {
    const color = POI_COLORS[node.kind] || "#52766e";
    const selected = (start && start.id === node.id) || (end && end.id === node.id) ? "selected" : "";
    const glyph = node.kind === "gate" ? node.short_name : (POI_GLYPHS[node.kind] || "•");
    const label = node.short_name || node.name;
    const description = `${node.name}. ${node.description || ""}${node.hours ? `. ${node.hours}` : ""}`;
    return `<g class="poi ${selected}" data-node="${escapeHtml(node.id)}" tabindex="0" role="button" aria-label="Построить маршрут: ${escapeHtml(node.name)}">
      <title>${escapeHtml(description)}</title>
      <circle class="poi-ring" cx="${node.x}" cy="${node.y}" r="17" fill="#fff" stroke="${color}" stroke-width="2.3"/>
      <text x="${node.x}" y="${node.y + 3.5}" text-anchor="middle" font-size="${String(glyph).length > 2 ? 8 : 10}" font-weight="850" fill="${color}">${escapeHtml(glyph)}</text>
      <text x="${node.x}" y="${node.y + 34}" text-anchor="middle" font-size="11" font-weight="750" fill="#263f40">${escapeHtml(label)}</text>
    </g>`;
  }).join("");
  const startMarker = start && start.floor === floor.number ? `<g pointer-events="none"><circle cx="${start.x}" cy="${start.y}" r="24" fill="none" stroke="#f3c969" stroke-width="5" opacity=".65"/><circle cx="${start.x}" cy="${start.y}" r="5" fill="#f3c969"/></g>` : "";
  box.innerHTML = `<svg class="terminal-svg" viewBox="0 0 ${terminal.width} ${terminal.height}" role="img" aria-label="Подробный план: ${escapeHtml(floor.name)}">
    <rect x="24" y="24" width="952" height="552" rx="17" fill="#fff" stroke="#294a47" stroke-width="5"/>
    ${areas}${fixtures}
    <path d="M 440 574 L 440 558 M 520 574 L 520 558" stroke="#294a47" stroke-width="5"/>
    ${routePaths ? `<path d="${routePaths}" fill="none" stroke="#fff" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/><path d="${routePaths}" fill="none" stroke="#17665d" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" class="route-line"/><circle class="traveler" r="8"><animateMotion dur="7s" repeatCount="indefinite" path="${routePaths}"/></circle>` : ""}
    ${dots}${startMarker}
  </svg>`;
  box.querySelectorAll("[data-node]").forEach((element) => {
    const choose = () => {
      document.getElementById("route-to").value = element.dataset.node;
      buildRoute();
    };
    element.addEventListener("click", choose);
    element.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(); } });
  });
}

function renderRoute() {
  const route = navigatorState.route;
  const summary = document.getElementById("route-summary");
  const steps = document.getElementById("route-steps");
  if (!route) { summary.innerHTML = ""; steps.innerHTML = ""; return; }
  const from = navigatorState.terminal.nodes.find((node) => node.id === route.start);
  const to = navigatorState.terminal.nodes.find((node) => node.id === route.end);
  summary.innerHTML = `<h3>${escapeHtml(from.short_name || from.name)} → ${escapeHtml(to.short_name || to.name)}</h3><p>${route.accessible ? "Доступный маршрут без лестниц" : "Самый короткий маршрут"} · ${route.floors.join(" и ")} этаж</p><div class="route-metrics"><span>Расстояние<b>${route.distance_m} м</b></span><span>Спокойным темпом<b>≈ ${route.duration_min} мин</b></span></div>`;
  steps.innerHTML = route.steps.map((step) => `<li><b>${escapeHtml(step.title)}</b>${escapeHtml(step.detail)}<small>${step.floor} этаж${step.distance_m ? ` · ${step.distance_m} м` : ""}</small></li>`).join("");
}

async function buildRoute(event) {
  if (event) event.preventDefault();
  if (!navigatorState.terminal) return;
  const from = document.getElementById("route-from").value;
  const to = document.getElementById("route-to").value;
  const accessible = document.getElementById("route-accessible").checked;
  const summary = document.getElementById("route-summary");
  summary.innerHTML = `<h3>Строим маршрут…</h3><p>Учитываем коридоры, этажи и доступность.</p>`;
  try {
    navigatorState.route = await api(`/api/navigation/route?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}&accessible=${accessible}`);
    navigatorState.floor = navigatorState.route.nodes[0].floor;
    renderRoute();
    renderFloorTabs();
    renderTerminalMap();
  } catch (error) {
    summary.innerHTML = `<h3>Маршрут не построен</h3><p>${escapeHtml(error.message)}</p>`;
    document.getElementById("route-steps").innerHTML = "";
  }
}

async function loadNavigator() {
  try {
    navigatorState.terminal = await api("/api/terminal");
    populateRouteSelects();
    renderFloorTabs();
    await buildRoute();
  } catch (_) {
    document.getElementById("terminal-map").innerHTML = `<p class="muted">Не удалось загрузить план. Проверьте подключение к серверу.</p>`;
    document.getElementById("route-summary").innerHTML = `<h3>Навигатор недоступен</h3><p>Запустите сервер базы данных и обновите страницу.</p>`;
  }
}

document.getElementById("route-form").addEventListener("submit", buildRoute);
document.getElementById("route-accessible").addEventListener("change", buildRoute);
document.getElementById("swap-route").addEventListener("click", () => {
  const from = document.getElementById("route-from");
  const to = document.getElementById("route-to");
  [from.value, to.value] = [to.value, from.value];
  buildRoute();
});

loadAnnouncements();
loadFlights();
loadHelpPhone();
loadNavigator();
