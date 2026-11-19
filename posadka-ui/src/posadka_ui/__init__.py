"""posadka-ui: экраны и статические файлы «Посадка без стресса»."""
from importlib import resources
from pathlib import Path

from .view import SCROLL_ACTS, build_view, render_app, render_banner  # noqa: F401

__version__ = "1.0.0"


def static_dir() -> Path:
    """Папка со style.css, index.html и bridge.js."""
    return Path(str(resources.files(__package__) / "static"))
