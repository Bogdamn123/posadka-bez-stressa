from posadka_core import Session, State
from posadka_ui import build_view, render_app, static_dir
from posadka_ui.screens import SCREENS


def test_static_files_present():
    for name in ("index.html", "style.css", "bridge.js"):
        assert (static_dir() / name).is_file()


def test_every_screen_renders():
    se = Session(State(ticket=True, pace="slow", screen="flight"))
    for name in SCREENS:
        se.state.screen = name
        assert "<main>" in render_app(se)


def test_chrome_rules():
    se = Session(State(ticket=True, pace="slow", screen="flight"))
    assert 'data-act="back"' not in render_app(se)         # на «Рейсе» нет «Назад»
    assert 'data-act="go:help"' in render_app(se)          # есть жёлтая кнопка помощи
    se.state.screen = "settings"
    assert 'data-act="go:help"' not in render_app(se)


def test_view_has_banner_and_effects():
    se = Session(State(ticket=True, pace="slow", screen="flight", speak=True))
    se.dispatch("tick:30")
    v = build_view(se)
    assert v["banner"] and 'data-act="ok"' in v["banner"]
    assert any("say" in e for e in v["effects"])
    assert build_view(se)["effects"] == []                  # эффекты выдаются один раз


def test_escaping():
    se = Session(State(ticket=True, pace="slow", screen="calm"))
    se.dispatch("calm:words")
    assert "Вы всё делаете правильно." in render_app(se)


def test_terminal_plan_uses_navigation_graph():
    se = Session(State(ticket=True, pace="aid", screen="map"))
    html = render_app(se)
    assert "Подробный план" in html
    assert 'data-act="mapFloor:2"' in html
    assert "Пулково" in html
    assert "не инженерный план" in html
    assert "без лестниц" in html
    assert "До выхода № 24" in html
    se.dispatch("mapFloor:2")
    assert se.state.map_floor == 2
    floor_html = render_app(se)
    assert "2 этаж" in floor_html
    assert "Выход № 24" in floor_html


def test_flight_offers_one_primary_action_and_road_starts_with_arrow():
    se = Session(State(ticket=True, pace="slow", screen="flight"))
    flight = render_app(se)
    assert flight.count('class="primary"') == 1
    assert 'data-act="whatNow">Что мне сейчас делать?' in flight
    assert '<li aria-current="step"><span>Регистрация</span></li>' in flight
    assert "Показать дорогу к выходу" not in flight
    se.dispatch("toRoad")
    road = render_app(se)
    assert '<main><div class="arrow"' in road
    assert 'data-act="go:map">Карта' in road


def test_ticket_flight_is_used_in_screens_and_map():
    se = Session()
    se.apply_ticket({
        "number": "GHI789", "flight_number": "SU 2078", "origin": "Москва",
        "destination": "Санкт-Петербург", "dep_time": "16:20", "board_time": "15:50",
        "gate": 8, "desk": 5,
    })
    se.dispatch("pace:slow")
    html = render_app(se)
    assert "Москва — Санкт-Петербург" in html and "SU 2078" in html
    assert "№ 8" in html
    se.dispatch("go:step")
    assert "стойке регистрации № 5" in render_app(se)
    se.dispatch("toRoad"); se.dispatch("go:map")
    map_html = render_app(se)
    assert "До выхода № 8" in map_html
    assert 'aria-label="Подробный план: Вылет · регистрация и досмотр. Маршрут до выхода № 8"' in map_html
