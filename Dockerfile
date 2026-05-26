# Dockerfile — API + bot orchestrator
# NOTE: The MetaTrader5 Python package only runs on Windows.
# This image is intended for the API, DB connector, paper-trading
# loop, and backtests. For LIVE MT5 connectivity, run the bot
# on a Windows host or Windows VPS with MT5 terminal installed
# (see README "Real MT5 connectivity").

FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /code

RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential libpq-dev curl \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY app ./app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
