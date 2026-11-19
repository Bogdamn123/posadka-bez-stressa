"""Экраны: функция state -> HTML-фрагмент <main>…</main>."""
from __future__ import annotations

from typing import Callable, Dict

from posadka_core import ROAD, STEPS, Session, flight_for, fmt, mins, road_left, status, walk_min
from posadka_core.data import HELP_PHONE_HREF, HELP_PHONE_TEXT
from posadka_core.logic import leave_at

from .html import esc
from .terminal import render_navigator


def progress(se: Session) -> str:
    n = min(se.state.step + 1, 7)
    return (f'<div class="progress" role="progressbar" aria-valuemin="1" aria-valuemax="7" '
            f'aria-valuenow="{n}"><i style="width:{n / 7 * 100}%"></i></div>')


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
    st = status(s)
    demo = ('<div class="demo"><b>Демонстрация.</b> Часы в приложении можно перевести вперёд, '
            'чтобы увидеть напоминания.'
            f'<p style="margin:.3rem 0">Сейчас в приложении: <b>{fmt(s.clock)}</b></p>'
            '<div class="row"><button data-act="tick:5">+5 мин</button><button data-act="tick:15">+15 мин</button>'
            '<button data-act="tick:30">+30 мин</button></div>'
            '<button class="link small" data-act="reset" style="margin-top:.3rem">Начать сначала</button></div>')
    return ('<main><div><div class="mut">Ваш рейс</div>'
            f'<h1>{esc(f.origin)} — {esc(f.destination)}</h1>'
            f'<p class="lead">Вылет в <b>{fmt(f.dep)}</b> · рейс {esc(f.number)}</p></div>'
            f'<div class="card"><div class="mut">Выход на посадку</div><div class="big">№ {f.gate}</div>'
            f'<div class="mut">Посадка начинается в {fmt(f.board)}</div></div>'
            f'<div class="status {st.c}" aria-live="polite"><b>{esc(st.h)}</b>{esc(st.p)}</div>'
            '<div class="actions"><button class="primary" data-act="go:step">Что мне делать сейчас?</button>'
            '<div class="row"><button data-act="go:map">План терминала</button>'
            '<button data-act="go:buddy">Найти попутчика</button></div>'
            f'<button data-act="go:calm">Успокоиться</button>{demo}</div></main>')


def step(se: Session) -> str:
    s = se.state
    st = STEPS[s.step]
    f = flight_for(s)
    title = st["t"].replace("№ 12", f"№ {f.desk}").replace("№ 24", f"№ {f.gate}")
    first = '' if s.step == 0 else '<button class="link" data-act="prevStep">← Предыдущий шаг</button>'
    d = st["d"]
    if s.step == 4:
        d += f" До выхода идти примерно {mins(walk_min(s))}."
        if s.clock >= leave_at(s):
            main = '<button class="primary" data-act="toRoad">Идти к выходу</button>'
        else:
            main = ('<button class="primary" data-act="go:calm">Подышать вместе</button>'
                    '<button data-act="toRoad">Показать дорогу заранее</button>')
    elif s.step == 5:
        main = '<button class="primary" data-act="toRoad">Показать дорогу</button>'
    elif s.step >= 6:
        main = '<button class="primary" data-act="go:flight">Мой рейс</button>'
    else:
        main = '<button class="primary" data-act="next">Готово, дальше</button>'
    return (f'<main>{progress(se)}<div class="mut">Шаг {s.step + 1} из 7</div>'
            f'<h1 class="big" style="font-size:2rem">{esc(title)}</h1><p class="lead">{esc(d)}</p>'
            f'<div class="actions">{main}<button data-act="read">Прочитать вслух</button>{first}</div></main>')


