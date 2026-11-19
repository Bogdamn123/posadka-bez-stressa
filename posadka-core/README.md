# posadka-core

Логика приложения **«Посадка без стресса»**: данные рейса, расчёт времени, состояние,
контроллер действий и навигация по демонстрационному терминалу.

```python
from posadka_core import Session, build_route

s = Session()
s.dispatch("demoTicket")
s.dispatch("pace:slow")
route = build_route("desk_12", "gate_24", accessible=True)
print(route["duration_min"], route["steps"])
```

`terminal.py` содержит встроенную офлайн-копию пассажирской схемы Пулково: 3 этаж —
регистрация и досмотр, 2 этаж — внутренние вылеты. Алгоритм Дейкстры строит кратчайший
маршрут; режим `accessible=True` исключает лестницы. Сервер записывает узлы и связи в SQLite.
Схема основана на официальных описаниях зон Пулково, но не является инженерным планом.

## Разработка

```bash
pip install -e .[dev]
pytest
```
