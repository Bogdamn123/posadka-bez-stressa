"use strict";

const $ = (id) => document.getElementById(id);
const stateKey = "posadka-mobile-v1";
let preferences = {};
try {
  preferences = JSON.parse(localStorage.getItem(stateKey)) || {};
} catch {
  // The app also works when persistent storage is unavailable.
}

let demo;
let flight;
let booking = null;
let terminal;
let route = null;
let stepIndex = 0;
let mapFloor;
let routeRequest = 0;
let bookingRequest = 0;
let routeLoading = false;
let routeFailed = false;
let routeStart;
let screen = "flight";
let gateAlert = "";
let refreshError = "";
let installPrompt;
let volunteerRequest = false;
let breathTimer;
let breathEnd;

function savePreferences() {
  try {
    localStorage.setItem(stateKey, JSON.stringify(preferences));
  } catch {
    // Preferences remain available for the current session.
  }
}

function message(id, value) {
  $(id).textContent = value;
  $(id).hidden = !value;
}

async function api(path, options) {
  const response = await fetch(path, {
    cache: "no-store",
    signal: AbortSignal.timeout(8000),
    ...options,
  });
  if (!response.ok) {
    const error = new Error("API request failed");
    error.status = response.status;
    throw error;
  }
  return response.json();
}

