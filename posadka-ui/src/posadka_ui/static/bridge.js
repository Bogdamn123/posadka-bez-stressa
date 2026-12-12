"use strict";
/* Тонкий мост: вся логика и вёрстка — в Python, здесь только
   передача кликов, подстановка готового HTML, озвучка и секундный таймер. */
var app = document.getElementById("app");
var banner = document.getElementById("banner");
var calmTimer = null;
var inFlight = null;
var mapZoom = 100;
var useNaturalVoice = false;
var voiceDownloadSupported = false;
var voiceDownloading = false;
var voiceDownloadFailed = false;
var speechVersion = 0;
var speechAudio = null;

function applyMapZoom() {
  var map = document.querySelector("#app-map svg");
  if (!map) return;
  document.querySelector('[data-map-zoom="0"]').textContent = mapZoom + "%";
  map.dataset.fullViewBox ||= map.getAttribute("viewBox");
  var [, , fullWidth, fullHeight] = map.dataset.fullViewBox.split(" ").map(Number);
  var width = fullWidth * 100 / mapZoom;
  var height = fullHeight * 100 / mapZoom;
  var point = map.querySelector(".terminal-poi.current circle") || map.querySelector(".terminal-poi.destination circle");
  var centerX = point ? Number(point.getAttribute("cx")) : fullWidth / 2;
  var centerY = point ? Number(point.getAttribute("cy")) : fullHeight / 2;
  var x = Math.max(0, Math.min(fullWidth - width, centerX - width / 2));
  var y = Math.max(0, Math.min(fullHeight - height, centerY - height / 2));
  map.setAttribute("viewBox", [x, y, width, height].join(" "));
}

function stopSpeech() {
  speechVersion += 1;
  if (speechAudio) {
    speechAudio.pause();
    speechAudio = null;
  }
  window.speechSynthesis?.cancel();
}

function systemSpeech(text) {
  if (!window.speechSynthesis) return;
  var utterance = new SpeechSynthesisUtterance(text);
  var russian = speechSynthesis.getVoices().filter(function (voice) { return /^ru(?:-|$)/i.test(voice.lang); });
  var voice = russian.find(function (item) { return /natural|нейро/i.test(item.name); }) || russian[0];
  if (voice) utterance.voice = voice;
  utterance.lang = "ru-RU";
  utterance.rate = 0.92;
  speechSynthesis.speak(utterance);
}

async function say(text) {
  if (!text.trim()) return;
  stopSpeech();
  var version = speechVersion;
  if (useNaturalVoice) {
    try {
      var wav = await window.pywebview.api.speech_audio(text);
      if (version !== speechVersion) return;
      if (wav) {
        var audio = new Audio("data:audio/wav;base64," + wav);
        speechAudio = audio;
        audio.onended = function () { if (speechAudio === audio) speechAudio = null; };
        await audio.play();
        return;
      }
    } catch (error) {
      if (version !== speechVersion) return;
    }
  }
  systemSpeech(text);
}

function runEffects(list) {
  (list || []).forEach(function (e) {
    if (e.say !== undefined) say(e.say);
    if (e.cancel_speech) stopSpeech();
  });
}

function showVoiceStatus() {
  var label = document.getElementById("voice-label");
  var button = document.getElementById("voice-download");
  if (!label || !button) return;
  if (voiceDownloading) label.textContent = "Загружаем голос…";
  else if (voiceDownloadFailed) label.textContent = "Не удалось загрузить голос. Попробуйте ещё раз.";
  else label.textContent = useNaturalVoice ? "Денис · работает офлайн" : "Системный голос";
  button.hidden = !voiceDownloadSupported || useNaturalVoice;
  button.disabled = voiceDownloading;
}

async function downloadVoice() {
  if (voiceDownloading) return;
  voiceDownloading = true;
  voiceDownloadFailed = false;
  showVoiceStatus();
  try {
    useNaturalVoice = await window.pywebview.api.download_voice();
  } catch (error) {
    useNaturalVoice = false;
  } finally {
    voiceDownloading = false;
    voiceDownloadFailed = !useNaturalVoice;
    showVoiceStatus();
  }
}

