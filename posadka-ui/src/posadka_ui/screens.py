"""Экраны: функция state -> HTML-фрагмент <main>…</main>."""
from __future__ import annotations

from typing import Callable, Dict

from posadka_core import STEPS, Session, flight_for, fmt, road_left
from posadka_core.data import (DEMO_BOOKING, DEMO_CHANGED_GATE, HELP_PHONE_HREF, HELP_PHONE_TEXT,
                              LAST_STEP, ROAD_STEP, WAIT_STEP)

from .html import esc
from .terminal import render_navigator


def progress(se: Session) -> str:
    n = min(se.state.step + 1, 7)
    return (f'<div class="progress" role="progressbar" aria-valuemin="1" aria-valuemax="7" '
            f'aria-valuenow="{n}"><i style="width:{n / 7 * 100}%"></i></div>')


def departure_stages(step: int) -> str:
    stages = ("Регистрация", "Досмотр", "Выход")
    active = sum(step >= boundary for boundary in (2, WAIT_STEP, LAST_STEP))
    items = []
    for index, name in enumerate(stages):
        attrs = ""
        if index == active:
            attrs = ' aria-current="step"'
        elif index < active:
            attrs = f' class="complete" aria-label="{name} — пройдено"'
        items.append(f'<li{attrs}><span>{name}</span></li>')
    return f'<ol class="departure-stages" aria-label="Этапы до посадки">{"".join(items)}</ol>'


def start(se: Session) -> str:
    return ('<main><h1>Посадка без стресса</h1>'
            '<p class="lead">Поможем спокойно дойти до самолёта. Нужен только ваш билет.</p>'
            '<div class="card"><label for="booking">Номер брони (6 букв и цифр)</label>'
            f'<input type="text" id="booking" data-in="booking" maxlength="6" autocomplete="off" '
            f'autocapitalize="characters" placeholder="например, ABC123" value="{esc(se.state.booking)}"></div>'
            '<p class="mut">Билет загружается из общей базы. Без сервера можно открыть готовый пример рейса.</p>'
            '<div class="actions"><button class="primary" data-act="bookingGo">Найти мой рейс</button>'
            '<button data-act="demoTicket">Открыть пример рейса</button>'
            '<button data-act="go:buddy">Найти попутчика</button></div></main>')


def pace(se: Session) -> str:
    return ('<main><h1>Как вы обычно ходите?</h1>'
            '<p class="lead">Мы рассчитаем время в пути так, чтобы вам хватило.</p>'
            '<div class="actions" style="margin-top:0">'
            '<button data-act="pace:fast">Обычно</button>'
            '<button data-act="pace:slow">Медленно</button>'
            '<button data-act="pace:aid">С остановками, с палкой или коляской</button></div></main>')


def flight(se: Session) -> str:
    s = se.state
    f = flight_for(s)
    st = se.flight_status()
    change = s.flight.get("previous_gate")
    gate_notice = (f'<p class="gate-change">Выход изменился: № {esc(change)} → № {f.gate}</p>' if change else "")
    demo_gate = ""
    if s.booking in ("", DEMO_BOOKING):
        if f.gate == DEMO_CHANGED_GATE:
            demo_gate = '<button class="small" data-act="demoGate:reset">Повторить демо</button>'
        else:
            demo_gate = '<button class="small" data-act="demoGate:change">Показать смену выхода</button>'
    demo = ('<details class="demo"><summary>Демонстрационные часы</summary>'
            f'<p style="margin:.3rem 0">Сейчас в приложении: <b>{fmt(s.clock)}</b></p>'
            '<div class="row"><button data-act="tick:5">+5 мин</button><button data-act="tick:15">+15 мин</button>'
            '<button data-act="tick:30">+30 мин</button></div>'
            '<button class="link small" data-act="reset" style="margin-top:.3rem">Сбросить время и шаги</button></details>')
    return ('<main><div class="card flight-card"><div class="flight-meta"><h1>Мой рейс</h1>'
            f'<span>{esc(f.number)}</span></div><p class="flight-cities">{esc(f.origin)} — {esc(f.destination)}</p>'
            '<dl class="flight-metrics">'
            f'<div><dt>Посадка</dt><dd>{fmt(f.board)}</dd></div>'
            f'<div><dt>Выход</dt><dd>№ {f.gate}</dd></div>'
            f'</dl><p class="mut flight-departure">Вылет в {fmt(f.dep)}</p>{gate_notice}</div>'
            f'<div class="status {st.c}" aria-live="polite"><b>{esc(st.h)}</b>{esc(st.p)}</div>'
            f'{departure_stages(s.step)}'
            '<div class="actions flight-actions"><button class="primary" data-act="whatNow">Что мне сейчас делать?</button>'
            '<div class="row"><button data-act="go:map">План терминала</button><button data-act="read">Озвучить</button></div>'
            f'{demo_gate}<details class="flight-more"><summary>Ещё действия</summary>'
            '<button data-act="go:buddy">Найти попутчика</button>'
            f'<button data-act="go:calm">Успокоиться</button>{demo}</details></div></main>')


