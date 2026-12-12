"""Данные демонстрационного терминала и построение маршрутов."""
from __future__ import annotations

import copy
import heapq
import math
from typing import Any, Dict, List, Optional

from .data import SPEED

METERS_PER_UNIT = 0.55

TERMINAL: Dict[str, Any] = {
    "id": "pulkovo-led-passenger-map",
    "name": "Учебный терминал · внутренние вылеты",
    "airport": "Пулково (LED)",
    "is_demo": True,
    "map_accuracy": "Учебный план, не инженерный план Пулково",
    "source_url": "https://pulkovoairport.ru/passengers/map/",
    "width": 1000,
    "height": 600,
    "meters_per_unit": METERS_PER_UNIT,
    "floors": [
        {
            "number": 3,
            "name": "Вылет · регистрация и досмотр",
            "areas": [
                {"kind": "outline", "points": "40,248 52,248 52,62 950,62 950,490 918,490 918,530 567,530 567,564 402,564 402,530 40,530"},
                {"x": 62, "y": 75, "width": 183, "height": 145, "kind": "food", "label": "Кафе"},
                {"x": 257, "y": 75, "width": 199, "height": 145, "kind": "service", "label": "Сервисы"},
                {"x": 479, "y": 75, "width": 218, "height": 104, "kind": "hall", "label": ""},
                {"x": 720, "y": 75, "width": 213, "height": 216, "kind": "secure", "label": "Досмотр"},
                {"x": 65, "y": 345, "width": 335, "height": 79, "kind": "checkin", "label": "Регистрация"},
                {"x": 735, "y": 393, "width": 90, "height": 84, "kind": "transport", "label": ""},
                {"x": 835, "y": 393, "width": 93, "height": 84, "kind": "transport", "label": ""},
            ],
            "fixtures": [
                {"x": 95, "y": 392, "width": 45, "height": 22, "kind": "counter"},
                {"x": 150, "y": 392, "width": 45, "height": 22, "kind": "counter"},
                {"x": 205, "y": 392, "width": 45, "height": 22, "kind": "counter"},
                {"x": 260, "y": 392, "width": 45, "height": 22, "kind": "counter"},
                {"x": 315, "y": 392, "width": 45, "height": 22, "kind": "counter"},
                {"x": 370, "y": 392, "width": 45, "height": 22, "kind": "counter"},
                {"x": 738, "y": 127, "width": 8, "height": 65, "kind": "wall"},
                {"x": 775, "y": 127, "width": 8, "height": 65, "kind": "wall"},
                {"x": 812, "y": 127, "width": 8, "height": 65, "kind": "wall"},
                {"x": 849, "y": 127, "width": 8, "height": 65, "kind": "wall"},
                {"x": 886, "y": 127, "width": 8, "height": 65, "kind": "wall"},
                {"x": 510, "y": 115, "width": 155, "height": 12, "kind": "screen"},
                {"x": 415, "y": 558, "width": 52, "height": 9, "kind": "door"},
                {"x": 501, "y": 558, "width": 52, "height": 9, "kind": "door"},
            ],
        },
        {
            "number": 2,
            "name": "Внутренние вылеты · выходы и ожидание",
            "areas": [
                {"kind": "outline", "points": "42,252 70,252 70,82 91,82 91,50 398,50 398,82 520,82 520,50 621,50 621,82 736,82 736,50 843,50 843,82 924,82 924,260 959,260 959,513 756,513 756,480 330,480 330,523 42,523"},
                {"x": 92, "y": 79, "width": 77, "height": 116, "kind": "gates", "label": ""},
                {"x": 201, "y": 79, "width": 80, "height": 116, "kind": "gates", "label": ""},
                {"x": 310, "y": 79, "width": 86, "height": 116, "kind": "gates", "label": ""},
                {"x": 523, "y": 79, "width": 97, "height": 104, "kind": "gates", "label": ""},
                {"x": 740, "y": 79, "width": 101, "height": 104, "kind": "gates", "label": ""},
                {"x": 55, "y": 345, "width": 99, "height": 127, "kind": "service", "label": ""},
                {"x": 172, "y": 345, "width": 145, "height": 148, "kind": "lounge", "label": "Зал отдыха"},
                {"x": 421, "y": 350, "width": 143, "height": 107, "kind": "food", "label": "Кафе"},
                {"x": 623, "y": 350, "width": 101, "height": 109, "kind": "service", "label": ""},
                {"x": 760, "y": 398, "width": 67, "height": 99, "kind": "transport", "label": ""},
                {"x": 833, "y": 398, "width": 99, "height": 99, "kind": "transport", "label": ""},
            ],
            "fixtures": [
                {"x": 181, "y": 382, "width": 40, "height": 14, "kind": "seat"},
                {"x": 225, "y": 365, "width": 55, "height": 20, "kind": "seat"},
                {"x": 230, "y": 459, "width": 55, "height": 14, "kind": "seat"},
                {"x": 102, "y": 62, "width": 56, "height": 9, "kind": "door"},
                {"x": 212, "y": 62, "width": 55, "height": 9, "kind": "door"},
                {"x": 323, "y": 62, "width": 53, "height": 9, "kind": "door"},
                {"x": 540, "y": 62, "width": 60, "height": 9, "kind": "door"},
                {"x": 762, "y": 62, "width": 60, "height": 9, "kind": "door"},
            ],
        },
    ],
    "nodes": [
        {"id": "entrance", "name": "Вход в терминал", "kind": "entrance", "x": 480, "y": 540, "floor": 3, "description": "Главный вход в общую зону", "hours": "Круглосуточно"},
        {"id": "help_1", "name": "Пункт помощи", "kind": "help_point", "x": 90, "y": 510, "floor": 3, "description": "Вызов сотрудника и специальное сопровождение", "hours": "Круглосуточно"},
        {"id": "desk_12", "name": "Стойка регистрации № 12", "short_name": "Стойка № 12", "kind": "desk", "x": 280, "y": 440, "floor": 3, "description": "Регистрация на рейс и приём багажа"},
        {"id": "desk_13", "name": "Стойка регистрации № 13", "short_name": "Стойка № 13", "kind": "desk", "x": 350, "y": 440, "floor": 3, "description": "Регистрация на рейс и приём багажа"},
        {"id": "info_1", "name": "Информационная стойка", "short_name": "Информация", "kind": "info", "x": 480, "y": 460, "floor": 3, "description": "Справки о рейсах и услугах терминала", "hours": "Круглосуточно"},
        {"id": "cafe_1", "name": "Кафе «Пекарня»", "short_name": "Пекарня", "kind": "cafe", "x": 150, "y": 155, "floor": 3, "description": "Напитки, выпечка и места для отдыха", "hours": "06:00–23:00"},
        {"id": "toilet_1", "name": "Туалет в общей зоне", "short_name": "Туалет", "kind": "toilet", "x": 370, "y": 155, "floor": 3, "description": "В том числе доступная кабина", "accessible": True},
        {"id": "board_1", "name": "Центральное табло", "short_name": "Табло", "kind": "board", "x": 570, "y": 210, "floor": 3, "description": "Актуальные выходы и время посадки"},
        {"id": "security_1", "name": "Предполётный досмотр", "short_name": "Досмотр", "kind": "security", "x": 790, "y": 230, "floor": 3, "description": "Вход в зону вылета после регистрации"},
        {"id": "lift_1", "name": "Лифт на 2 этаж", "short_name": "Лифт", "kind": "lift", "x": 780, "y": 440, "floor": 3, "description": "Доступный подъём в галерею вылета", "accessible": True},
        {"id": "stairs_1", "name": "Лестница на 2 этаж", "short_name": "Лестница", "kind": "stairs", "x": 870, "y": 440, "floor": 3, "description": "Переход в галерею вылета", "accessible": False},
        {"id": "hall_south", "name": "Центральный проход", "kind": "waypoint", "x": 480, "y": 505, "floor": 3},
        {"id": "hall_center", "name": "Центральный зал", "kind": "waypoint", "x": 500, "y": 330, "floor": 3},
        {"id": "hall_west", "name": "Западная галерея", "kind": "waypoint", "x": 280, "y": 285, "floor": 3},
        {"id": "security_exit", "name": "Выход после досмотра", "kind": "waypoint", "x": 850, "y": 335, "floor": 3},
        {"id": "lift_2", "name": "Лифт на 2 этаже", "short_name": "Лифт", "kind": "lift", "x": 780, "y": 440, "floor": 2, "description": "Выход в галерею ожидания", "accessible": True},
        {"id": "stairs_2", "name": "Лестница на 2 этаже", "short_name": "Лестница", "kind": "stairs", "x": 870, "y": 440, "floor": 2, "description": "Выход в галерею ожидания", "accessible": False},
        {"id": "gate_8", "name": "Выход № 8", "short_name": "8", "kind": "gate", "x": 130, "y": 120, "floor": 2, "description": "Выход на посадку рейса SU 2078"},
        {"id": "gate_15", "name": "Выход № 15", "short_name": "15", "kind": "gate", "x": 240, "y": 120, "floor": 2, "description": "Выход на посадку рейса DP 452"},
        {"id": "gate_23", "name": "Выход № 23", "short_name": "23", "kind": "gate", "x": 350, "y": 120, "floor": 2, "description": "Выход на посадку"},
        {"id": "gate_24", "name": "Выход № 24", "short_name": "24", "kind": "gate", "x": 570, "y": 120, "floor": 2, "description": "Выход на посадку рейса SU 1234"},
        {"id": "gate_25", "name": "Выход № 25", "short_name": "25", "kind": "gate", "x": 790, "y": 120, "floor": 2, "description": "Выход на посадку"},
        {"id": "cafe_2", "name": "Кафе в зоне вылета", "short_name": "Кафе", "kind": "cafe", "x": 490, "y": 400, "floor": 2, "description": "Напитки и лёгкие закуски", "hours": "06:00–23:00"},
        {"id": "toilet_2", "name": "Туалет в зоне вылета", "short_name": "Туалет", "kind": "toilet", "x": 670, "y": 400, "floor": 2, "description": "В том числе доступная кабина", "accessible": True},
        {"id": "rest_2", "name": "Зона тихого отдыха", "short_name": "Отдых", "kind": "rest", "x": 250, "y": 430, "floor": 2, "description": "Кресла с подлокотниками в спокойной части галереи"},
        {"id": "medical_2", "name": "Медицинский пункт", "short_name": "Медпункт", "kind": "medical", "x": 90, "y": 400, "floor": 2, "description": "Первая медицинская помощь", "hours": "Круглосуточно"},
        {"id": "concourse_east", "name": "Восточная галерея", "kind": "waypoint", "x": 780, "y": 330, "floor": 2},
        {"id": "concourse_center", "name": "Центр галереи ожидания", "kind": "waypoint", "x": 570, "y": 290, "floor": 2},
        {"id": "concourse_west", "name": "Западная галерея", "kind": "waypoint", "x": 350, "y": 290, "floor": 2},
        {"id": "gate_24_hall", "name": "Указатель на выход № 24", "kind": "waypoint", "x": 570, "y": 200, "floor": 2},
    ],
    "edges": [
        {"from": "entrance", "to": "hall_south"},
        {"from": "hall_south", "to": "help_1"},
        {"from": "hall_south", "to": "desk_12"},
        {"from": "hall_south", "to": "desk_13"},
        {"from": "hall_south", "to": "info_1"},
        {"from": "hall_south", "to": "hall_center"},
        {"from": "desk_12", "to": "hall_west"},
        {"from": "info_1", "to": "hall_center"},
        {"from": "hall_west", "to": "cafe_1"},
        {"from": "hall_west", "to": "toilet_1"},
        {"from": "hall_west", "to": "hall_center"},
        {"from": "hall_center", "to": "board_1"},
        {"from": "board_1", "to": "security_1"},
        {"from": "security_1", "to": "security_exit"},
        {"from": "security_exit", "to": "lift_1"},
        {"from": "security_exit", "to": "stairs_1"},
        {"from": "lift_1", "to": "lift_2", "kind": "lift", "accessible": True, "distance": 12},
        {"from": "stairs_1", "to": "stairs_2", "kind": "stairs", "accessible": False, "distance": 8},
        {"from": "lift_2", "to": "concourse_east"},
        {"from": "stairs_2", "to": "concourse_east"},
        {"from": "concourse_east", "to": "concourse_center"},
        {"from": "concourse_east", "to": "gate_25"},
        {"from": "concourse_east", "to": "toilet_2"},
        {"from": "concourse_center", "to": "gate_24_hall"},
        {"from": "concourse_center", "to": "cafe_2"},
        {"from": "concourse_center", "to": "concourse_west"},
        {"from": "concourse_west", "to": "gate_8"},
        {"from": "concourse_west", "to": "gate_15"},
        {"from": "concourse_west", "to": "gate_23"},
        {"from": "concourse_west", "to": "rest_2"},
        {"from": "concourse_west", "to": "medical_2"},
        {"from": "concourse_west", "to": "cafe_2"},
        {"from": "gate_24_hall", "to": "gate_24"},
    ],
}


