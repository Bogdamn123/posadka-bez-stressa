"""Мелкие помощники для сборки HTML."""
from __future__ import annotations

_ESC = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}


def esc(s) -> str:
    return "".join(_ESC.get(c, c) for c in str(s))
