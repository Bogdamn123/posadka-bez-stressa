"""Сборка полного вида: рамка (шапка, кнопка помощи) + экран + баннер."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from posadka_core import Session

from .html import esc
from .icons import GEAR
from .screens import SCREENS

_NO_BACK = ("start", "pace", "flight")
_NO_HELP = ("help", "start", "pace", "settings", "buddy")

# Экраны, при смене которых страница прокручивается к началу (как в оригинале)
SCROLL_ACTS = ("go", "back", "next", "toRoad", "roadNext", "demoTicket", "bookingGo", "pace")


def render_app(se: Session) -> str:
    sc = se.state.screen
    back = '<button class="small" data-act="back">← Назад</button>' if sc not in _NO_BACK else ''
    brand = ('<div class="app-brand"><svg viewBox="0 0 44 44" aria-hidden="true">'
             '<path d="M8 27.5 36 12l-8.5 22-6-8.5L8 27.5Z" fill="none" '
             'stroke="currentColor" stroke-width="2.6" stroke-linejoin="round"/>'
             '<path d="m21.5 25.5 8-7" stroke="currentColor" stroke-width="2.6" '
             'stroke-linecap="round"/></svg><span>Посадка<br>без стресса</span></div>')
    topbar = (f'<header class="top"><div class="top-back">{back}</div>{brand}'
              '<div class="top-settings"><button class="small" data-act="go:settings" '
              'aria-label="Настройки: размер текста и цвета">'
              f'{GEAR}</button></div></header>')
    help_btn = ('' if sc in _NO_HELP else
                '<div class="help-wrap"><button class="help" data-act="go:help">Мне нужна помощь</button></div>')
    return topbar + SCREENS[sc](se) + help_btn + '<div class="pad-bottom"></div>'


def render_banner(se: Session) -> Optional[str]:
    if not se.banner:
        return None
    h, p = se.banner
    return (f'<div class="in" role="alert"><b>{esc(h)}</b><p>{esc(p)}</p>'
            '<button class="primary" data-act="ok">Понятно</button></div>')


def build_view(se: Session, scroll_top: bool = False) -> Dict[str, Any]:
    """Всё, что нужно мосту JS, чтобы перерисовать окно."""
    effects: List[dict] = se.take_effects()
    return {
        "html": render_app(se),
        "banner": render_banner(se),
        "size": se.state.size,
        "contrast": se.state.contrast,
        "calm_active": se.calm_active,
        "effects": effects,
        "scroll_top": scroll_top,
    }
