# posadka-server

Сервер **«Посадка без стресса»** использует FastAPI и PostgreSQL. Сайт и приложение
обращаются к одной базе через API. Адрес подключения задаётся в `POSADKA_DATABASE_URL`.

## Что в базе

- `sessions` — снимки состояния приложения;
- `events` — события запросов помощи;
- `flights`, `flight_updates` — рейсы и история изменений выходов/времени;
- `tickets`, `passengers` — билеты и пассажиры;
- `assistance_types` — справочник IATA SSR (MAAS, WCHR/WCHS/WCHC, BLND, DEAF, DPNA и др.);
- `volunteers`, `volunteer_shifts`, `staff` — команда и смены;
- `help_requests` — заявки, назначенный волонтёр, статус и последняя известная точка пассажира;
- `passenger_accounts`, `account_sessions` — аккаунты и токены входа;
- `buddy_profiles`, `buddy_matches`, `buddy_notifications` — подбор, приглашения и уведомления;
- `terminal_floors` — геометрия зон и элементов плана каждого этажа;
- `navigation_nodes`, `navigation_edges` — ориентиры, коридоры, лифты, лестницы и доступность связей;
- `pois` — описание, часы работы и координаты объектов терминала;
- `announcements` — объявления организаторов;
- `feedback` — исторические отзывы; на новом сайте не отображаются.

При первом запуске создаются демонстрационные рейсы, билеты (`ABC123`, `DEF456`), команда,
и учебный поэтажный план (3 и 2 этажи). Для навигации в самом аэропорту
используйте официальную карту Пулково и указатели.

## API

| Метод и путь | Назначение |
|---|---|
| `GET /api/health` | проверка сервера |
| `PUT/GET /api/sessions/{id}` | сохранить или прочитать состояние приложения |
| `POST /api/events` | событие приложения |
| `GET /api/flights` | расписание, фильтр `?date=YYYY-MM-DD` |
| `GET /api/flights/{number}` | рейс по номеру |
| `GET /api/flights/{id}/updates` | история изменений рейса |
| `PUT /api/demo/gate?changed=true` | смена выхода демо-рейса SU 1234 с № 24 на № 25; `false` возвращает № 24 |
| `GET /api/tickets/{number}` | билет и тип сопровождения |
| `GET /api/terminal` | полный план и граф навигации |
| `GET /api/navigation/route?from=…&to=…&accessible=true` | кратчайший маршрут, расстояние, время и шаги |
| `GET /api/pois` | объекты терминала, фильтр `?kind=gate` |
| `GET /api/volunteers`, `/api/staff`, `/api/shifts` | команда и смены |
| `GET/POST /api/passengers` | пассажиры |
| `GET /api/assistance-types` | типы помощи |
| `GET/POST /api/announcements` | объявления |
| `POST /api/account/register`, `POST /api/account/login` | самостоятельная регистрация и вход |
| `GET /api/account`, `POST /api/account/logout` | текущий аккаунт и завершение сессии |
| `GET /api/buddy` | состояние поиска, приглашение и непрочитанные уведомления |
| `POST /api/buddy/search`, `POST /api/buddy/invite` | начать подбор и отправить приглашение |
| `PATCH /api/buddy/matches/{id}` | принять или отклонить входящее приглашение |
| `POST /api/buddy/cancel`, `POST /api/buddy/notifications/{id}/read` | отменить поиск или встречу, отметить уведомление прочитанным |
| `POST /api/help-requests` | заявка с необязательной `location_node`; автоназначение волонтёра |
| `GET/PATCH /api/help-requests…` | список и изменение заявок |
| `GET/POST /api/feedback` | сохранённый совместимый API отзывов; сайт его не использует |
| `GET /api/stats` | служебная статистика |

Интерактивная документация: `http://127.0.0.1:7100/docs`.

## Запуск

Из корня проекта запустите `docker compose up --build -d`. Сайт слушает 127.0.0.1:7100.
Данные PostgreSQL сохраняются в томе `posadka-postgres`. Для новой базы пароль можно задать
в `POSADKA_POSTGRES_PASSWORD` до первого запуска контейнера.

Для запуска из исходников с доступной PostgreSQL:

```bash
pip install -e posadka-core -e posadka-server
export POSADKA_DATABASE_URL=postgresql://posadka@127.0.0.1:5432/posadka
python -m posadka_server   # 127.0.0.1:7100; флаги --host, --port
```

Сервер раздаёт сайт из соседней `posadka-site/`. Приложение отправляет состояние на
`PUT /api/sessions/{id}`, получает план из `GET /api/terminal` и продолжает работать офлайн при
недоступном сервере. Адрес задаётся переменной `POSADKA_SERVER_URL`.

Перед публичным развёртыванием нужны авторизация и разграничение доступа: API пассажиров, сессий,
контактов команды и заявок содержит персональные/служебные данные и предназначен сейчас для
локальной демонстрации.

## Перенос из SQLite

Остановите старый сервер, чтобы завершить запись в SQLite. Перенос запускается до первого старта
нового API и принимает только пустую PostgreSQL. Исходный файл открывается для чтения.

```powershell
docker compose up -d --wait postgres
docker compose build server
# Если база находится в posadka-server/posadka.db
$source = (Resolve-Path posadka-server).Path
docker compose run --rm --no-deps -v "${source}:/import:ro" server python -m posadka_server.migrate_sqlite /import/posadka.db
docker compose up -d server
```

Для прежнего Docker-тома `posadka-data` вместо привязки папки передайте
`docker compose run --rm --no-deps server python -m posadka_server.migrate_sqlite /legacy/posadka.db`.
В терминале появится число строк из каждой таблицы. Старые заявки попутчиков сохраняются
в базе как исторические записи. Пассажиры создают аккаунты и заново дают согласие на подбор.

## Разработка

```bash
pip install -e ../posadka-core -e .[dev]
pytest  # задайте POSADKA_TEST_DATABASE_URL перед запуском тестов API
```
