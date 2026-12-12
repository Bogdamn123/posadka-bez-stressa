"use strict";

const api = async (path, options) => {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const message = (await response.json()).detail;
      if (typeof message === "string") detail = message;
      else if (response.status === 422) detail = "Проверьте данные в форме.";
    } catch (_) {}
    const error = new Error(detail);
    error.status = response.status;
    throw error;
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
    const select = buddySearch.elements.flight_id;
    const previousFlight = select.value;
    select.replaceChildren(new Option("Выберите рейс", ""), ...items.map((flight) =>
      new Option(`${flight.number} · ${flight.origin} → ${flight.destination} · ${flight.date}`, flight.id)));
    select.value = items.some((flight) => String(flight.id) === previousFlight) ? previousFlight : "";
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
    if ([...buddySearch.elements.flight_id.options].some((option) => option.value === String(ticket.flight_id))) {
      buddySearch.elements.flight_id.value = ticket.flight_id;
    }
    box.innerHTML = `<div class="ticket-found">
      <div class="ticket-found-head"><div><b>${escapeHtml(ticket.flight_number)}</b><br><span>${escapeHtml(ticket.origin)} → ${escapeHtml(ticket.destination)}</span></div><span>Место ${escapeHtml(ticket.seat || "—")}</span></div>
      <dl><div><dt>Дата</dt><dd>${new Date(ticket.dep_at).toLocaleDateString("ru-RU")}</dd></div><div><dt>Вылет</dt><dd>${escapeHtml(ticket.dep_time)}</dd></div><div><dt>Посадка с</dt><dd>${escapeHtml(ticket.board_time)}</dd></div><div><dt>Выход / стойка</dt><dd>№ ${escapeHtml(ticket.gate)} / № ${escapeHtml(ticket.desk)}</dd></div></dl>
      ${ticket.ssr_code ? `<p class="ticket-assist"><b>${escapeHtml(ticket.ssr_code)} · ${escapeHtml(ticket.ssr_name)}</b><br>${escapeHtml(ticket.ssr_description)}</p>` : ""}
      <button class="btn secondary ticket-route" type="button">Маршрут к выходу</button>
    </div>`;
    const routeButton = box.querySelector(".ticket-route");
    routeButton.addEventListener("click", async () => {
      routeButton.disabled = true;
      try {
        await showTicketRoute(await api(`/api/tickets/${encodeURIComponent(number)}`));
      } catch (_) {
        box.innerHTML = '<p class="ticket-error">Не удалось обновить билет. Повторите поиск.</p>';
      } finally {
        routeButton.disabled = false;
      }
    });
  } catch (error) {
    box.innerHTML = error.status === 404
      ? `<p class="ticket-error">Билет «${escapeHtml(number)}» не найден. Проверьте номер или откройте демонстрационный.</p>`
      : '<p class="ticket-error">Не удалось проверить билет. Повторите попытку.</p>';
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

const navigatorState = { terminal: null, route: null, floor: 3, step: 0, zoom: 100, request: 0, ticket: null };
const demo = { ticket: null, busy: false };
const POI_COLORS = {
  gate: "#17665d", desk: "#315d72", help_point: "#b17b15", lift: "#655596",
  stairs: "#655596", board: "#315d72", cafe: "#9a623a", toilet: "#52766e",
  info: "#52766e", security: "#9a623a", entrance: "#17665d", rest: "#52766e", medical: "#a94e47",
};
const POI_GLYPHS = {
  desk: "R", help_point: "?", lift: "↕", stairs: "≡", board: "▦", cafe: "К",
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
    tabs.querySelector(`[data-floor="${navigatorState.floor}"]`)?.focus({ preventScroll: true });
  }));
  const floor = navigatorState.terminal.floors.find((item) => item.number === navigatorState.floor);
  document.getElementById("map-floor-name").textContent = floor ? floor.name : "";
}

function pathForFloor(edges, nodes, floor) {
  return edges.map((edge) => [nodes.get(edge.from), nodes.get(edge.to)])
    .filter(([from, to]) => from.floor === floor && to.floor === floor)
    .map(([from, to]) => `M ${from.x} ${from.y} L ${to.x} ${to.y}`).join(" ");
}

function currentNode() {
  return navigatorState.route?.nodes[navigatorState.step];
}