def terminal_payload() -> Dict[str, Any]:
    return copy.deepcopy(TERMINAL)


def _edge_distance(edge: Dict[str, Any], nodes: Dict[str, Dict[str, Any]]) -> float:
    if edge.get("distance") is not None:
        return float(edge["distance"])
    a, b = nodes[edge["from"]], nodes[edge["to"]]
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"]) * METERS_PER_UNIT


def walking_duration(distance: int, vertical: int, pace: str = "slow") -> int:
    return math.ceil(distance / (SPEED[pace] * 60)) + vertical * 2


def build_route(start: str, end: str, accessible: bool = True,
                terminal: Optional[Dict[str, Any]] = None, pace: str = "slow") -> Dict[str, Any]:
    data = terminal or TERMINAL
    nodes = {n["id"]: n for n in data["nodes"]}
    if start not in nodes or end not in nodes:
        raise ValueError("Неизвестная точка маршрута")
    adjacency: Dict[str, List[Dict[str, Any]]] = {node_id: [] for node_id in nodes}
    for edge in data["edges"]:
        if accessible and not edge.get("accessible", True):
            continue
        for source, target in ((edge["from"], edge["to"]), (edge["to"], edge["from"])):
            adjacency[source].append({**edge, "from": source, "to": target})
    distances: Dict[str, float] = {start: 0.0}
    previous: Dict[str, Dict[str, Any]] = {}
    queue: List[Any] = [(0.0, start)]
    while queue:
        distance, node_id = heapq.heappop(queue)
        if distance != distances.get(node_id):
            continue
        if node_id == end:
            break
        for edge in adjacency[node_id]:
            candidate = distance + _edge_distance(edge, nodes)
            if candidate < distances.get(edge["to"], math.inf):
                distances[edge["to"]] = candidate
                previous[edge["to"]] = edge
                heapq.heappush(queue, (candidate, edge["to"]))
    if end not in distances:
        raise ValueError("Маршрут с такими параметрами не найден")
    path_edges: List[Dict[str, Any]] = []
    cursor = end
    while cursor != start:
        edge = previous[cursor]
        path_edges.append(edge)
        cursor = edge["from"]
    path_edges.reverse()
    node_ids = [start] + [e["to"] for e in path_edges]
    remaining_distance = distances[end]
    remaining_vertical = sum(e.get("kind") in ("lift", "stairs") for e in path_edges)
    total = int(round(remaining_distance / 5.0) * 5)
    duration = max(1, walking_duration(total, remaining_vertical, pace)) if path_edges else 0
    steps: List[Dict[str, Any]] = []
    for index, edge in enumerate(path_edges):
        target = nodes[edge["to"]]
        source = nodes[edge["from"]]
        kind = edge.get("kind", "walk")
        edge_distance = _edge_distance(edge, nodes)
        distance = int(round(edge_distance / 5.0) * 5)
        remaining_m = int(round(remaining_distance / 5.0) * 5)
        remaining_min = max(1, walking_duration(remaining_m, remaining_vertical, pace))
        if kind in ("lift", "stairs"):
            direction = "Поднимитесь" if target["floor"] > source["floor"] else "Спуститесь"
            arrow = "⇧" if target["floor"] > source["floor"] else "⇩"
            transport = "на лифте" if kind == "lift" else "по лестнице"
            title = f"{direction} {transport} на {target['floor']} этаж"
            detail = f"Выйдите на {target['floor']} этаже." if kind == "lift" else "Держитесь за поручень."
        else:
            turn = "Продолжайте движение"
            arrow = "↑"
            if index:
                before = nodes[path_edges[index - 1]["from"]]
                v1 = (source["x"] - before["x"], source["y"] - before["y"])
                v2 = (target["x"] - source["x"], target["y"] - source["y"])
                cross = v1[0] * v2[1] - v1[1] * v2[0]
                dot = v1[0] * v2[0] + v1[1] * v2[1]
                angle = math.degrees(math.atan2(cross, dot))
                if angle > 40:
                    turn = "Поверните направо"
                    arrow = "→"
                elif angle < -40:
                    turn = "Поверните налево"
                    arrow = "←"
            elif len(path_edges) > 1:
                turn = "Начните движение"
            title = turn
            detail = f"Идите к ориентиру «{target['name']}»"
            if distance:
                detail += f" — около {distance} м."
        steps.append({"title": title, "detail": detail, "floor": target["floor"],
                      "node_id": target["id"], "distance_m": distance, "kind": kind, "arrow": arrow,
                      "remaining_m": remaining_m, "remaining_min": remaining_min})
        remaining_distance -= edge_distance
        remaining_vertical -= kind in ("lift", "stairs")
    return {
        "start": start,
        "end": end,
        "accessible": accessible,
        "node_ids": node_ids,
        "nodes": [nodes[node_id] for node_id in node_ids],
        "edges": path_edges,
        "distance_m": total,
        "duration_min": duration,
        "floors": sorted({nodes[node_id]["floor"] for node_id in node_ids}),
        "steps": steps,
    }
