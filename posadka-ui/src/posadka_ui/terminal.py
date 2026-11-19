from __future__ import annotations

from typing import Any, Dict, List

from posadka_core import Session, build_route, flight_for

from .html import esc

ROAD_NODES = ("cafe_1", "board_1", "lift_1")
GLYPHS = {
    "help_point": "?", "lift": "↕", "stairs": "≡", "board": "▦", "cafe": "К",
    "toilet": "WC", "info": "i", "security": "✓", "entrance": "↓", "rest": "II",
    "medical": "+", "desk": "12",
}


def destination_node(se: Session) -> str:
    return f"gate_{flight_for(se.state).gate}"


def current_road_node(se: Session) -> str:
    if se.state.road >= len(ROAD_NODES):
        return destination_node(se)
    return ROAD_NODES[se.state.road]


def _route_lines(se: Session, floor: int, route: Dict[str, Any]) -> str:
    nodes = {node["id"]: node for node in se.terminal["nodes"]}
    parts: List[str] = []
    for edge in route["edges"]:
        start, end = nodes[edge["from"]], nodes[edge["to"]]
        if start["floor"] == floor and end["floor"] == floor:
            parts.append(f'M {start["x"]} {start["y"]} L {end["x"]} {end["y"]}')
    if not parts:
        return ""
    path = " ".join(parts)
    return (f'<path d="{path}" fill="none" stroke="var(--card)" stroke-width="16" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{path}" fill="none" stroke="var(--route)" stroke-width="7" '
            'stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="13 10"/>'
            f'<circle class="map-traveler" r="12" fill="var(--help)" stroke="var(--fg)" stroke-width="4">'
            f'<animateMotion dur="7s" repeatCount="indefinite" path="{path}"/></circle>')


def render_terminal_plan(se: Session, floor_number: int, route: Dict[str, Any]) -> str:
    floor = next(f for f in se.terminal["floors"] if f["number"] == floor_number)
    nodes = [n for n in se.terminal["nodes"]
             if n["floor"] == floor_number and n["kind"] != "waypoint"]
    current = current_road_node(se)
    areas = "".join(
        f'<rect class="terminal-area area-{esc(a["kind"])}" x="{a["x"]}" y="{a["y"]}" '
        f'width="{a["width"]}" height="{a["height"]}" rx="8"/>'
        f'<text class="terminal-zone" x="{a["x"] + 14}" y="{a["y"] + 27}">{esc(a["label"])}</text>'
        for a in floor["areas"]
    )
    fixtures = "".join(
        f'<rect class="terminal-fixture fixture-{esc(f["kind"])}" x="{f["x"]}" y="{f["y"]}" '
        f'width="{f["width"]}" height="{f["height"]}" rx="3"/>' for f in floor["fixtures"]
    )
    markers = []
    for node in nodes:
        glyph = node.get("short_name") if node["kind"] == "gate" else GLYPHS.get(node["kind"], "•")
        glyph = glyph or node["name"][:1]
        label = node.get("short_name") or node["name"]
        is_current = node["id"] == current
        is_end = node["id"] == route["end"]
        markers.append(
            f'<g class="terminal-poi{" current" if is_current else ""}{" destination" if is_end else ""}">'
            f'<title>{esc(node["name"])}. {esc(node.get("description") or "")}</title>'
            f'<circle cx="{node["x"]}" cy="{node["y"]}" r="{28 if is_current else 23}"/>'
            f'<text class="poi-glyph" x="{node["x"]}" y="{node["y"] + 6}" text-anchor="middle">{esc(glyph)}</text>'
            f'<text class="poi-name" x="{node["x"]}" y="{node["y"] + 48}" text-anchor="middle">{esc(label)}</text></g>'
        )
    gate = flight_for(se.state).gate
    return (f'<div class="map-scroll"><svg class="map terminal-plan" viewBox="0 0 {se.terminal["width"]} {se.terminal["height"]}" '
            f'role="img" aria-label="Подробный план: {esc(floor["name"])}. Маршрут до выхода № {gate}">'
            '<rect class="terminal-shell" x="24" y="24" width="952" height="552" rx="17"/>'
            f'{areas}{fixtures}{_route_lines(se, floor_number, route)}{"".join(markers)}</svg></div>')


def render_navigator(se: Session) -> str:
    start = current_road_node(se)
    gate = flight_for(se.state).gate
    route = build_route(start, destination_node(se), accessible=True, terminal=se.terminal)
    nodes = {node["id"]: node for node in se.terminal["nodes"]}
    automatic_floor = nodes[start]["floor"]
    floor_number = se.state.map_floor or automatic_floor
    if floor_number not in [f["number"] for f in se.terminal["floors"]]:
        floor_number = automatic_floor
    tabs = "".join(
        f'<button class="small{" selected" if floor["number"] == floor_number else ""}" '
        f'data-act="mapFloor:{floor["number"]}" aria-pressed="{str(floor["number"] == floor_number).lower()}">'
        f'{floor["number"]} этаж</button>' for floor in se.terminal["floors"]
    )
    steps = "".join(
        f'<li><b>{esc(step["title"])}</b><span>{esc(step["detail"])}</span>'
        f'<small>{step["floor"]} этаж</small></li>' for step in route["steps"][:4]
    )
    accuracy = se.terminal.get("map_accuracy", "Демонстрационная схема терминала")
    return (f'<main><div class="mut">{esc(accuracy)}</div>'
            '<h1>Пулково · план терминала</h1>'
            f'<div class="map-floor-tabs">{tabs}</div>'
            f'{render_terminal_plan(se, floor_number, route)}'
            f'<div class="card route-total"><b>До выхода № {gate}</b>'
            f'<span>{route["distance_m"]} м · около {route["duration_min"]} мин · без лестниц</span></div>'
            f'<ol class="nav-steps">{steps}</ol>'
            '<div class="actions"><button class="primary" data-act="back">Назад к дороге</button></div></main>')
