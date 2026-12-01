# pipeline: the box the nightly jobs run in (load, tests, features, score, decide, gestures; send at 17:30).
# The desk (the page marketing opens) runs from the same image, with another command.
# DuckDB and pyarrow read and write the lake, psycopg talks to the database, XGBoost is the churn model.
FROM python:3.12-slim-bookworm

# XGBoost needs the OpenMP runtime (libgomp).
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WORLD_DIR=/world
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py start.sh ./
# A Windows checkout may give start.sh CRLF line endings, which sh cannot read: strip them.
RUN tr -d '\r' < start.sh > start.tmp && mv start.tmp start.sh

# On its first start the box runs the night of 6 Nov, then waits (start.sh). Run a job by hand:
#   docker compose exec pipeline python run_all.py --today 2026-11-06
CMD ["sh", "start.sh"]