function showScreen(next, focus = true) {
  screen = next;
  document.querySelectorAll(".screen").forEach((section) => {
    section.hidden = section.id !== next;
  });
  document.querySelectorAll("[data-tab], .icon-button").forEach((button) => {
    if (button.dataset.screenLink === next) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  if (focus) {
    window.scrollTo(0, 0);
    $(next + "-title").focus({ preventScroll: true });
  }
  if (flight && next === "route" && !route && !routeLoading) loadRoute();
}

function renderFlight() {
  $("flight-number").textContent = flight.flight_number;
  $("flight-kind").textContent = booking ? "Билет из базы проекта" : "Демо-рейс";
  $("origin").textContent = flight.origin;
  $("destination").textContent = flight.destination;
  $("boarding").textContent = flight.board_time || "—";
  $("departure").textContent = flight.dep_time || "—";
  $("gate").textContent = flight.gate || "—";
  $("desk").textContent = flight.desk ? "№ " + flight.desk : "вашего рейса";
  message("flight-date", (flight.date || "").split("-").reverse().join("."));
  message("gate-alert", refreshError || gateAlert);
  $("route-summary").textContent = route?.steps[stepIndex]
    ? "Без лестниц · осталось около " + route.steps[stepIndex].remaining_min + " мин"
    : "Маршрут без лестниц с подсказками по пути.";
  $("route-action").textContent = route && stepIndex
    ? (stepIndex === route.steps.length ? "Посмотреть маршрут" : "Продолжить маршрут")
    : "Начать маршрут";
  $("demo-switch").hidden = Boolean(booking);
  $("demo-switch").textContent = flight.gate === demo.alternative_gate ? "Вернуть выход № " + demo.flight.gate : "Показать смену выхода";
  $("refresh-flight").hidden = !booking;
  $("open-demo").hidden = !booking;
  $("volunteer").hidden = !booking;
}

function currentNode() {
  return route?.nodes[stepIndex] || null;
}

function saveDemoProgress() {
  if (booking) return;
  preferences.demoGate = flight.gate;
  preferences.routeStart = route?.start;
  preferences.routeStep = stepIndex;
  savePreferences();
}

function renderRoute() {
  const step = route?.steps[stepIndex];
  const arrived = Boolean(route && !step);
  const floor = currentNode()?.floor;
  $("route-target").textContent = flight.gate ? "Учебный маршрут к выходу № " + flight.gate + " · без лестниц" : "Выход на посадку уточняется";
  message("route-gate-alert", refreshError || gateAlert);
  $("step-number").textContent = step ? "Шаг " + (stepIndex + 1) + " из " + route.steps.length : "";
  $("current-floor").textContent = floor ? floor + "-й этаж" : "";
  $("step-progress").hidden = !route || !route.steps.length;
  $("step-progress").max = route?.steps.length || 1;
  $("step-progress").value = stepIndex;
  $("step-arrow").textContent = arrived ? "✓" : step?.arrow || "↱";
  $("step-title").textContent = arrived ? "Вы у выхода № " + flight.gate
    : step?.title || (routeLoading ? "Готовим маршрут" : "Маршрут недоступен");
  $("step-detail").textContent = arrived ? "Сверьте номер рейса с табло у выхода."
    : step?.detail || (routeFailed ? "Проверьте соединение или откройте демо-рейс на вкладке «Мой рейс»." : "");
  $("remaining").textContent = step ? "Осталось около " + step.remaining_min + " мин · " + step.remaining_m + " м" : "";
  $("next-step").hidden = !step;
  $("previous-step").hidden = !route || !stepIndex;
  $("speak").hidden = !route || !("speechSynthesis" in window);
  $("retry-route").hidden = !routeFailed;
  $("map-details").hidden = !route || !terminal;
  message("voice-status", "");
  if (route && terminal) drawMap();
  renderFlight();
}

function drawMap() {
  const floor = terminal.floors.find((entry) => entry.number === mapFloor) || terminal.floors[0];
  const nodes = new Map(terminal.nodes.map((node) => [node.id, node]));
  const here = currentNode();
  const gate = route.nodes.at(-1);
  $("floors").replaceChildren(...terminal.floors.map((entry) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button " + (entry.number === floor.number ? "primary" : "secondary");
    button.textContent = entry.number + "-й этаж";
    button.setAttribute("aria-pressed", String(entry.number === floor.number));
    button.addEventListener("click", () => {
      mapFloor = entry.number;
      drawMap();
      $("floors").querySelector('[aria-pressed="true"]').focus();
    });
    return button;
  }));

  const legend = floor.number + "-й этаж. " + (here.floor === floor.number ? "Вы подтвердили точку «" + here.name + "»." : "Вы сейчас на этаже " + here.floor + ".");
  $("map-key").textContent = legend + " Синяя линия показывает оставшийся путь по этажу.";
  const canvas = $("map");
  canvas.width = terminal.width;
  canvas.height = terminal.height;
  canvas.setAttribute("aria-label", $("map-key").textContent);
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const colors = { outline: "#dbe4d8", secure: "#f2e3bc", gates: "#b2d1bb", transport: "#cdc6da", checkin: "#c4dcd8" };
  for (const area of floor.areas) {
    ctx.fillStyle = colors[area.kind] || "#f7f4e9";
    if (area.points) {
      ctx.beginPath();
      for (const pair of area.points.split(" ")) ctx.lineTo(...pair.split(",").map(Number));
      ctx.closePath();
      ctx.fill();
    } else {
      ctx.fillRect(area.x, area.y, area.width, area.height);
    }
  }
  ctx.lineCap = "round";
  for (const [edges, width, color] of [[terminal.edges, 9, "#a2b3a8"], [route.edges.slice(stepIndex), 16, "#1166a1"]]) {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    for (const edge of edges) {
      const from = nodes.get(edge.from);
      const to = nodes.get(edge.to);
      if (from?.floor !== floor.number || to?.floor !== floor.number) continue;
      ctx.moveTo(from.x, from.y);
      ctx.lineTo(to.x, to.y);
    }
    ctx.stroke();
  }
  for (const [node, color, label] of [[gate, "#174b39", String(flight.gate)], [here, "#1166a1", "Вы"]]) {
    if (node.floor !== floor.number) continue;
    ctx.beginPath();
    ctx.arc(node.x, node.y, 34, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.strokeStyle = "white";
    ctx.lineWidth = 5;
    ctx.stroke();
    ctx.fillStyle = "white";
    ctx.font = "bold 29px system-ui";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, node.x, node.y);
  }
}

async function loadRoute(start = "desk_" + flight.desk, restoredStep = 0) {
  const request = ++routeRequest;
  routeStart = start;
  route = null;
  stepIndex = 0;
  routeLoading = true;
  routeFailed = false;
  renderRoute();
  try {
    let loaded;
    let map = demo.terminal;
    if (booking) {
      const query = new URLSearchParams({ from: start, to: "gate_" + flight.gate, accessible: "true" });
      [loaded, map] = await Promise.all([
        api("/api/navigation/route?" + query),
        api("/api/terminal").catch(() => null),
      ]);
    } else {
      const routes = demo.routes[flight.gate];
      loaded = routes?.[start] || routes?.["desk_" + flight.desk];
    }
    if (request !== routeRequest) return;
    if (!loaded) throw new Error("No route");
    terminal = map;
    route = loaded;
    stepIndex = Math.max(0, Math.min(restoredStep, route.steps.length));
    mapFloor = currentNode().floor;
    saveDemoProgress();
  } catch {
    if (request === routeRequest) routeFailed = true;
  } finally {
    if (request === routeRequest) {
      routeLoading = false;
      renderRoute();
    }
  }
}

function setFlight(nextFlight, nextBooking, { alert = "", start, step = 0 } = {}) {
  bookingRequest++;
  flight = nextFlight;
  booking = nextBooking;
  gateAlert = alert;
  refreshError = "";
  message("help-status", "");
  loadRoute(start, step);
}

function selectDemo(reset = false) {
  if (reset) {
    preferences.demoGate = demo.flight.gate;
    preferences.routeStart = undefined;
    preferences.routeStep = 0;
  }
  const gate = preferences.demoGate === demo.alternative_gate ? demo.alternative_gate : demo.flight.gate;
  setFlight({ ...demo.flight, gate }, null, {
    start: preferences.routeStart,
    step: Number(preferences.routeStep) || 0,
  });
}

async function findBooking(code, refresh = false) {
  const request = ++bookingRequest;
  if (!refresh) message("booking-status", "Ищем билет…");
  try {
    const found = await api("/api/tickets/" + encodeURIComponent(code));
    if (request !== bookingRequest) return;
    if (refresh && found.gate === flight.gate && found.desk === flight.desk) {
      flight = found;
      refreshError = "";
      renderRoute();
      return;
    }
    const previousGate = refresh ? flight.gate : found.previous_gate;
    const alert = previousGate && previousGate !== found.gate
      ? "Выход изменился с № " + previousGate + " на № " + found.gate + "."
      : "";
    setFlight(found, code, { alert, start: refresh ? currentNode()?.id : undefined });
    $("booking").value = "";
    $("booking-details").open = false;
    message("booking-status", "");
  } catch (error) {
    if (request !== bookingRequest) return;
    if (refresh) {
      refreshError = "Не удалось обновить рейс. Сверьте данные с табло.";
      renderRoute();
    } else if (code === demo.booking) {
      selectDemo();
      message("booking-status", "Открыт встроенный демо-рейс.");
    } else {
      message("booking-status", error.status === 404 ? "Билет не найден. Проверьте номер брони." : "Связь с базой недоступна. Для пробы откройте ABC123.");
    }
  }
}

function changeStep(offset) {
  if (!route) return;
  stepIndex = Math.min(route.steps.length, Math.max(0, stepIndex + offset));
  mapFloor = currentNode().floor;
  saveDemoProgress();
  renderRoute();
  (offset > 0 && stepIndex < route.steps.length ? $("next-step") : $("step-title")).focus({ preventScroll: true });
}

function applySettings() {
  document.documentElement.classList.toggle("large-text", Boolean(preferences.largeText));
  document.documentElement.classList.toggle("high-contrast", Boolean(preferences.contrast));
  $("large-text").checked = Boolean(preferences.largeText);
  $("contrast").checked = Boolean(preferences.contrast);
  savePreferences();
}

function stopBreathing(finished = false) {
  clearInterval(breathTimer);
  breathTimer = undefined;
  message("breath-phase", finished ? "Упражнение завершено." : "");
  message("breath-time", "");
  $("breath").textContent = "Начать на 1 минуту";
}

function updateBreath() {
  const seconds = Math.max(0, Math.ceil((breathEnd - Date.now()) / 1000));
  if (!seconds) {
    stopBreathing(true);
    return;
  }
  const phase = (60 - seconds) % 10 < 4 ? "Мягкий вдох" : "Медленный выдох";
  if ($("breath-phase").textContent !== phase) message("breath-phase", phase);
  message("breath-time", "Осталось " + seconds + " сек.");
}

document.querySelectorAll("[data-screen-link]").forEach((button) => {
  button.addEventListener("click", () => showScreen(button.dataset.screenLink));
});

$("booking-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const code = $("booking").value.trim().toUpperCase();
  if (code && demo) findBooking(code);
});
$("demo-switch").addEventListener("click", () => {
  if (!demo || booking) return;
  const next = flight.gate === demo.flight.gate ? demo.alternative_gate : demo.flight.gate;
  setFlight({ ...demo.flight, gate: next }, null, {
    alert: "Выход изменился с № " + flight.gate + " на № " + next + ".",
    start: currentNode()?.id,
  });
});
$("open-demo").addEventListener("click", () => selectDemo());
$("refresh-flight").addEventListener("click", () => findBooking(booking, true));
$("retry-route").addEventListener("click", () => loadRoute(routeStart));
$("next-step").addEventListener("click", () => changeStep(1));
$("previous-step").addEventListener("click", () => changeStep(-1));
$("step-title").tabIndex = -1;
$("speak").addEventListener("click", () => {
  speechSynthesis.cancel();
  const speech = new SpeechSynthesisUtterance($("step-title").textContent + ". " + $("step-detail").textContent);
  speech.lang = "ru-RU";
  const voice = speechSynthesis.getVoices().find((entry) => entry.lang.toLowerCase().startsWith("ru"));
  if (voice) speech.voice = voice;
  speech.onerror = (event) => {
    if (!["canceled", "interrupted"].includes(event.error)) {
      message("voice-status", "Русская озвучка недоступна на этом устройстве.");
    }
  };
  speechSynthesis.speak(speech);
});

