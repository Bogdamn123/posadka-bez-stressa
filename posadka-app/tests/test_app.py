from posadka_app.api import Api
from posadka_app.app import build_session
from posadka_app.storage import StateStore
from posadka_app.window_state import WindowState, WindowStateStore


def test_state_survives_restart(tmp_path):
    store = StateStore(tmp_path)
    api = Api(build_session(store), store)
    api.boot()
    api.act("demoTicket"); api.act("pace:aid"); api.act("size:2")
    api2 = Api(build_session(StateStore(tmp_path)), StateStore(tmp_path))
    v = api2.boot()
    assert v["size"] == 2 and 'Москва — Сочи' in v["html"]


def test_calm_tick_partial_and_final(tmp_path):
    store = StateStore(tmp_path)
    api = Api(build_session(store), store)
    api.act("demoTicket"); api.act("pace:slow"); api.act("go:calm")
    assert api.act("calm:words")["calm_active"]
    r = api.calm_tick()
    assert r["text"] and r["left"] == "Осталось 59 сек."
    for _ in range(58):
        api.calm_tick()
    last = api.calm_tick()
    assert "view" in last and not last["view"]["calm_active"] and last["view"]["banner"]


def test_broken_state_file_is_ignored(tmp_path):
    (tmp_path / "posadka-bez-stressa-v1.json").write_text("{oops", encoding="utf-8")
    assert build_session(StateStore(tmp_path)).state.screen == "start"


def test_window_state_roundtrip(tmp_path):
    store = WindowStateStore(tmp_path)
    assert store.load().width == 480
    store.save(WindowState(width=500, height=700, x=10, y=20, maximize=True))
    ws = store.load()
    assert (ws.width, ws.x, ws.maximize, ws.minWidth) == (500, 10, True, 360)


class FakeSync:
    account_token = ""

    def fetch_terminal(self):
        return None

    def fetch_ticket(self, number):
        if number != "GHI789":
            return None
        return {"number": number, "flight_number": "SU 2078", "origin": "Москва",
                "destination": "Санкт-Петербург", "dep_time": "16:20",
                "board_time": "15:50", "gate": 8, "desk": 5}

    def push_state(self, state):
        pass

    def push_act_event(self, act, state):
        pass

    def sign_in(self, mode, fields):
        self.account_token = "test-token"
        return {"id": 1, "name": fields["name"]}

    def find_buddy(self, state):
        return {"active": True, "candidate": {"id": 2, "display_name": "Нина", "score": 100,
                                               "reasons": ["Один рейс: SU 1234"]}}

    def account_request(self, path, method="GET", payload=None):
        if path == "buddy/invite":
            assert payload == {"candidate_id": 2}
            return {"active": True, "match": {
                "id": 7, "display_name": "Нина", "outgoing": True, "status": "pending",
                "flight_number": "SU 1234", "meeting_time": "13:00",
                "meeting_name": "Кафе «Пекарня»", "meeting_floor": 3,
            }}
        return {"active": False, "notifications": []}


def test_booking_loads_flight_from_database(tmp_path):
    store = StateStore(tmp_path)
    api = Api(build_session(store), store, FakeSync())
    api.boot()
    result = api.act("bookingGo:GHI789")
    assert "Москва — Санкт-Петербург" not in result["html"]
    result = api.act("pace:slow")
    assert "Москва — Санкт-Петербург" in result["html"]
    assert "SU 2078" in result["html"] and "№ 8" in result["html"]
    restored = Api(build_session(store), store).boot()
    assert "Москва — Санкт-Петербург" in restored["html"]


def test_booking_validation_and_not_found(tmp_path):
    api = Api(build_session(StateStore(tmp_path)), StateStore(tmp_path), FakeSync())
    assert "Проверьте номер" in api.act("bookingGo:x")["banner"]
    assert "Билет не найден" in api.act("bookingGo:NOPE00")["banner"]


def test_buddy_matching_and_cancel(tmp_path):
    api = Api(build_session(StateStore(tmp_path)), StateStore(tmp_path), FakeSync())
    api.act("demoTicket"); api.act("pace:slow"); api.act("go:register")
    result = api.account_submit({"mode": "register", "name": "Анна",
                                 "email": "anna@example.test", "password": "test-secret"})
    assert "Аккаунт пассажира" in result["html"]
    assert "test-secret" not in result["html"]
    api.act("go:buddy")
    result = api.act("buddyFind")
    assert "Подходит пассажир · Нина" in result["html"]
    assert "Совместимость 100%" in result["html"]
    assert "Один рейс: SU 1234" in result["html"]
    result = api.act("buddyInvite:2")
    assert "Приглашение отправлено" in result["html"]
    assert "3 этаж" in result["html"]
    result = api.act("buddyCancel")
    assert "Согласен, начать поиск" in result["html"]

def test_buddy_requires_flight(tmp_path):
    api = Api(build_session(StateStore(tmp_path)), StateStore(tmp_path), FakeSync())
    result = api.act("buddyFind")
    assert "Сначала добавьте рейс" in result["banner"]


def test_offline_help_does_not_claim_a_volunteer_is_on_the_way(tmp_path):
    store = StateStore(tmp_path)
    api = Api(build_session(store), store)
    api.act("demoTicket")
    api.act("pace:slow")
    api.act("go:help")
    result = api.act("vol")
    assert "Не удалось подтвердить отправку" in result["banner"]
    assert "Позвонить в службу помощи" in result["html"]
    assert "Назначен помощник" not in result["html"]