def step(se: Session) -> str:
    s = se.state
    title, detail = se.step_instruction()
    first = '' if s.step == 0 else '<button class="link" data-act="prevStep">← Предыдущий шаг</button>'
    if s.step == WAIT_STEP:
        advice = se.flight_status()
        title, detail = advice.h, advice.p
        if se.ready_to_walk():
            main = '<button class="primary" data-act="whatNow">Идти к выходу</button>'
        else:
            main = ('<button class="primary" data-act="go:map">Посмотреть дорогу заранее</button>'
                    '<button data-act="go:calm">Подышать вместе</button>')
    elif s.step == ROAD_STEP:
        main = '<button class="primary" data-act="whatNow">Продолжить путь</button>'
    elif s.step >= LAST_STEP:
        main = '<button class="primary" data-act="go:flight">Мой рейс</button>'
    else:
        main = '<button class="primary" data-act="next">Готово, дальше</button>'
    return (f'<main>{progress(se)}<div class="mut">Шаг {s.step + 1} из {len(STEPS)}</div>'
            f'<h1 class="big" style="font-size:2rem">{esc(title)}</h1><p class="lead">{esc(detail)}</p>'
            f'<div class="actions">{main}<button data-act="read">Прочитать вслух</button>{first}</div></main>')


def road(se: Session) -> str:
    s = se.state
    route = se.route()
    if not route:
        return ('<main><h1>Дорога к выходу</h1><p class="lead">Для этого выхода нет маршрута. '
                'Сверьтесь с указателями или обратитесь за помощью.</p>'
                '<button data-act="go:map">Открыть план</button></main>')
    if s.road >= len(route["steps"]):
        return ('<main><h1>Вы у выхода</h1><p class="lead">Сверьтесь с номером на табло.</p>'
                '<button class="primary" data-act="go:flight">Мой рейс</button></main>')
    r = route["steps"][s.road]
    last = s.road == len(route["steps"]) - 1
    until_board = flight_for(s).board - s.clock
    left = road_left(s, se.terminal)
    board_txt = f'До начала посадки {until_board} мин.' if until_board > 0 else 'Проверьте статус посадки на табло.'
    return (f'<main><div class="arrow" aria-hidden="true">{r["arrow"]}</div>'
            f'<h1 class="center">{esc(r["title"])}</h1><p class="lead center">{esc(r["detail"])}</p>'
            f'<p class="mut center road-step">Шаг {s.road + 1} из {len(route["steps"])}</p>'
            f'<div class="card center">До выхода около <b>{left} мин.</b><br><span class="mut">{board_txt}</span></div>'
            f'<div class="actions"><button class="primary" data-act="roadNext">{"Я у выхода" if last else "Я дошёл, дальше"}</button>'
            '<div class="row"><button data-act="go:map">Карта</button><button data-act="read">Вслух</button></div></div></main>')


def map_(se: Session) -> str:
    return render_navigator(se)


def calm(se: Session) -> str:
    b = se.state.breath
    if b:
        title = 'Дышим вместе' if b.mode == "breath" else 'Спокойные слова'
        circle = '<div class="circle" aria-hidden="true"></div>' if b.mode == "breath" else ''
        return (f'<main><h1 class="center">{title}</h1>{circle}'
                f'<p class="big center" id="calmText" style="font-size:2rem" aria-live="polite">{esc(b.text)}</p>'
                f'<p class="center mut" id="calmLeft">Осталось {b.left} сек.</p>'
                '<div class="actions"><button class="primary" data-act="calmStop">Закончить</button></div></main>')
    return ('<main><h1>Успокоиться</h1><p class="lead">Две минуты, чтобы перевести дух.</p>'
            '<div class="actions" style="margin-top:0"><button class="primary" data-act="calm:breath">Дышим вместе (2 минуты)</button>'
            '<button data-act="calm:words">Спокойные слова (1 минута)</button></div></main>')