function applyMapZoom() {
  const box = document.getElementById("terminal-map");
  document.querySelector('[data-zoom="0"]').textContent = `${navigatorState.zoom}%`;
  const map = box.querySelector("svg");
  if (!map) return;
  const { width: fullWidth, height: fullHeight } = navigatorState.terminal;
  const width = fullWidth * 100 / navigatorState.zoom;
  const height = fullHeight * 100 / navigatorState.zoom;
  const point = box.querySelector(".current-marker") || box.querySelector(".poi.selected circle");
  const centerX = point ? Number(point.getAttribute("cx")) : fullWidth / 2;
  const centerY = point ? Number(point.getAttribute("cy")) : fullHeight / 2;
  const x = Math.max(0, Math.min(fullWidth - width, centerX - width / 2));
  const y = Math.max(0, Math.min(fullHeight - height, centerY - height / 2));
  map.setAttribute("viewBox", [x, y, width, height].join(" "));
}

function renderTerminalMap() {
  const box = document.getElementById("terminal-map");
  const terminal = navigatorState.terminal;
  if (!terminal) return;
  const floor = terminal.floors.find((item) => item.number === navigatorState.floor);
  if (!floor) return;
  const route = navigatorState.route;
  const index = new Map(terminal.nodes.map((node) => [node.id, node]));
  const routePaths = pathForFloor(route?.edges.slice(navigatorState.step) || [], index, floor.number);
  const corridors = pathForFloor(terminal.edges, index, floor.number);
  const start = currentNode();
  const end = route && index.get(route.end);
  const nodes = selectableNodes().filter((node) => node.floor === floor.number);
  const areaColors = { public: "#f4f1e9", food: "#f4e8d9", service: "#e8efec", hall: "#f8faf6", secure: "#eee9e2", checkin: "#e8eff0", transport: "#ede9f2", gates: "#e4efe9", lounge: "#edf1e8" };
  const areas = floor.areas.map((area) => area.kind === "outline"
    ? `<polygon points="${escapeHtml(area.points)}" class="plan-outline"/>`
    : `<rect x="${area.x}" y="${area.y}" width="${area.width}" height="${area.height}" rx="3" fill="${areaColors[area.kind] || "#f3f4ef"}" stroke="#bdc9c2" stroke-width="1.3"/>`).join("");
  const labels = floor.areas.filter((area) => area.label).map((area) =>
    `<text class="zone-label" x="${area.x + 12}" y="${area.y + 22}">${escapeHtml(area.label)}</text>`).join("");
  const outline = floor.areas.some((area) => area.kind === "outline") ? "" :
    '<rect x="24" y="24" width="952" height="552" rx="17" class="plan-outline"/>';
  const fixtureColors = { counter: "#adc1c4", wall: "#c2bab0", screen: "#315d72", seat: "#c5d2c1", desk: "#8fb1a0", door: "#769487" };
  const fixtures = floor.fixtures.map((fixture) => `<rect x="${fixture.x}" y="${fixture.y}" width="${fixture.width}" height="${fixture.height}" rx="${fixture.kind === "wall" ? 0 : 3}" fill="${fixtureColors[fixture.kind] || "#c5cec7"}"/>`).join("");
  const dots = nodes.map((node) => {
    const color = POI_COLORS[node.kind] || "#52766e";
    const selected = end?.id === node.id ? "selected" : "";
    const glyph = ["gate", "desk"].includes(node.kind) ? node.id.split("_").at(-1) : (POI_GLYPHS[node.kind] || "•");
    const description = `${node.name}. ${node.description || ""}${node.hours ? `. ${node.hours}` : ""}`;
    return `<g class="poi ${selected}" data-node="${escapeHtml(node.id)}" tabindex="0" role="button" aria-label="Построить маршрут: ${escapeHtml(node.name)}">
      <title>${escapeHtml(description)}</title>
      <circle class="poi-ring" cx="${node.x}" cy="${node.y}" r="18" fill="#fff" stroke="${color}" stroke-width="2.3"/>
      <text x="${node.x}" y="${node.y + 5}" text-anchor="middle" font-size="${glyph.length > 2 ? 12 : 16}" font-weight="850" fill="${color}">${escapeHtml(glyph)}</text>
    </g>`;
  }).join("");
  const startMarker = start?.floor === floor.number
    ? `<circle class="current-marker" pointer-events="none" cx="${start.x}" cy="${start.y}" r="24" fill="none" stroke="#c68116" stroke-width="5"/>` : "";
  box.innerHTML = `<svg class="terminal-svg" viewBox="0 0 ${terminal.width} ${terminal.height}" role="group" aria-label="Подробный план: ${escapeHtml(floor.name)}">
    ${outline}${areas}${fixtures}<path class="plan-corridors" d="${corridors}"/>
    <path class="plan-route-outline" d="${routePaths}"/><path class="plan-route" d="${routePaths}"/>
    ${labels}${dots}${startMarker}
  </svg>`;
  box.querySelectorAll("[data-node]").forEach((element) => {
    const choose = () => {
      navigatorState.ticket = null;
      document.getElementById("route-to").value = element.dataset.node;
      buildRoute();
    };
    element.addEventListener("click", choose);
    element.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(); } });
  });
  applyMapZoom();
}

