from __future__ import annotations

from typing import Any, Dict, List

from posadka_core import Session, flight_for, road_left
from posadka_core.data import ROAD_STEP

from .html import esc

GLYPHS = {
    "help_point": "?", "lift": "↕", "stairs": "≡", "board": "▦", "cafe": "К",
    "toilet": "WC", "info": "i", "security": "✓", "entrance": "↓", "rest": "II",
    "medical": "+", "desk": "R",
}


def _plan_path(se: Session, floor: int, edges: List[Dict[str, Any]]) -> str:
    nodes = {node["id"]: node for node in se.terminal["nodes"]}
    parts: List[str] = []
    for edge in edges:
        start, end = nodes[edge["from"]], nodes[edge["to"]]
        if start["floor"] == floor and end["floor"] == floor:
            parts.append(f'M {start["x"]} {start["y"]} L {end["x"]} {end["y"]}')
    return " ".join(parts)


def _area(area: Dict[str, Any]) -> str:
    if area["kind"] == "outline":
        return f'<polygon class="terminal-shell" points="{esc(area["points"])}"/>'
    return (f'<rect class="terminal-area area-{esc(area["kind"])}" x="{area["x"]}" y="{area["y"]}" '
            f'width="{area["width"]}" height="{area["height"]}" rx="3"/>')


def render_terminal_plan(se: Session, floor_number: int, route: Dict[str, Any]) -> str:
    floor = next(f for f in se.terminal["floors"] if f["number"] == floor_number)
    current = se.current_node(route)["id"] if route else ""
    end = route.get("end")
    nodes = [n for n in se.terminal["nodes"] if n["floor"] == floor_number
             and (n["kind"] != "waypoint" or n["id"] == current)]
    areas = "".join(_area(a) for a in floor["areas"])
    labels = "".join(f'<text class="terminal-zone" x="{a["x"] + 12}" y="{a["y"] + 22}">{esc(a["label"])}</text>'
                     for a in floor["areas"] if a.get("label"))
    if not any(a["kind"] == "outline" for a in floor["areas"]):
        areas = '<rect class="terminal-shell" x="24" y="24" width="952" height="552" rx="17"/>' + areas
    fixtures = "".join(
        f'<rect class="terminal-fixture fixture-{esc(f["kind"])}" x="{f["x"]}" y="{f["y"]}" '
        f'width="{f["width"]}" height="{f["height"]}" rx="3"/>' for f in floor["fixtures"]
    )
    markers = []
    for node in nodes:
        is_current = node["id"] == current
        is_end = node["id"] == end
        if node["kind"] in ("gate", "desk"):
            glyph = node["id"].rsplit("_", 1)[-1]
        else:
            glyph = GLYPHS.get(node["kind"], "•")
        markers.append(
            f'<g class="terminal-poi{" current" if is_current else ""}{" destination" if is_end else ""}">'
            f'<title>{esc(node["name"])}. {esc(node.get("description") or "")}</title>'
            f'<circle cx="{node["x"]}" cy="{node["y"]}" r="{23 if is_current else 18}"/>'
            f'<text class="poi-glyph" x="{node["x"]}" y="{node["y"] + 6}" text-anchor="middle">{esc(glyph)}</text></g>'
        )
    gate = flight_for(se.state).gate
    corridors = _plan_path(se, floor_number, se.terminal["edges"])
    path = _plan_path(se, floor_number, route.get("edges", [])[se.state.road:])
    return (f'<div class="map-frame" id="app-map">'
            f'<svg class="map terminal-plan" viewBox="0 0 {se.terminal["width"]} {se.terminal["height"]}" '
            f'role="img" aria-label="Подробный план: {esc(floor["name"])}. Маршрут до выхода № {gate}">'
            f'{areas}{fixtures}<path d="{corridors}" class="terminal-corridors"/>'
            f'<path d="{path}" class="terminal-route-outline"/><path d="{path}" class="terminal-route"/>'
            f'{labels}{"".join(markers)}</svg></div>')


def render_navigator(se: Session) -> str:
    gate = flight_for(se.state).gate
    route = se.route()
    current = se.current_node(route) if route else None
    automatic_floor = current["floor"] if current else se.terminal["floors"][0]["number"]
    floor_number = se.state.map_floor or automatic_floor
    if floor_number not in [f["number"] for f in se.terminal["floors"]]:
        floor_number = automatic_floor
    tabs = "".join(
        f'<button class="small{" selected" if floor["number"] == floor_number else ""}" '
        f'data-act="mapFloor:{floor["number"]}" aria-pressed="{str(floor["number"] == floor_number).lower()}">'
        f'{floor["number"]} этаж</button>' for floor in se.terminal["floors"]
    )
    following = route["steps"][se.state.road:se.state.road + 3] if route else []
    steps = "".join(
        f'<li><b>{esc(step["title"])}</b><span>{esc(step["detail"])}</span>'
        f'<small>{step["floor"]} этаж</small></li>' for step in following
    )
    route_info = (f'<b>До выхода № {gate}</b><span>Около {road_left(se.state, se.terminal)} мин. · без лестниц</span>'
                  f'<span>Последний ориентир: {esc(current["name"])}</span>' if current else
                  '<b>Маршрут недоступен</b><span>Сверьтесь с указателями или обратитесь за помощью.</span>')
    accuracy = se.terminal.get("map_accuracy", "Демонстрационная схема терминала")
    source = esc(se.terminal.get("source_url", "https://pulkovoairport.ru/passengers/map/"))
    action = "whatNow" if se.state.step == ROAD_STEP and se.state.hist[-1:] != ["road"] else "back"
    label = "Продолжить путь" if action == "whatNow" else "Вернуться"
    return (f'<main><h1>План терминала</h1><div class="mut map-source">{esc(accuracy)}. '
            f'<a href="{source}" target="_blank" rel="noopener">Карта аэропорта</a></div>'
            f'<div class="map-floor-tabs">{tabs}</div><div class="map-zoom" aria-label="Масштаб плана">'
            '<button class="small" data-map-zoom="-1" aria-label="Уменьшить">−</button>'
            '<button class="small" data-map-zoom="0" aria-label="Сбросить масштаб">100%</button>'
            '<button class="small" data-map-zoom="1" aria-label="Увеличить">+</button></div>'
            f'{render_terminal_plan(se, floor_number, route or {})}'
            f'<div class="card route-total">{route_info}</div>'
            f'<ol class="nav-steps">{steps}</ol>'
            f'<div class="actions"><button class="primary" data-act="{action}">{label}</button></div></main>')