def road(se: Session) -> str:
    s = se.state
    r = ROAD[s.road]
    last = s.road == len(ROAD) - 1
    until_board = flight_for(s).board - s.clock
    left = road_left(s)
    board_txt = f'Посадка начнётся через {mins(until_board)}' if until_board > 0 else 'Посадка уже идёт'
    rest = '<p class="center mut">Скамейка на полпути. Можно присесть.</p>' if r.get("rest") else ''
    title = r["t"].replace("№ 24", f"№ {flight_for(s).gate}")
    return (f'<main>{progress(se)}'
            f'<div class="mut">Дорога · остановка {s.road + 1} из {len(ROAD)}</div>'
            f'<div class="arrow" aria-hidden="true">{r["a"]}</div>'
            f'<h1 class="center" style="font-size:1.7rem">{esc(title)}</h1>'
            f'<div class="card center">До выхода около <b>{mins(left)}</b><br><span class="mut">'
            f'{board_txt}. Вам никуда не нужно торопиться.</span></div>'
            f'{rest}'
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


def buddy(se: Session) -> str:
    data = se.state.buddy_data
    status = data.get("status")
    if status == "matched" and data.get("match"):
        match = data["match"]
        reasons = "".join(f'<li>{esc(reason)}</li>' for reason in match["reasons"])
        confirmation = ("Кандидат подтвердил встречу. Подойдите к месту встречи в указанное время."
                        if match["status"] == "accepted" else
                        "Предложение отправлено. Встреча считается договорённой только после подтверждения кандидатом.")
        body = (f'<div class="card"><span class="buddy-score">Совместимость {match["score"]}%</span>'
                f'<h2>Найден кандидат: {esc(match["display_name"])}</h2>'
                f'<ul class="buddy-reasons">{reasons}</ul>'
                f'<p><b>Место встречи:</b> {esc(match["meeting_name"])}, {match["meeting_floor"]} этаж.</p>'
                f'<p class="mut">{confirmation}</p></div>'
                '<button data-act="buddyCancel">Отменить поиск</button>')
    elif status == "searching":
        body = ('<div class="card"><h2>Ищем попутчика</h2>'
                '<p>Подходящего кандидата пока нет. Ваша заявка сохранена: её увидит система, когда появится пассажир того же рейса.</p>'
                '<p class="mut">Можно продолжить пользоваться приложением и повторить поиск позже.</p></div>'
                '<button data-act="buddyCancel">Отменить заявку</button>')
    elif status == "demo":
        reasons = "".join(f'<li>{esc(reason)}</li>' for reason in data["reasons"])
        body = (f'<div class="card"><span class="buddy-score">Офлайн-пример</span><h2>Нина</h2>'
                f'<ul class="buddy-reasons">{reasons}</ul>'
                f'<p>Место встречи: {esc(data["meeting_name"])}.</p>'
                '<p class="mut">Это демонстрационная карточка, реальный поиск без сервера не выполняется.</p></div>'
                '<button data-act="buddyCancel">Закрыть пример</button>')
    else:
        body = ('<div class="card"><b>Как подбираем</b><ul class="buddy-reasons">'
                '<li>Только тот же рейс и пересечение по времени</li>'
                '<li>Общий язык и совместимый темп ходьбы</li>'
                '<li>Удобное место встречи в терминале</li></ul>'
                '<p class="mut">Телефон, полное имя и медицинские данные не используются. Попутчик не заменяет специальное сопровождение.</p></div>'
                '<button class="primary" data-act="buddyFind">Найти попутчика</button>')
    return ('<main><h1>Найти попутчика</h1><p class="lead">Подберём пассажира на ваш рейс и объясним, почему он подходит.</p>'
            f'<div class="actions" style="margin-top:0">{body}<button data-act="back">Назад</button></div></main>')


def help_(se: Session) -> str:
    staff = ('<a class="btn primary" style="background:var(--main);color:var(--mainfg);border-color:var(--main)" '
             f'href="{HELP_PHONE_HREF}">Позвонить в службу помощи<br>{HELP_PHONE_TEXT}</a>')
    if se.state.vol:
        vol = ('<div class="card" style="background:var(--ok)"><b>Помощник Андрей идёт к вам</b><br>'
               'Он в жёлтом жилете. Примерно 4 минуты. Оставайтесь на месте.<br>'
               '<span class="mut">(Пример. В демонстрации помощник не вызывается.)</span></div>'
               '<button data-act="volCancel">Отменить</button>')
    else:
        vol = '<button data-act="vol">Позвать добровольца</button>'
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
            f'<button data-act="speakToggle"{sel(s.speak)}>{voice}</button></div>'
            '<div class="set"><label>Как вы ходите</label><div class="three">'
            f'<button data-act="pace:fast"{sel(s.pace == "fast")}>Обычно</button>'
            f'<button data-act="pace:slow"{sel(s.pace == "slow")}>Медленно</button>'
            f'<button data-act="pace:aid"{sel(s.pace == "aid")}>С остановками</button></div></div>'
            '<div class="actions"><button class="primary" data-act="back">Готово</button></div></main>')


SCREENS: Dict[str, Callable[[Session], str]] = {
    "start": start, "pace": pace, "flight": flight, "step": step, "road": road,
    "map": map_, "calm": calm, "buddy": buddy, "help": help_, "settings": settings,
}