function renderRoute() {
  const route = navigatorState.route;
  const summary = document.getElementById("route-summary");
  const steps = document.getElementById("route-steps");
  document.getElementById("step-guide").hidden = !route;
  document.getElementById("route-details").hidden = !route?.steps.length;
  if (!route) { steps.innerHTML = ""; return; }
  const from = navigatorState.terminal.nodes.find((node) => node.id === route.start);
  const to = navigatorState.terminal.nodes.find((node) => node.id === route.end);
  const gateUpdate = navigatorState.ticket?.previous_gate;
  summary.innerHTML = `<h3>${escapeHtml(to.name)}</h3><p>Старт: ${escapeHtml(from.short_name || from.name)}</p><p>${route.accessible ? "Без лестниц" : "Кратчайший маршрут"} · ${route.floors.length === 1 ? `${route.floors[0]} этаж` : `этажи ${route.floors.join(" и ")}`}</p>${gateUpdate ? `<p class="route-update">Выход изменился: № ${escapeHtml(gateUpdate)} → № ${escapeHtml(navigatorState.ticket.gate)}</p>` : ""}<div class="route-metrics"><span>Осталось идти<b id="remaining-distance"></b></span><span>Спокойным темпом<b id="remaining-time"></b></span></div>`;
  steps.innerHTML = route.steps.map((step) => `<li><b>${escapeHtml(step.title)}</b>${escapeHtml(step.detail)}<small>${step.floor} этаж${step.distance_m ? ` · ${step.distance_m} м` : ""}</small></li>`).join("");
  renderStep();
}

function renderStep() {
  const route = navigatorState.route;
  const index = navigatorState.step;
  const step = route.steps[index];
  const box = document.getElementById("current-step");
  const next = document.getElementById("next-step");
  document.getElementById("remaining-distance").textContent = `${step?.remaining_m ?? (step ? route.distance_m : 0)} м`;
  document.getElementById("remaining-time").textContent = step ? `≈ ${step.remaining_min ?? route.duration_min} мин` : "0 мин";
  if (step) {
    box.innerHTML = `<p class="step-counter">Шаг ${index + 1} из ${route.steps.length} · ${currentNode().floor} этаж</p><p class="step-instruction"><span aria-hidden="true">${escapeHtml(step.arrow || "↑")}</span><strong>${escapeHtml(step.title)}</strong></p><p>${escapeHtml(step.detail)}</p>`;
  } else {
    box.innerHTML = `<p class="step-instruction"><strong>Вы на месте</strong></p><p>${escapeHtml(currentNode().name)}</p>`;
  }
  next.textContent = index === route.steps.length - 1 ? "Я на месте" : "Я дошёл, дальше";
  if (!step && document.activeElement === next) {
    box.tabIndex = -1;
    box.focus({ preventScroll: true });
  }
  next.hidden = !step;
}