function apply(v) {
  if (v.html === undefined) {
    if (v.banner) { banner.innerHTML = v.banner; banner.hidden = false; }
    return;
  }
  var previousMain = app.querySelector("main");
  var openChoices = app.querySelector(".flight-more[open]");
  var openClock = app.querySelector(".demo[open]");
  var focused = document.activeElement?.getAttribute("data-act");
  document.documentElement.setAttribute("data-size", String(v.size));
  document.documentElement.setAttribute("data-contrast", String(v.contrast));
  app.innerHTML = v.html;
  useNaturalVoice = Boolean(v.natural_voice);
  voiceDownloadSupported = Boolean(v.voice_download_supported);
  showVoiceStatus();
  var main = app.querySelector("main");
  if (!v.scroll_top && previousMain) {
    if (openChoices) app.querySelector(".flight-more")?.setAttribute("open", "");
    if (openClock) app.querySelector(".demo")?.setAttribute("open", "");
    main.scrollTop = previousMain.scrollTop;
    if (focused) app.querySelector('[data-act="' + CSS.escape(focused) + '"]')?.focus({ preventScroll: true });
  }
  applyMapZoom();
  if (v.banner) { banner.innerHTML = v.banner; banner.hidden = false; }
  else { banner.hidden = true; }
  runEffects(v.effects);
  if (v.calm_active && !calmTimer) calmTimer = setInterval(calmTick, 1000);
  if (!v.calm_active && calmTimer) { clearInterval(calmTimer); calmTimer = null; }
  if (v.scroll_top) window.scrollTo(0, 0);
}

function call(name, arg) {
  var api = window.pywebview && window.pywebview.api;
  if (!api) return;
  if (inFlight) {
    if (name !== "refresh_flight" && inFlight.name === "refresh_flight") {
      return inFlight.promise.then(function () { return call(name, arg); });
    }
    return;
  }
  var promise = api[name](arg).then(function (view) {
    if (view) apply(view);
  }).catch(function (error) {
    console.error(error);
  }).finally(function () {
    inFlight = null;
  });
  inFlight = { name: name, promise: promise };
  return promise;
}

function calmTick() {
  window.pywebview.api.calm_tick().then(function (r) {
    if (r.view) { apply(r.view); return; }
    var el = document.getElementById("calmText"), lf = document.getElementById("calmLeft");
    if (el) el.textContent = r.text;
    if (lf) lf.textContent = r.left;
    runEffects(r.effects);
  });
}

document.addEventListener("click", function (e) {
  if (e.target.closest("#voice-download")) {
    downloadVoice();
    return;
  }
  var zoom = e.target.closest("[data-map-zoom]");
  if (zoom) {
    var direction = Number(zoom.dataset.mapZoom);
    mapZoom = direction ? Math.max(100, Math.min(250, mapZoom + direction * 50)) : 100;
    applyMapZoom();
    return;
  }
  var el = e.target.closest("[data-act]");
  if (!el) return;
  var action = el.getAttribute("data-act");
  if (action === "bookingGo") {
    var input = document.getElementById("booking");
    action += ":" + (input ? input.value.trim().toUpperCase() : "");
  }
  call("act", action);
});

document.addEventListener("keydown", function (e) {
  if (e.target.id === "booking" && e.key === "Enter") {
    e.preventDefault();
    call("act", "bookingGo:" + e.target.value.trim());
  }
});

document.addEventListener("submit", function (e) {
  var form = e.target.closest("[data-account-mode]");
  if (!form) return;
  e.preventDefault();
  var body = Object.fromEntries(new FormData(form));
  body.mode = form.dataset.accountMode;
  call("account_submit", body);
});

window.addEventListener("pywebviewready", function () {
  call("boot");
  setInterval(function () {
    if (!calmTimer) call("refresh_flight");
  }, 15000);
});
