from fastapi.testclient import TestClient

from posadka_server import create_app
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


def test_api_finds_and_cancels_buddy(tmp_path):
    app = create_app(db_path=tmp_path / "matching.db", site_dir=tmp_path / "no-site")
    with TestClient(app) as client:
        response = client.post("/api/buddy-requests", json=request_payload())
        assert response.status_code == 201
        result = response.json()
        assert result["status"] == "matched"
        match = result["match"]
        assert match["display_name"] == "Нина"
        assert match["score"] == 100
        assert match["status"] == "pending"
        assert match["meeting_node"] == "cafe_1"
        assert any("Один рейс" in reason for reason in match["reasons"])

        forbidden = client.patch(f"/api/buddy-matches/{match['id']}",
                                 json={"session_id": "passenger-1", "status": "accepted"})
        assert forbidden.status_code == 422
        accepted = client.patch(f"/api/buddy-matches/{match['id']}",
                                json={"session_id": "demo-nina", "status": "accepted"})
        assert accepted.status_code == 200
        assert accepted.json()["status"] == "accepted"
        repeated = client.post("/api/buddy-requests", json=request_payload()).json()
        assert repeated["match"]["status"] == "accepted"

        cancelled = client.post("/api/buddy-requests/cancel", json={"session_id": "passenger-1"})
        assert cancelled.json()["status"] == "cancelled"


def test_api_returns_searching_for_other_flight(tmp_path):
    app = create_app(db_path=tmp_path / "matching.db", site_dir=tmp_path / "no-site")
    with TestClient(app) as client:
        response = client.post("/api/buddy-requests", json=request_payload(flight_id=None, flight_number="SU 2078"))
        assert response.status_code == 201
        assert response.json() == {"status": "searching", "match": None}


def test_api_requires_consent(tmp_path):
    app = create_app(db_path=tmp_path / "matching.db", site_dir=tmp_path / "no-site")
    with TestClient(app) as client:
        response = client.post("/api/buddy-requests", json=request_payload(consent=False))
        assert response.status_code == 422