async function buildRoute() {
  if (!navigatorState.terminal) return;
  const request = ++navigatorState.request;
  const from = document.getElementById("route-from").value;
  const to = document.getElementById("route-to").value;
  const accessible = document.getElementById("route-accessible").checked;
  const summary = document.getElementById("route-summary");
  navigatorState.route = null;
  renderRoute();
  renderTerminalMap();
  summary.innerHTML = `<h3>Строим маршрут…</h3><p>Учитываем коридоры, этажи и доступность.</p>`;
  try {
    const route = await api(`/api/navigation/route?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}&accessible=${accessible}`);
    if (request !== navigatorState.request) return;
    navigatorState.route = route;
    navigatorState.step = 0;
    navigatorState.floor = navigatorState.route.nodes[0].floor;
    renderRoute();
    renderFloorTabs();
    renderTerminalMap();
  } catch (error) {
    if (request !== navigatorState.request) return;
    const message = error.status === 404 ? error.message : "Не удалось получить маршрут. Повторите попытку.";
    summary.innerHTML = `<h3>Маршрут не построен</h3><p>${escapeHtml(message)}</p>`;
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

async function showTicketRoute(ticket, { navigate = true, start = null } = {}) {
  await navigatorReady;
  if (!navigatorState.terminal) return;
  navigatorState.ticket = ticket;
  const from = document.getElementById("route-from");
  const to = document.getElementById("route-to");
  from.querySelector("[data-waypoint]")?.remove();
  const nodes = navigatorState.terminal.nodes;
  const departure = start || nodes.find((node) => node.id === `desk_${ticket.desk}`) ||
    nodes.find((node) => node.id === "entrance");
  if (departure?.kind === "waypoint") {
    const option = new Option(departure.name, departure.id);
    option.dataset.waypoint = "";
    from.append(option);
  }
  from.value = departure?.id || "";
  to.value = `gate_${ticket.gate}`;
  document.getElementById("route-accessible").checked = true;
  if (navigate) document.getElementById("navigator").scrollIntoView();
  await buildRoute();
}

function renderDemo(ticket) {
  const update = document.getElementById("demo-update");
  const action = document.getElementById("demo-gate-action");
  document.getElementById("demo-number").textContent = ticket.flight_number;
  document.getElementById("demo-origin").textContent = ticket.origin;
  document.getElementById("demo-destination").textContent = ticket.destination;
  document.getElementById("demo-board").textContent = ticket.board_time;
  document.getElementById("demo-gate").textContent = `№ ${ticket.gate}`;
  const message = ticket.previous_gate
    ? `Выход изменился: № ${ticket.previous_gate} → № ${ticket.gate}`
    : "Маршрут к выходу без лестниц";
  if (update.textContent !== message) update.textContent = message;
  update.classList.toggle("changed", Boolean(ticket.previous_gate));
  action.textContent = ticket.previous_gate ? "Повторить демо" : "Показать смену выхода";
  document.getElementById("demo-route").disabled = false;
  action.disabled = demo.busy;
}

async function refreshDemo(change) {
  if (demo.busy) return;
  demo.busy = true;
  const action = document.getElementById("demo-gate-action");
  if (change !== undefined) action.disabled = true;
  try {
    const ticket = change === undefined ? await api("/api/tickets/ABC123") :
      await api(`/api/demo/gate?changed=${change}`, { method: "PUT" });
    const changed = demo.ticket && ticket.gate !== demo.ticket.gate;
    demo.ticket = ticket;
    renderDemo(ticket);
    if (changed || change !== undefined) loadFlights();
    const following = navigatorState.ticket?.flight_id === ticket.flight_id;
    if (change !== undefined) {
      await showTicketRoute(ticket, { navigate: change, start: change && following ? currentNode() : null });
    } else if (changed && following) {
      await showTicketRoute(ticket, { navigate: false, start: currentNode() });
    }
  } catch (_) {
    if (!demo.ticket || change !== undefined) {
      const update = document.getElementById("demo-update");
      update.textContent = "Сервер демо-рейса недоступен. Повторите попытку.";
      update.classList.add("changed");
    }
  } finally {
    demo.busy = false;
    action.disabled = !demo.ticket;
  }
}

document.getElementById("demo-route").addEventListener("click", () => showTicketRoute(demo.ticket));
document.getElementById("demo-gate-action").addEventListener("click", () => refreshDemo(!demo.ticket.previous_gate));
document.getElementById("next-step").addEventListener("click", () => {
  navigatorState.step += 1;
  navigatorState.floor = currentNode().floor;
  renderStep();
  renderFloorTabs();
  renderTerminalMap();
});
document.querySelector(".map-zoom").addEventListener("click", (event) => {
  const button = event.target.closest("[data-zoom]");
  if (!button) return;
  const direction = Number(button.dataset.zoom);
  navigatorState.zoom = direction ? Math.max(100, Math.min(250, navigatorState.zoom + direction * 50)) : 100;
  applyMapZoom();
});
document.getElementById("route-form").addEventListener("submit", (event) => {
  event.preventDefault();
  navigatorState.ticket = null;
  buildRoute();
});
document.getElementById("route-accessible").addEventListener("change", () => {
  navigatorState.ticket = null;
  buildRoute();
});
document.getElementById("swap-route").addEventListener("click", () => {
  const from = document.getElementById("route-from");
  const to = document.getElementById("route-to");
  if (from.selectedOptions[0]?.hasAttribute("data-waypoint")) return;
  [from.value, to.value] = [to.value, from.value];
  navigatorState.ticket = null;
  buildRoute();
});

const accountForm = document.getElementById("account-form");
const accountPanel = document.getElementById("buddy-account");
const accountMessage = document.getElementById("account-message");
const buddySearch = document.getElementById("buddy-search");
const buddyUpdates = document.getElementById("buddy-updates");
const buddyAlert = document.getElementById("buddy-alert");
let accountMode = "register";
let passenger = null;
let buddyMarker = "";
let buddyBusy = false;
let buddyRefresh = null;

function jsonRequest(method, payload = {}) {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) };
}

