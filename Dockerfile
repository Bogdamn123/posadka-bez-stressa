# Сервер «Посадка без стресса»: API + сайт + база SQLite.
# Запуск из исходников, чтобы сохранить раскладку репозитория:
# сервер ищет posadka-site/ рядом с posadka-server/ (см. default_site_dir в app.py).
FROM python:3.13-slim

WORKDIR /app

COPY posadka-core ./posadka-core
COPY posadka-server ./posadka-server
COPY posadka-site ./posadka-site

RUN pip install --no-cache-dir "fastapi>=0.110" "uvicorn>=0.29"

ENV PYTHONPATH=/app/posadka-server/src:/app/posadka-core/src
# база создаётся и засевается демо-данными при первом запуске
ENV POSADKA_DB=/data/posadka.db

EXPOSE 7100

CMD ["python", "-m", "posadka_server", "--host", "0.0.0.0", "--port", "7100"]
