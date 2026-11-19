# Посадка без стресса

Приложение-помощник для пожилых пассажиров: спокойно ведёт от регистрации до выхода
на посадку — крупный интерфейс, пошаговые подсказки простым языком, напоминания,
когда пора идти, карта терминала, дыхательное упражнение и кнопка помощи.

Демо-рейс: Москва — Сочи, SU 1234, выход № 24. Приложение работает и без сервера
(встроенный пример), а при запущенном сервере берёт билеты, план терминала и поиск
попутчика из общей базы.

## Состав проекта

| Папка | Назначение |
|---|---|
| `posadka-core/` | логика, состояние, навигационный граф терминала (Дейкстра), тесты |
| `posadka-ui/` | экраны (HTML/CSS), подробный план терминала, мост к окну |
| `posadka-app/` | окно (pywebview), запуск, сборка `.exe`, синхронизация с базой |
| `posadka-server/` | база данных (FastAPI + SQLite) и API для сайта и приложения |
| `posadka-site/` | сайт проекта; раздаётся сервером, работает с базой через API |

## Быстрый старт (Docker)

Нужен только Docker:

```bash
docker compose up --build
```

Сайт и API: http://127.0.0.1:7100/ (база SQLite создаётся и заполняется
демо-данными при первом запуске, хранится в volume `posadka-data`).

Полезные endpoint'ы API: `GET /api/health`, `GET /api/tickets/ABC123`,
`GET /api/terminal`, `GET /api/flights`, `POST /api/buddy-requests`,
`GET /api/help-requests`, `GET /api/stats`.

## Быстрый старт (локально, Windows)

```bash
python -m venv .venv
.venv/Scripts/pip install -e posadka-core -e posadka-ui -e posadka-app -e posadka-server
.venv/Scripts/python -m posadka_server   # сайт + API + база: http://127.0.0.1:7100/
.venv/Scripts/posadka                    # desktop-приложение
```

Приложение ищет сервер по адресу из переменной окружения `POSADKA_SERVER_URL`
(по умолчанию `http://127.0.0.1:7100`). Без сервера доступны пример рейса,
офлайн-копия плана терминала и демонстрационный попутчик.

Демо-брони в базе: `ABC123` и `DEF456`.

## Сборка .exe

```bash
cd posadka-app
../.venv/Scripts/pip install -e .[build]
../.venv/Scripts/python build_exe.py   # результат: dist/PosadkaBezStressa.exe
```

Готовый `.exe` лежит в `posadka-site/download/` и раздаётся сайтом.

## Тесты

```bash
cd posadka-core    && ../.venv/Scripts/python -m pytest
cd posadka-ui      && ../.venv/Scripts/python -m pytest
cd posadka-app     && ../.venv/Scripts/python -m pytest
cd posadka-server  && ../.venv/Scripts/python -m pytest
```

71 тест: логика, экраны, синхронизация, API и подбор попутчика.
