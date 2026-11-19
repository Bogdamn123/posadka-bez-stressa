"use strict";
/* Тонкий мост: вся логика и вёрстка — в Python, здесь только
   передача кликов, подстановка готового HTML, озвучка и секундный таймер. */
var app = document.getElementById("app");
var banner = document.getElementById("banner");
var calmTimer = null;

function say(text) {
  if (!window.speechSynthesis) return;
  try {
    speechSynthesis.cancel();
    var u = new SpeechSynthesisUtterance(text);
    u.lang = "ru-RU"; u.rate = 0.85;
    speechSynthesis.speak(u);
  } catch (e) {}
}

function runEffects(list) {
  (list || []).forEach(function (e) {
    if (e.say !== undefined) say(e.say);
    if (e.cancel_speech && window.speechSynthesis) speechSynthesis.cancel();
  });
}

function apply(v) {
  document.documentElement.setAttribute("data-size", String(v.size));
  document.documentElement.setAttribute("data-contrast", String(v.contrast));
  app.innerHTML = v.html;
  if (v.banner) { banner.innerHTML = v.banner; banner.hidden = false; }
  else { banner.hidden = true; }
  runEffects(v.effects);
  if (v.calm_active && !calmTimer) calmTimer = setInterval(calmTick, 1000);
  if (!v.calm_active && calmTimer) { clearInterval(calmTimer); calmTimer = null; }
  if (v.scroll_top) window.scrollTo(0, 0);
}

function call(name, arg) {
  var api = window.pywebview && window.pywebview.api;
  return api[name](arg).then(apply);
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
  var el = e.target.closest("[data-act]");
  if (!el) return;
  var action = el.getAttribute("data-act");
  if (action === "bookingGo") {
    var input = document.getElementById("booking");
    action += ":" + (input ? input.value.trim().toUpperCase() : "");
  }
  call("act", action);
});

window.addEventListener("pywebviewready", function () { call("boot"); });