$("volunteer").addEventListener("click", async () => {
  if (!booking || volunteerRequest) return;
  volunteerRequest = true;
  $("volunteer").disabled = true;
  message("help-status", "Отправляем заявку…");
  if (!preferences.helpSession) {
    preferences.helpSession = crypto.randomUUID();
    savePreferences();
  }
  try {
    const result = await api("/api/help-requests", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind: "vol", session_id: preferences.helpSession, location_node: currentNode()?.id }),
    });
    message("help-status", result.volunteer_name
      ? "Заявка № " + result.id + " принята. Волонтёр — " + result.volunteer_name + "."
      : "Заявка № " + result.id + " принята. Ожидайте назначения волонтёра.");
  } catch {
    message("help-status", "Не удалось подтвердить отправку. Позвоните в справочную или попробуйте снова.");
  } finally {
    volunteerRequest = false;
    $("volunteer").disabled = false;
  }
});

$("breath").addEventListener("click", () => {
  if (breathTimer) {
    stopBreathing();
    return;
  }
  breathEnd = Date.now() + 60000;
  $("breath").textContent = "Завершить упражнение";
  updateBreath();
  breathTimer = setInterval(updateBreath, 250);
});

$("large-text").addEventListener("change", (event) => {
  preferences.largeText = event.target.checked;
  applySettings();
});
$("contrast").addEventListener("change", (event) => {
  preferences.contrast = event.target.checked;
  applySettings();
});

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  $("install").hidden = false;
});
$("install").addEventListener("click", async () => {
  if (!installPrompt) return;
  const prompt = installPrompt;
  installPrompt = undefined;
  $("install").hidden = true;
  await prompt.prompt();
});
window.addEventListener("appinstalled", () => {
  installPrompt = undefined;
  $("install").hidden = true;
  $("install-guide").hidden = true;
});
if (matchMedia("(display-mode: standalone)").matches || navigator.standalone) $("install-guide").hidden = true;

applySettings();
fetch("./demo.json").then((response) => {
  if (!response.ok) throw new Error("Demo unavailable");
  return response.json();
}).then((data) => {
  demo = data;
  $("help-phone").href = demo.phone;
  $("official-map").href = demo.terminal.source_url;
  selectDemo();
}).catch(() => {
  message("gate-alert", "Не удалось загрузить приложение. Обновите страницу при подключении к интернету.");
});

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("./sw.js").then(() => navigator.serviceWorker.ready).then(() => {
    message("offline-status", "Демо-рейс и учебный маршрут готовы к работе офлайн.");
  }).catch(() => {
    message("offline-status", "Для офлайн-режима откройте приложение по HTTPS.");
  });
} else {
  message("offline-status", "Для установки и офлайн-режима нужен браузер с поддержкой приложения по HTTPS.");
}