def account(se: Session) -> str:
    if se.account:
        return (f'<main><h1>Аккаунт пассажира</h1><p>{esc(se.account["name"])}</p>'
                '<button class="primary" data-act="go:buddy">Попутчики</button>'
                '<button data-act="logout">Выйти из аккаунта</button></main>')
    mode = se.state.screen
    if mode == "account":
        return ('<main><h1>Аккаунт пассажира</h1>'
                '<button class="primary" data-act="go:register">Зарегистрироваться</button>'
                '<button data-act="go:login">Войти</button></main>')
    register = mode == "register"
    title = "Регистрация пассажира" if register else "Вход в аккаунт"
    submit = "Зарегистрироваться" if register else "Войти"
    name = ('<label>Ваше имя<input type="text" name="name" maxlength="80" autocomplete="given-name" required></label>'
            if register else "")
    autocomplete = "new-password" if register else "current-password"
    minimum = ' minlength="8"' if register else ""
    alternate = ('<button class="link" data-act="go:login">У меня уже есть аккаунт</button>' if register else
                 '<button class="link" data-act="go:register">Зарегистрироваться</button>')
    return (f'<main><h1>{title}</h1><form class="card account-form" data-account-mode="{mode}">'
            f'{name}<label>Электронная почта<input type="email" name="email" maxlength="254" autocomplete="username" required></label>'
            f'<label>Пароль<input type="password" name="password" autocomplete="{autocomplete}" maxlength="128"{minimum} required></label>'
            f'<button class="primary" type="submit">{submit}</button></form>{alternate}</main>')


def buddy(se: Session) -> str:
    data = se.buddy_online
    match = data.get("match")
    candidate = data.get("candidate")
    if match:
        match_id = int(match["id"])
        if match["status"] == "accepted":
            title = f'Встреча подтверждена · {esc(match["display_name"])}'
            actions = '<button data-act="buddyCancel">Отменить встречу</button>'
        elif match["outgoing"]:
            title = f'Приглашение отправлено · {esc(match["display_name"])}'
            actions = '<p>Ждём ответа пассажира.</p><button data-act="buddyCancel">Отменить приглашение</button>'
        else:
            title = f'Приглашение от пассажира · {esc(match["display_name"])}'
            actions = (f'<button class="primary" data-act="buddyAccept:{match_id}">Принять</button>'
                       f'<button data-act="buddyDecline:{match_id}">Отклонить</button>')
        body = (f'<div class="card"><h2>{title}</h2><p>Рейс {esc(match["flight_number"])}</p>'
                f'<p>Встреча в {esc(match["meeting_time"])} · {esc(match["meeting_name"])}'
                f' · {match["meeting_floor"]} этаж</p></div>{actions}')
    elif candidate:
        reasons = "".join(f'<li>{esc(reason)}</li>' for reason in candidate["reasons"])
        body = (f'<div class="card"><h2>Подходит пассажир · {esc(candidate["display_name"])}</h2>'
                f'<p>Совместимость {candidate["score"]}%</p><ul class="buddy-reasons">{reasons}</ul></div>'
                f'<button class="primary" data-act="buddyInvite:{int(candidate["id"])}">Отправить приглашение</button>'
                '<button data-act="buddyCancel">Отменить поиск</button>')
    elif data.get("active"):
        body = (f'<div class="card"><h2>Ищем попутчика на рейс {esc(data["flight_number"])}</h2>'
                '<p>Здесь появится подходящий пассажир или входящее приглашение.</p></div>'
                '<button data-act="buddyCancel">Отменить поиск</button>')
    elif se.state.buddy_data.get("status") == "demo":
        body = ('<div class="card"><h2>Офлайн-пример · Нина</h2>'
                '<p>Один рейс, спокойный темп, встреча у кафе.</p></div>'
                '<button data-act="buddyCancel">Закрыть пример</button>')
    elif not se.account:
        body = ('<p>Создайте аккаунт пассажира или войдите в уже существующий. Один аккаунт работает на сайте и в приложении.</p>'
                '<button class="primary" data-act="go:register">Зарегистрироваться</button>'
                '<button data-act="go:login">Войти</button>'
                '<button data-act="buddyDemo">Открыть офлайн-пример</button>')
    elif not se.state.ticket:
        body = '<p>Добавьте билет, чтобы найти попутчика на свой рейс.</p>'
    else:
        body = ('<p>Сравним темп ходьбы и время прибытия пассажиров вашего рейса. '
                'Согласившись на поиск, вы покажете им своё первое имя.</p>'
                '<button class="primary" data-act="buddyFind">Согласен, начать поиск</button>')
    notices = ""
    for notice in data.get("notifications", ()):
        if notice["kind"] == "accepted":
            notices += (f'<div class="status ok"><b>Попутчик принял приглашение</b>'
                        f'<p>{esc(notice["display_name"])} подтвердил(а) встречу.</p>'
                        f'<button class="small" data-act="buddyRead:{int(notice["id"])}">Понятно</button></div>')
    return (f'<main><h1>Попутчики</h1>{notices}{body}'
            '<button data-act="back">Назад</button></main>')