function renderAccount(account) {
  passenger = account;
  accountForm.hidden = Boolean(account);
  accountPanel.hidden = !account;
  document.getElementById("account-link").textContent = account ? "Мой аккаунт" : "Зарегистрироваться";
  document.getElementById("account-name").textContent = account?.name || "";
  if (!account) {
    buddyAlert.hidden = true;
    buddyMarker = "";
    buddyUpdates.replaceChildren();
    buddySearch.reset();
  }
}

function renderBuddies(data) {
  const marker = JSON.stringify(data);
  if (marker === buddyMarker) return;
  buddyMarker = marker;
  buddySearch.hidden = data.active;
  const notice = data.notifications[0];
  const title = notice?.kind === "accepted" ? "Попутчик принял приглашение" : "Вам пришло приглашение";
  buddyAlert.hidden = !notice;
  if (buddyAlert.textContent !== title) buddyAlert.textContent = title;
  const match = data.match;
  const candidate = data.candidate;
  const notifications = data.notifications.filter((item) => item.kind === "accepted").map((item) =>
    `<div class="buddy-notice"><strong>Попутчик принял приглашение</strong><p>${escapeHtml(item.display_name)} подтвердил(а) встречу.</p><button type="button" class="btn secondary" data-read="${item.id}">Понятно</button></div>`).join("");
  let content = "";
  if (match) {
    const accepted = match.status === "accepted";
    const heading = accepted ? "Встреча подтверждена" : match.outgoing ? "Приглашение отправлено" : "Входящее приглашение";
    const actions = accepted || match.outgoing
      ? `<button type="button" class="btn secondary" data-cancel>${accepted ? "Отменить встречу" : "Отменить приглашение"}</button>`
      : `<button type="button" class="btn primary" data-match="${match.id}" data-response="accepted">Принять</button>
         <button type="button" class="btn secondary" data-match="${match.id}" data-response="declined">Отклонить</button>`;
    content = `<h3>${heading}</h3><p>Пассажир ${escapeHtml(match.display_name)} · рейс ${escapeHtml(match.flight_number)}</p>
      <p>Встреча в ${escapeHtml(match.meeting_time)} · ${escapeHtml(match.meeting_name)} · ${match.meeting_floor} этаж</p>
      ${!accepted && match.outgoing ? "<p>Ждём ответа пассажира.</p>" : ""}<div class="buddy-actions">${actions}</div>`;
  } else if (candidate) {
    content = `<h3>Подходит пассажир ${escapeHtml(candidate.display_name)}</h3>
      <p>Совместимость ${candidate.score}%</p><ul>${candidate.reasons.map((reason) => `<li>${escapeHtml(reason)}</li>`).join("")}</ul>
      <div class="buddy-actions"><button class="btn primary" type="button" data-invite="${candidate.id}">Отправить приглашение</button>
      <button class="btn secondary" type="button" data-cancel>Отменить поиск</button></div>`;
  } else if (data.active) {
    content = `<h3>Ищем попутчика на рейс ${escapeHtml(data.flight_number)}</h3>
      <p>Здесь появится подходящий пассажир или входящее приглашение.</p>
      <button class="btn secondary" type="button" data-cancel>Отменить поиск</button>`;
  }
  buddyUpdates.innerHTML = notifications + content;
}

