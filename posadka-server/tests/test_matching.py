from fastapi.testclient import TestClient

from posadka_server.matching import compatibility


def request_payload(**changes):
    data = {
        "session_id": "passenger-1", "flight_id": 1, "flight_number": "SU 1234", "display_name": "Анна",
        "pace": "slow", "language": "ru", "arrival_time": "13:00",
        "meeting_node": "cafe_1", "consent": True,
    }
    data.update(changes)
    return data


def test_matching_requires_flight_language_and_time():
    request = request_payload(flight_id=1, flight_number="SU 1234")
    candidate = request_payload(session_id="other", display_name="Нина")
    assert compatibility(request, candidate)["score"] == 100
    assert compatibility(request, {**candidate, "flight_id": 2}) is None
    assert compatibility(request, {**candidate, "language": "en"}) is None
    assert compatibility(request, {**candidate, "arrival_time": "15:00"}) is None


def test_matching_explains_score():
    request = request_payload(flight_id=1, pace="fast")
    candidate = request_payload(session_id="other", pace="slow", arrival_time="13:40", meeting_node="info_1")
    result = compatibility(request, candidate)
    assert result["score"] == 76
    assert any("Один рейс" in reason for reason in result["reasons"])
    assert any("Темп ходьбы совместим" in reason for reason in result["reasons"])


def register(client, name, email, desktop=False):
    response = client.post("/api/account/register", params={"desktop": str(desktop).lower()},
                           json={"name": name, "email": email, "password": "test-pass-2026"})
    assert response.status_code == 201, response.text
    return response.json()


def test_invitation_between_desktop_and_website(app):
    with TestClient(app) as desktop, TestClient(app) as web, TestClient(app) as stranger:
        assert stranger.get("/api/buddy").status_code == 401
        anna = register(desktop, "Анна Иванова", "anna@example.test", desktop=True)
        desktop.headers["Authorization"] = f"Bearer {anna['token']}"
        register(web, "Нина Петрова", "nina@example.test")
        register(stranger, "Пётр", "petr@example.test")
        payload = {"flight_id": 1, "consent": True, "pace": "slow"}
        assert web.post("/api/buddy/search", json=payload).json()["candidate"] is None
        candidate = desktop.post("/api/buddy/search", json=payload).json()["candidate"]
        assert candidate["display_name"] == "Нина"
        assert candidate["score"] == 100

        response = desktop.post("/api/buddy/invite", json={"candidate_id": candidate["id"]})
        assert response.status_code == 201, response.text
        outgoing = response.json()["match"]
        assert outgoing["status"] == "pending" and outgoing["outgoing"]
        incoming = web.get("/api/buddy").json()
        assert incoming["match"]["id"] == outgoing["id"]
        assert incoming["match"]["display_name"] == "Анна"
        assert incoming["match"]["meeting_time"] == "13:00"
        assert incoming["match"]["meeting_floor"] == 3
        assert incoming["match"]["outgoing"] is False
        assert [notice["kind"] for notice in incoming["notifications"]] == ["invite"]

        path = f"/api/buddy/matches/{outgoing['id']}"
        acceptance = {"status": "accepted"}
        assert desktop.patch(path, json=acceptance).status_code == 409
        assert stranger.patch(path, json=acceptance).status_code == 404
        assert web.patch(path, json=acceptance).json()["match"]["status"] == "accepted"
        assert web.patch(path, json=acceptance).json()["notifications"] == []
        notice, = desktop.get("/api/buddy").json()["notifications"]
        assert notice["kind"] == "accepted" and notice["display_name"] == "Нина"
        read_path = f"/api/buddy/notifications/{notice['id']}/read"
        assert stranger.post(read_path).status_code == 200
        assert desktop.get("/api/buddy").json()["notifications"] == [notice]
        assert desktop.post(read_path).status_code == 200
        assert desktop.get("/api/buddy").json()["notifications"] == []
        assert desktop.post("/api/buddy/cancel").json()["active"] is False
        assert web.get("/api/buddy").json()["match"] is None


def test_login_with_same_account_and_profile(app, client):
    new_account = register(client, "Анна", "Anna@example.test")["account"]
    payload = {"flight_id": 1, "consent": True}
    assert client.post("/api/buddy/search", json=payload).json()["active"] is True
    assert client.post("/api/account/logout").status_code == 200
    assert client.get("/api/account").status_code == 401
    with TestClient(app) as desktop:
        response = desktop.post("/api/account/login?desktop=true",
                                json={"email": "anna@example.test", "password": "test-pass-2026"})
        assert response.json()["account"] == new_account
        desktop.headers["Authorization"] = f"Bearer {response.json()['token']}"
        assert desktop.get("/api/buddy").json()["active"] is True


def test_declining_invitation_and_flight_constraints(app, client):
    register(client, "Анна", "anna@example.test")
    with TestClient(app) as other:
        register(other, "Нина", "nina@example.test")
        assert client.post("/api/buddy/search", json={"flight_id": 1, "consent": False}).status_code == 422
        assert client.post("/api/buddy/search", json={"flight_id": 1, "consent": True}).json()["candidate"] is None
        assert other.post("/api/buddy/search", json={"flight_id": 2, "consent": True}).json()["candidate"] is None
        candidate = other.post("/api/buddy/search", json={"flight_id": 1, "consent": True}).json()["candidate"]
        match = other.post("/api/buddy/invite", json={"candidate_id": candidate["id"]}).json()["match"]
        assert client.patch(f"/api/buddy/matches/{match['id']}", json={"status": "declined"}).status_code == 200
        state = other.get("/api/buddy").json()
        assert state["match"] is None and state["notifications"] == [] and state["candidate"] is None