def help_(se: Session) -> str:
    staff = ('<a class="btn primary" style="background:var(--main);color:var(--mainfg);border-color:var(--main)" '
             f'href="{HELP_PHONE_HREF}">Позвонить в службу помощи<br>{HELP_PHONE_TEXT}</a>')
    request = se.state.help_request
    status = request.get("status")
    if status in ("new", "assigned"):
        name = request.get("volunteer_name")
        text = f"Назначен помощник: {esc(name)}" if status == "assigned" and name else "Заявка принята"
        vol = (f'<div class="card" role="status"><b>{text}</b>'
               '<p class="mut">Демонстрационная заявка</p></div>'
               '<button data-act="volCancel">Отменить заявку</button>')
    else:
        text = {"cancelled": "Заявка отменена", "done": "Заявка закрыта"}.get(status)
        vol = '<button data-act="vol">Позвать добровольца</button>'
        if text:
            vol = f'<p role="status">{text}</p>{vol}'
    return ('<main><h1>Помощь рядом</h1><p class="lead">Не волнуйтесь, вам помогут.</p>'
            f'<div class="actions" style="margin-top:0">{staff}{vol}<button data-act="back">Назад</button></div></main>')


def settings(se: Session) -> str:
    s = se.state

    def sel(cond: bool) -> str:
        return ' aria-pressed="true"' if cond else ' aria-pressed="false"'

    voice = 'Читать подсказки вслух: включено' if s.speak else 'Читать подсказки вслух: выключено'
    return ('<main><h1>Мой вид</h1>'
            '<div class="set"><label>Размер текста</label><div class="three">'
            f'<button data-act="size:0"{sel(s.size == 0)}>Крупно</button>'
            f'<button data-act="size:1"{sel(s.size == 1)}>Очень крупно</button>'
            f'<button data-act="size:2"{sel(s.size == 2)}>Максимум</button></div></div>'
            '<div class="set"><label>Цвета</label>'
            f'<button data-act="contrastToggle"{sel(s.contrast == 2)}>Высокая контрастность</button></div>'
            '<div class="set"><label>Голос</label>'
            f'<button data-act="speakToggle"{sel(s.speak)}>{voice}</button>'
            '<div class="mut voice-label" id="voice-label" role="status"></div>'
            '<button class="small" id="voice-download" type="button" hidden>Загрузить голос «Денис»</button>'
            '<button class="small" data-act="voiceSample">Послушать пример</button></div>'
            '<div class="set"><label>Как вы ходите</label><div class="three">'
            f'<button data-act="pace:fast"{sel(s.pace == "fast")}>Обычно</button>'
            f'<button data-act="pace:slow"{sel(s.pace == "slow")}>Медленно</button>'
            f'<button data-act="pace:aid"{sel(s.pace == "aid")}>С остановками</button></div></div>'
            '<div class="actions"><button class="primary" data-act="back">Готово</button></div></main>')


SCREENS: Dict[str, Callable[[Session], str]] = {
    "start": start, "pace": pace, "flight": flight, "step": step, "road": road,
    "account": account, "register": account, "login": account,
    "map": map_, "calm": calm, "buddy": buddy, "help": help_, "settings": settings,
}