function accountError(error) {
  if (error.status === 401 && passenger) renderAccount(null);
  accountMessage.textContent = error.status ? error.message : "Сервер недоступен. Попробуйте ещё раз.";
}

function refreshBuddies() {
  if (!passenger || buddyBusy || buddyRefresh) return;
  buddyRefresh = api("/api/buddy").then(renderBuddies).catch((error) => {
    if (error.status === 401) accountError(error);
  }).finally(() => { buddyRefresh = null; });
  return buddyRefresh;
}

async function buddyAction(action) {
  if (buddyBusy) return;
  buddyBusy = true;
  await buddyRefresh;
  accountMessage.textContent = "";
  try {
    await action();
  } catch (error) {
    accountError(error);
  } finally {
    buddyBusy = false;
  }
}

document.getElementById("account-toggle").addEventListener("click", () => {
  const register = accountMode === "login";
  accountMode = register ? "register" : "login";
  document.getElementById("account-heading").textContent = register ? "Регистрация пассажира" : "Вход в аккаунт";
  document.getElementById("account-name-label").hidden = !register;
  accountForm.elements.namedItem("name").required = register;
  accountForm.elements.password.autocomplete = register ? "new-password" : "current-password";
  if (register) accountForm.elements.password.minLength = 8;
  else accountForm.elements.password.removeAttribute("minlength");
  document.getElementById("account-submit").textContent = register ? "Зарегистрироваться" : "Войти";
  document.getElementById("account-toggle").textContent = register ? "У меня уже есть аккаунт" : "Зарегистрироваться";
  accountMessage.textContent = "";
});

accountForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await buddyAction(async () => {
    const data = Object.fromEntries(new FormData(accountForm));
    if (accountMode === "login") delete data.name;
    const { account } = await api(`/api/account/${accountMode}`, jsonRequest("POST", data));
    accountForm.reset();
    renderAccount(account);
  });
  refreshBuddies();
});
document.getElementById("account-logout").addEventListener("click", () => buddyAction(async () => {
  await api("/api/account/logout", jsonRequest("POST"));
  renderAccount(null);
}));
buddySearch.addEventListener("submit", (event) => {
  event.preventDefault();
  buddyAction(async () => {
    const fields = buddySearch.elements;
    const data = await api("/api/buddy/search", jsonRequest("POST", {
      flight_id: Number(fields.flight_id.value), pace: fields.pace.value,
      consent: fields.consent.checked, arrival_time: fields.arrival_time.value || null,
    }));
    renderBuddies(data);
  });
});
buddyUpdates.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  buddyAction(async () => {
    const { invite, match, response, read } = button.dataset;
    let data;
    if (invite) data = await api("/api/buddy/invite", jsonRequest("POST", { candidate_id: Number(invite) }));
    else if (match) data = await api(`/api/buddy/matches/${match}`, jsonRequest("PATCH", { status: response }));
    else if (read) {
      await api(`/api/buddy/notifications/${read}/read`, jsonRequest("POST"));
      data = await api("/api/buddy");
    } else data = await api("/api/buddy/cancel", jsonRequest("POST"));
    renderBuddies(data);
  });
});

async function restoreAccount() {
  accountForm.querySelector("button[type=submit]").disabled = true;
  try {
    renderAccount(await api("/api/account"));
    await refreshBuddies();
  } catch (error) {
    if (error.status !== 401) accountError(error);
  } finally {
    accountForm.querySelector("button[type=submit]").disabled = false;
  }
}


restoreAccount();
loadAnnouncements();
loadFlights();
loadHelpPhone();
const navigatorReady = loadNavigator();
refreshDemo();
setInterval(() => { if (!document.hidden) refreshDemo(); }, 15000);
setInterval(() => { if (!document.hidden) refreshBuddies(); }, 5000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshBuddies(); });
