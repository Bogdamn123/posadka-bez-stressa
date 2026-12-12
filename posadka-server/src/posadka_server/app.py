"""HTTP API (FastAPI): общая точка входа для сайта и приложения.

Эндпоинты:
    GET   /api/health              — проверка, что сервер жив
    GET   /api/flight              — демо-рейс и подсказки (из posadka-core)
    PUT   /api/sessions/{id}       — приложение сохраняет снимок состояния
    GET   /api/sessions/{id}       — прочитать снимок
    POST  /api/events              — событие приложения (помощь, волонтёр…)
    GET   /api/flights             — расписание рейсов (?date=YYYY-MM-DD)
    GET   /api/flights/{number}    — ближайший рейс по номеру
    GET   /api/flights/{id}/updates — история изменений рейса
    GET   /api/tickets/{number}    — билет + данные рейса + тип помощи (SSR)
    GET   /api/terminal            — план этажей и навигационный граф
    GET   /api/navigation/route    — маршрут (?from=…&to=…&accessible=true)
    GET   /api/volunteers          — волонтёры на смене
    GET   /api/staff               — организаторы и сотрудники
    GET   /api/shifts              — смены волонтёров (?date=YYYY-MM-DD)
    GET   /api/passengers          — пассажиры
    POST  /api/passengers          — добавить пассажира
    GET   /api/passengers/{id}     — карточка пассажира с билетами
    GET   /api/assistance-types    — справочник типов помощи (IATA SSR)
    GET   /api/pois                — точки на схеме терминала (?kind=gate…)
    GET   /api/announcements       — активные объявления организаторов
    POST  /api/announcements       — новое объявление
    /api/account/*                — регистрация и вход пассажира
    /api/buddy/*                  — поиск, приглашения и уведомления
    POST  /api/help-requests       — заявка на помощь (автоназначение волонтёра)
    GET   /api/help-requests       — заявки (?status=new|assigned|done|cancelled)
    PATCH /api/help-requests/{id}  — сменить статус заявки / оценить помощь
    POST  /api/feedback            — совместимый API отзывов (сайт не использует)
    GET   /api/feedback            — исторические отзывы
    GET   /api/stats               — служебная статистика
    GET   /download/...            — установщик приложения (статика)
    GET   /                        — сайт (статика из posadka-site)
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Literal, Optional
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .accounts import Accounts
from .buddy import Buddies
from .db import Database, database_url


class SessionIn(BaseModel):
    state: Dict[str, Any]


class EventIn(BaseModel):
    kind: str = Field(min_length=1, max_length=64)
    session_id: Optional[str] = None
    payload: Optional[Dict[str, Any]] = None


class FeedbackIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=2000)
    rating: int = Field(default=5, ge=1, le=5)


class HelpRequestIn(BaseModel):
    kind: str = Field(min_length=1, max_length=64)
    session_id: Optional[str] = None
    note: Optional[str] = Field(default=None, max_length=500)
    ssr_code: Optional[str] = Field(default=None, max_length=8)
    location_node: Optional[str] = Field(default=None, max_length=80)


class HelpRequestPatch(BaseModel):
    status: Optional[str] = None
    rating: Optional[int] = None
    session_id: Optional[str] = None


class PassengerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=40)
    language: str = Field(default="ru", max_length=8)
    notes: Optional[str] = Field(default=None, max_length=1000)


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=2000)


class LoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class RegisterIn(LoginIn):
    name: str = Field(min_length=1, max_length=80)


class BuddySearchIn(BaseModel):
    flight_id: int = Field(gt=0, le=2147483647)
    pace: Literal["slow", "fast", "aid"] = "slow"
    consent: bool
    arrival_time: Optional[str] = Field(default=None, max_length=5)


class BuddyInviteIn(BaseModel):
    candidate_id: int = Field(gt=0, le=2147483647)


class BuddyResponseIn(BaseModel):
    status: Literal["accepted", "declined"]


ACCOUNT_COOKIE = "posadka_account"
ACCOUNT_MAX_AGE = 30 * 24 * 60 * 60


def _flight_out(f: Dict[str, Any]) -> Dict[str, Any]:
    """Добавляет человекочитаемые поля времени и даты."""
    out = dict(f)
    out["dep_time"] = f["dep_at"][11:16]
    out["board_time"] = f["board_at"][11:16]
    out["date"] = f["dep_at"][:10]
    return out


def default_site_dir() -> Path:
    """`posadka-site/` рядом с `posadka-server/`."""
    return Path(__file__).resolve().parents[3] / "posadka-site"


def create_app(dsn: "str | None" = None,
               site_dir: "Path | str | None" = None) -> FastAPI:
    db = Database(dsn or database_url())
    accounts = Accounts(db)
    buddies = Buddies(db)
    app = FastAPI(title="Посадка без стресса — API", version="1.0.0")
    app.state.db = db

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> Dict[str, Any]:
        return {"ok": True}

    @app.get("/api/flight")
    def flight() -> Dict[str, Any]:
        from posadka_core import data

        f = data.FLIGHT
        demo = db.get_ticket(data.DEMO_BOOKING)
        return {
            "number": f.number,
            "origin": f.origin,
            "destination": f.destination,
            "dep": f.dep,
            "board": f.board,
            "gate": demo["gate"] if demo else f.gate,
            "desk": f.desk,
            "dep_time": f"{f.dep // 60:02d}:{f.dep % 60:02d}",
            "board_time": f"{f.board // 60:02d}:{f.board % 60:02d}",
            "steps_total": len(data.STEPS),
            "pace_names": data.PACE_NAME,
            "help_phone": data.HELP_PHONE_TEXT,
        }

    @app.put("/api/sessions/{session_id}")
    def put_session(session_id: str, body: SessionIn) -> Dict[str, Any]:
        db.upsert_session(session_id, body.state)
        return {"ok": True, "id": session_id}

    @app.get("/api/sessions/{session_id}")
    def get_session(session_id: str) -> Dict[str, Any]:
        data = db.get_session(session_id)
        if data is None:
            raise HTTPException(status_code=404, detail="Сессия не найдена")
        return data

    @app.post("/api/events", status_code=201)
    def post_event(body: EventIn) -> Dict[str, Any]:
        event_id = db.add_event(body.kind, body.session_id, body.payload)
        return {"ok": True, "id": event_id}

    # ---------- рейсы и билеты ----------
    @app.get("/api/flights")
    def flights(date: Optional[str] = None) -> Dict[str, Any]:
        return {"items": [_flight_out(f) for f in db.list_flights(date)]}

    @app.get("/api/flights/{number}")
    def flight_by_number(number: str) -> Dict[str, Any]:
        f = db.get_flight_by_number(number)
        if f is None:
            raise HTTPException(status_code=404, detail="Рейс не найден")
        return _flight_out(f)

    @app.get("/api/flights/{flight_id}/updates")
    def flight_updates(flight_id: int) -> Dict[str, Any]:
        return {"items": db.list_flight_updates(flight_id)}

    @app.get("/api/tickets/{number}")
    def ticket(number: str) -> Dict[str, Any]:
        t = db.get_ticket(number)
        if t is None:
            raise HTTPException(status_code=404, detail="Билет не найден")
        return _flight_out(t)

    @app.put("/api/demo/gate")
    def demo_gate(changed: bool) -> Dict[str, Any]:
        updated = db.set_demo_gate(changed)
        if updated is None:
            raise HTTPException(status_code=404, detail="Демонстрационный рейс недоступен")
        return _flight_out(updated)

    # ---------- волонтёры и организаторы ----------
    @app.get("/api/volunteers")
    def volunteers() -> Dict[str, Any]:
        return {"items": db.list_volunteers()}

    @app.get("/api/staff")
    def staff() -> Dict[str, Any]:
        return {"items": db.list_staff()}

    @app.get("/api/shifts")
    def shifts(date: Optional[str] = None) -> Dict[str, Any]:
        return {"items": db.list_shifts(date)}

    # ---------- пассажиры и типы помощи ----------
    @app.get("/api/passengers")
    def passengers() -> Dict[str, Any]:
        return {"items": db.list_passengers()}

    @app.post("/api/passengers", status_code=201)
    def post_passenger(body: PassengerIn) -> Dict[str, Any]:
        return {"ok": True, "id": db.add_passenger(body.name.strip(), body.phone,
                                                   body.language, body.notes)}

    @app.get("/api/passengers/{passenger_id}")
    def passenger(passenger_id: int) -> Dict[str, Any]:
        p = db.get_passenger(passenger_id)
        if p is None:
            raise HTTPException(status_code=404, detail="Пассажир не найден")
        return p

    @app.get("/api/assistance-types")
    def assistance_types() -> Dict[str, Any]:
        return {"items": db.list_assistance_types()}

    # ---------- план терминала, маршруты и объявления ----------
    @app.get("/api/terminal")
    def terminal() -> Dict[str, Any]:
        return db.get_terminal()

    @app.get("/api/navigation/route")
    def navigation_route(start: str = Query(alias="from"), end: str = Query(alias="to"),
                         accessible: bool = True) -> Dict[str, Any]:
        try:
            return db.build_route(start, end, accessible)
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))

    @app.get("/api/pois")
    def pois(kind: Optional[str] = None) -> Dict[str, Any]:
        return {"items": db.list_pois(kind)}

    @app.get("/api/announcements")
    def announcements() -> Dict[str, Any]:
        return {"items": db.list_announcements()}

    @app.post("/api/announcements", status_code=201)
    def post_announcement(body: AnnouncementIn) -> Dict[str, Any]:
        return {"ok": True, "id": db.add_announcement(body.title.strip(), body.text.strip())}

    def verify_origin(request: Request) -> None:
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower():
            raise HTTPException(status_code=403, detail="Запрос с другого сайта")

    def account_token(request: Request) -> str:
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            return authorization[7:]
        if request.method != "GET":
            verify_origin(request)
        return request.cookies.get(ACCOUNT_COOKIE, "")

    def current_account(request: Request) -> dict:
        account = accounts.get(account_token(request))
        if not account:
            raise HTTPException(status_code=401, detail="Войдите в аккаунт пассажира")
        return account

    def sign_in(body: LoginIn, name: Optional[str], request: Request,
                response: Response, desktop: bool) -> dict:
        verify_origin(request)
        try:
            account, token = accounts.sign_in(body.email, body.password, name)
        except FileExistsError as error:
            raise HTTPException(status_code=409, detail=str(error))
        except PermissionError as error:
            raise HTTPException(status_code=401, detail=str(error))
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error))
        response.headers["Cache-Control"] = "no-store"
        if desktop:
            return {"account": account, "token": token}
        response.set_cookie(ACCOUNT_COOKIE, token, max_age=ACCOUNT_MAX_AGE, httponly=True,
                            secure=request.url.scheme == "https", samesite="strict")
        return {"account": account}

    @app.post("/api/account/register", status_code=201)
    def register(body: RegisterIn, request: Request, response: Response, desktop: bool = False) -> dict:
        return sign_in(body, body.name, request, response, desktop)

    @app.post("/api/account/login")
    def login(body: LoginIn, request: Request, response: Response, desktop: bool = False) -> dict:
        return sign_in(body, None, request, response, desktop)

    @app.get("/api/account")
    def account(response: Response, passenger: dict = Depends(current_account)) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return passenger

    @app.post("/api/account/logout")
    def logout(request: Request, response: Response) -> dict:
        accounts.sign_out(account_token(request))
        response.delete_cookie(ACCOUNT_COOKIE)
        return {"ok": True}

    @app.get("/api/buddy")
    def buddy_view(response: Response, passenger: dict = Depends(current_account)) -> dict:
        response.headers["Cache-Control"] = "no-store"
        return buddies.view(passenger["id"])

    @app.post("/api/buddy/search")
    def buddy_search(body: BuddySearchIn, passenger: dict = Depends(current_account)) -> dict:
        try:
            return buddies.search(passenger, body.flight_id, body.pace, body.consent, body.arrival_time)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error))

    @app.post("/api/buddy/invite", status_code=201)
    def buddy_invite(body: BuddyInviteIn, passenger: dict = Depends(current_account)) -> dict:
        try:
            return buddies.invite(passenger["id"], body.candidate_id)
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error))

    @app.patch("/api/buddy/matches/{match_id}")
    def buddy_response(match_id: int, body: BuddyResponseIn, passenger: dict = Depends(current_account)) -> dict:
        try:
            return buddies.respond(passenger["id"], match_id, body.status)
        except LookupError as error:
            raise HTTPException(status_code=404, detail=str(error))
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error))

    @app.post("/api/buddy/cancel")
    def buddy_cancel(passenger: dict = Depends(current_account)) -> dict:
        return buddies.cancel(passenger["id"])

    @app.post("/api/buddy/notifications/{notification_id}/read")
    def buddy_read(notification_id: int, passenger: dict = Depends(current_account)) -> dict:
        buddies.read(passenger["id"], notification_id)
        return {"ok": True}

    # ---------- заявки на помощь ----------
    @app.post("/api/help-requests", status_code=201)
    def post_help_request(body: HelpRequestIn) -> Dict[str, Any]:
        return db.create_help_request(body.kind, body.session_id, body.note, body.ssr_code,
                                      body.location_node)

    @app.get("/api/help-requests")
    def get_help_requests(status: Optional[str] = None,
                          limit: int = 50) -> Dict[str, Any]:
        return {"items": db.list_help_requests(status, max(1, min(limit, 200)))}

    @app.get("/api/help-requests/{request_id}")
    def get_help_request(request_id: int, session_id: str) -> Dict[str, Any]:
        result = db.get_help_request(request_id)
        if result is None or result["session_id"] != session_id:
            raise HTTPException(status_code=404, detail="Заявка не найдена")
        return result

    @app.patch("/api/help-requests/{request_id}")
    def patch_help_request(request_id: int, body: HelpRequestPatch) -> Dict[str, Any]:
        if body.session_id is not None:
            get_help_request(request_id, body.session_id)
        try:
            updated = db.update_help_request(request_id, body.status, body.rating)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        if updated is None:
            raise HTTPException(status_code=404, detail="Заявка не найдена")
        return updated

    @app.post("/api/feedback", status_code=201)
    def post_feedback(body: FeedbackIn) -> Dict[str, Any]:
        feedback_id = db.add_feedback(body.name.strip(), body.text.strip(), body.rating)
        return {"ok": True, "id": feedback_id}

    @app.get("/api/feedback")
    def get_feedback(limit: int = 20) -> Dict[str, Any]:
        return {"items": db.list_feedback(max(1, min(limit, 100)))}

    @app.get("/api/stats")
    def stats() -> Dict[str, Any]:
        return db.stats()

    site = Path(site_dir) if site_dir else default_site_dir()
    if site.is_dir():
        app.mount("/", StaticFiles(directory=str(site), html=True), name="site")

    return app
