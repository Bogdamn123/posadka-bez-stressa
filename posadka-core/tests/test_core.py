from posadka_core import Session, State, build_route, fmt, leave_at, mins, status, walk_min


def test_fmt_and_words():
    assert fmt(14 * 60 + 5) == "14:05"
    assert fmt(-10) == "23:50"
    assert [mins(n) for n in (1, 2, 5, 11, 21, 112)] == [
        "1 минуту", "2 минуты", "5 минут", "11 минут", "21 минуту", "112 минут"]


def test_walk_and_leave():
    fast, slow, aid = (walk_min(State(pace=pace)) for pace in ("fast", "slow", "aid"))
    assert fast < slow < aid
    assert slow == walk_min(State()) == build_route("desk_12", "gate_24")["duration_min"]
    assert leave_at(State(pace="fast")) == 14 * 60 - 27 - 10


def test_status_progression():
    s = State(pace="slow", clock=12 * 60 + 40)
    assert status(s).c == "ok"
    s.clock = leave_at(s) - 5; assert status(s).c == "soft"
    s.clock = leave_at(s); assert status(s).c == "go"
    s.step = 6; assert status(s).h == "Вы у выхода"


def test_start_flow_and_persist():
    se = Session()
    assert se.state.screen == "start"
    se.dispatch("demoTicket"); assert se.state.screen == "pace"
    se.dispatch("pace:slow"); assert se.state.screen == "flight"
    se.dispatch("go:step"); se.dispatch("back"); assert se.state.screen == "flight"
    restored = Session(State.from_dict(se.state.to_dict()))
    assert restored.state.screen == "flight" and restored.state.pace == "slow"


def test_notifications_on_tick():
    se = Session(State(ticket=True, pace="slow", screen="flight"))
    L = leave_at(se.state)
    se.state.clock = L - 20
    se.dispatch("tick:5"); assert se.banner[0] == "Скоро начнётся посадка"
    se.dispatch("ok"); assert se.banner is None
    se.dispatch("tick:15"); assert se.banner[0].startswith("Пора идти")


def test_road_to_gate():
    se = Session(State(ticket=True, pace="slow", screen="flight"))
    se.dispatch("go:step"); se.dispatch("toRoad")
    for _ in se.route()["steps"]:
        se.dispatch("roadNext")
    assert (se.state.screen, se.state.step, se.state.hist) == ("step", 6, ["flight"])


def test_main_action_follows_departure_progress():
    se = Session(State(ticket=True, pace="slow", screen="flight"))
    se.dispatch("whatNow")
    assert se.state.screen == "step"
    assert "регистрации" in se.flight_status().h
    for _ in range(4):
        se.dispatch("next")
    se.dispatch("back")
    se.dispatch("whatNow")
    assert se.state.screen == "step"
    assert not se.ready_to_walk()
    se.dispatch("go:map")
    assert se.route()["start"] == "security_exit"
    se.dispatch("back")
    se.dispatch("back")
    se.state.clock = leave_at(se.state, se.terminal)
    se.dispatch("whatNow")
    assert se.state.screen == "road"
    assert se.route()["start"] == "security_exit"
    se.dispatch("roadNext")
    se.dispatch("back")
    se.dispatch("whatNow")
    assert se.state.screen == "road" and se.state.road == 1


def test_calm_cycle_and_speech():
    se = Session(State(ticket=True, pace="slow", screen="flight", speak=True))
    se.dispatch("go:calm"); se.dispatch("calm:words")
    assert se.calm_active
    out = None
    for _ in range(60):
        out = se.calm_tick()
    assert out["finished"] and not se.calm_active
    assert se.banner[0] == "Вы сделали хорошее дело"
    assert any("say" in e for e in se.take_effects())


def test_history_cap_and_back_default():
    se = Session(State(ticket=True, pace="slow", screen="flight"))
    for _ in range(30):
        se.dispatch("go:settings")
    assert len(se.state.hist) == 20
    se.state.hist = []; se.dispatch("back"); assert se.state.screen == "flight"


def test_accessible_terminal_route():
    from posadka_core import build_route

    route = build_route("desk_12", "gate_24", accessible=True)
    assert route["node_ids"][0] == "desk_12"
    assert route["node_ids"][-1] == "gate_24"
    assert route["floors"] == [2, 3]
    assert "lift_1" in route["node_ids"] and "lift_2" in route["node_ids"]
    assert "stairs_1" not in route["node_ids"]
    assert route["distance_m"] > 0 and route["duration_min"] > 0
    assert any(step["kind"] == "lift" for step in route["steps"])


def test_terminal_route_can_use_stairs():
    from posadka_core import build_route

    route = build_route("stairs_1", "gate_24", accessible=False)
    assert "stairs_1" in route["node_ids"] and "stairs_2" in route["node_ids"]


def test_terminal_route_rejects_unknown_point():
    from posadka_core import build_route
    import pytest

    with pytest.raises(ValueError):
        build_route("unknown", "gate_24")


def test_ticket_changes_flight_and_persists():
    se = Session()
    se.apply_ticket({
        "number": "GHI789", "flight_number": "SU 2078", "origin": "Москва",
        "destination": "Санкт-Петербург", "dep_time": "16:20", "board_time": "15:50",
        "dep_at": "2026-11-16T16:20", "board_at": "2026-11-16T15:50", "gate": 8, "desk": 5,
    })
    assert se.state.screen == "pace"
    assert se.state.booking == "GHI789"
    restored = Session(State.from_dict(se.state.to_dict()))
    assert restored.state.flight["number"] == "SU 2078"
    assert restored.state.flight["gate"] == 8
    assert restored.route()["end"] == "gate_8"
    assert leave_at(restored.state) == 15 * 60 + 50 - 46


def test_gate_change_rebuilds_from_confirmed_landmark():
    se = Session(State(ticket=True, pace="slow", screen="flight"))
    se.dispatch("toRoad")
    old_route = se.route()
    for _ in range(old_route["node_ids"].index("lift_2")):
        se.dispatch("roadNext")
    se.change_demo_gate(True)
    route = se.route()
    assert route["node_ids"][0] == "lift_2"
    assert route["end"] == "gate_25"
    assert route["steps"] != old_route["steps"]
    assert se.state.road == 0 and se.state.screen == "road"
    restored = Session(State.from_dict(se.state.to_dict()))
    assert restored.route()["start"] == "lift_2"
    assert restored.route()["end"] == "gate_25"
    se.change_demo_gate(False)
    assert se.route()["start"] == "desk_12" and se.route()["end"] == "gate_24"
