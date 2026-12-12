# API, сайт и инструменты переноса данных.
FROM python:3.13-slim

WORKDIR /app

COPY posadka-core ./posadka-core
COPY posadka-server ./posadka-server

RUN pip install --no-cache-dir ./posadka-core ./posadka-server
COPY posadka-site ./posadka-site

# Сервер ищет статику рядом с каталогом posadka-server.
ENV PYTHONPATH=/app/posadka-server/src:/app/posadka-core/src

EXPOSE 7100

CMD ["python", "-m", "posadka_server", "--host", "0.0.0.0", "--port", "7100"]
