from __future__ import annotations

from typing import Any, Dict, Optional

PACE_SCORE = {
    ("fast", "fast"): 20, ("slow", "slow"): 20, ("aid", "aid"): 20,
    ("fast", "slow"): 10, ("slow", "fast"): 10,
    ("slow", "aid"): 10, ("aid", "slow"): 10,
    ("fast", "aid"): 0, ("aid", "fast"): 0,
}
PACE_NAMES = {"fast": "обычный", "slow": "спокойный", "aid": "с остановками"}


def minutes(value: str) -> int:
    hours, mins = value.split(":")[:2]
    return int(hours) * 60 + int(mins)


def compatibility(request: Dict[str, Any], candidate: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if request["flight_id"] != candidate["flight_id"]:
        return None
    if request["language"] != candidate["language"]:
        return None
    time_difference = abs(minutes(request["arrival_time"]) - minutes(candidate["arrival_time"]))
    if time_difference > 60:
        return None
    time_score = 20 if time_difference <= 30 else 12
    pace_score = PACE_SCORE.get((request["pace"], candidate["pace"]), 0)
    same_meeting = request["meeting_node"] == candidate["meeting_node"]
    meeting_score = 10 if same_meeting else 4
    score = 40 + time_score + pace_score + 10 + meeting_score
    reasons = [
        f"Один рейс: {request['flight_number']}",
        f"Время в аэропорту отличается не более чем на {time_difference} мин",
        f"Общий язык: {request['language']}",
    ]
    if pace_score == 20:
        reasons.append(f"Одинаковый темп: {PACE_NAMES[request['pace']]}")
    elif pace_score:
        reasons.append("Темп ходьбы совместим")
    if same_meeting:
        reasons.append("Удобное место встречи совпадает")
    return {"score": score, "reasons": reasons}
