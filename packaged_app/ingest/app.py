"""ingest: Popote's door for the outside world. The courier app calls it (a webhook: it PUSHES to us).

  POST /events     {"event_id": "ev-77812", "type": "delivered", "order_id": "O-033365",
                    "at": "2026-11-06T21:10:00", "delivered_after_min": 22}
  -> 201 {"status": "stored", ...}       a new event: one row in `events`, the delivery moves forward
  -> 200 {"status": "duplicate", ...}    the same event_id again: nothing changes (idempotency)
  -> 422 {"status": "rejected", "problems": [...]}   the event breaks the contract below: nothing
                                         changes, and the body goes to the `quarantine` table with why
  POST /v2/events  the same, version 2 of the contract: the field is called delivery_minutes
  GET  /events/stats   counts: events by type, quarantine, answers by status code
  GET  /health, GET /metrics

THE CONTRACT, version 1 (what the courier app promised to send):
  event_id             text, required, at most 64 characters (the sender's id: a retry reuses it)
  type                 one of picked, delivered, cancelled
  order_id             an existing order, like O-033365
  at                   when it happened, ISO date and time: 2026-11-06T21:10:00
  delivered_after_min  a whole number of minutes, 0 to 300, required when type is delivered
Version 2 renames delivered_after_min to delivery_minutes. Both versions live side by side: the old
door keeps working while the sender moves (a breaking change gets a new version).

The knob INGEST_VALIDATE=off (docker-compose.yml) turns the checks off: every JSON body is stored,
whatever it holds. That is how a renamed field slips in silently (the notebook, section 7).
The notebook can also make the next answers fail on purpose (POST /admin/trouble), to watch the
courier app retry: "503" answers 503 without storing; "slow" stores the event, then answers late.
"""
import asyncio
import json
import os
import threading
import time
from datetime import datetime

import httpx
import psycopg
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from metrics import log, log_json, metrics

VALIDATE = os.environ.get("INGEST_VALIDATE", "on").lower() != "off"
CHURN_URL = os.environ.get("CHURN_URL", "")   # empty in our product: no live churn box
pool = ConnectionPool(os.environ.get("DATABASE_URL", "postgresql://popote:popote-local-only@db:5432/popote"),
                      min_size=1, max_size=8, open=True, kwargs={"row_factory": dict_row, "autocommit": True})
client = httpx.Client(timeout=2)

TYPES = {"picked", "delivered", "cancelled"}
MINUTES_FIELD = {"v1": "delivered_after_min", "v2": "delivery_minutes"}
RANK = {"placed": 0, "picked": 1, "delivered": 2, "cancelled": 2}   # a delivery only moves forward
answers = {}                                       # status code -> how many times we answered it
trouble = {"mode": None, "left": 0, "seconds": 0}  # the failures the notebook asked for
lock = threading.Lock()

app = FastAPI(title="Popote ingest: the courier app's webhook")


def count(status):
    with lock:
        answers[status] = answers.get(status, 0) + 1


def check(body, version):
    """The contract, as code. Returns (problems, order): problems is a list of plain sentences,
    empty when the event is fine; order is the order's row (its customer) when it exists."""
    if not isinstance(body, dict):
        return ["the body is not a JSON object"], None
    problems = []
    minutes = MINUTES_FIELD[version]
    event_id = body.get("event_id")
    if not isinstance(event_id, str) or not 0 < len(event_id) <= 64:
        problems.append("event_id: required, a text of 1 to 64 characters")
    if body.get("type") not in TYPES:
        problems.append(f"type: must be one of {', '.join(sorted(TYPES))} (got {body.get('type')!r})")
    try:
        datetime.fromisoformat(str(body.get("at")))
    except ValueError:
        problems.append(f"at: required, an ISO date and time like 2026-11-06T21:10:00 (got {body.get('at')!r})")
    if body.get("type") == "delivered":
        value = body.get(minutes)
        if value is None:
            problems.append(f"{minutes}: required when type is delivered")
        elif not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 300:
            problems.append(f"{minutes}: a whole number of minutes, 0 to 300 (got {value!r})")
    order = None
    if isinstance(body.get("order_id"), str):
        with pool.connection() as conn:
            order = conn.execute("SELECT order_id, customer_id FROM orders WHERE order_id = %s",
                                 (body["order_id"],)).fetchone()
    if order is None:
        problems.append(f"order_id: no such order ({body.get('order_id')!r})")
    if problems:   # a hint for the sender: a field we do not know is often a renamed one
        known = {"event_id", "type", "order_id", "at", minutes}
        problems += [f"note: unknown field {k!r} (renamed?)" for k in body if k not in known]
    return problems, order


def quarantine(raw, reason):
    with pool.connection() as conn:
        conn.execute("INSERT INTO quarantine (reason, payload) VALUES (%s, %s)", (reason, raw[:10000]))


def store(body, version, order):
    """ONE transaction: the event row (if its id is new) and the delivery moving forward. Returns True
    for a new event, False for a duplicate. ON CONFLICT DO NOTHING: the key decides, not our code."""
    minutes = body.get(MINUTES_FIELD[version]) if body.get("type") == "delivered" else None
    with pool.connection() as conn:
        with conn.transaction():
            new = conn.execute(
                "INSERT INTO events (event_id, type, order_id, payload, api) VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (event_id) DO NOTHING RETURNING event_id",
                (body.get("event_id"), body.get("type"), body.get("order_id"), Jsonb(body), version)).fetchone()
            if new is None:
                return False
            # Out of order ("delivered" before "picked"): the status never goes back.
            conn.execute(
                "UPDATE deliveries SET status = %(type)s, delivered_min = coalesce(%(minutes)s, delivered_min) "
                "WHERE order_id = %(order)s AND CASE status WHEN 'placed' THEN 0 WHEN 'picked' THEN 1 ELSE 2 END "
                "< %(rank)s",
                {"type": body.get("type"), "minutes": minutes, "order": body.get("order_id"),
                 "rank": RANK.get(body.get("type"), 0)})
    return True


def tell_churn(event_type, order):
    """After the answer: churn refreshes this customer's profile in Redis (the online store).
    Our product has no live churn box (scores are computed at night): CHURN_URL is empty, nothing to tell."""
    if not CHURN_URL:
        return
    try:
        client.post(f"{CHURN_URL}/events", json={"type": "order.delivered", "customer_id": order["customer_id"],
                                                 "order_id": order["order_id"]})
    except httpx.HTTPError as e:
        log(f"could not tell churn about {order['order_id']}: {type(e).__name__}")


def answer(status, content, t0):
    count(status)
    metrics.record((time.perf_counter() - t0) * 1000, ok=status < 500)
    return JSONResponse(content, status_code=status)


async def receive(request, background, version):
    t0 = time.perf_counter()
    with lock:   # the failures the notebook asked for (POST /admin/trouble)
        mode = trouble["mode"] if trouble["left"] > 0 else None
        if mode:
            trouble["left"] -= 1
    if mode == "503":
        log("trouble: answering 503 on purpose (nothing stored)")
        return answer(503, {"status": "unavailable", "detail": "ingest is restarting, try again later"}, t0)
    raw = (await request.body()).decode("utf-8", errors="replace")
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if VALIDATE:
        problems, order = await run_in_threadpool(check, body, version)   # the database work: off the event loop
    elif isinstance(body, dict):   # INGEST_VALIDATE=off: whatever came in, as long as it is JSON
        problems, order = [], {"order_id": body.get("order_id"), "customer_id": None}
        body.setdefault("event_id", f"ev-auto-{time.time_ns()}")
    else:
        problems, order = ["the body is not a JSON object"], None
    if problems:
        await run_in_threadpool(quarantine, raw, "; ".join(problems))
        log_json({"event": "rejected", "api": version, "problems": problems})
        return answer(422, {"status": "rejected", "problems": problems, "quarantined": True}, t0)
    try:
        new = await run_in_threadpool(store, body, version, order)
    except psycopg.Error as e:   # a value the database refuses (validation off), or the database is down
        await run_in_threadpool(quarantine, raw, f"the database refused it: {type(e).__name__}")
        return answer(503 if isinstance(e, psycopg.OperationalError) else 422,
                      {"status": "rejected", "problems": [f"the database refused it: {type(e).__name__}"]}, t0)
    log_json({"event": "stored" if new else "duplicate", "api": version, "event_id": body["event_id"],
              "type": body.get("type"), "order_id": body.get("order_id")})
    if new and body.get("type") == "delivered" and order and order["customer_id"]:
        background.add_task(tell_churn, body["type"], order)
    if mode == "slow":   # stored and committed, but the answer comes late: the sender may give up
        log(f"trouble: answering {trouble['seconds']} s late on purpose ({body['event_id']} is stored)")
        await asyncio.sleep(trouble["seconds"])
    if new:
        return answer(201, {"status": "stored", "event_id": body["event_id"], "api": version}, t0)
    return answer(200, {"status": "duplicate", "event_id": body["event_id"],
                        "detail": "already received: nothing changed"}, t0)


@app.post("/events")
async def events_v1(request: Request, background: BackgroundTasks):
    return await receive(request, background, "v1")


@app.post("/v2/events")
async def events_v2(request: Request, background: BackgroundTasks):
    return await receive(request, background, "v2")


@app.get("/events/stats")
def stats():
    with pool.connection() as conn:
        by_type = {r["type"]: r["n"] for r in conn.execute("SELECT type, count(*) AS n FROM events GROUP BY 1")}
        q = conn.execute("SELECT count(*) AS n FROM quarantine").fetchone()["n"]
    with lock:
        codes = dict(sorted(answers.items()))
    return {"events": sum(by_type.values()), "by_type": by_type, "quarantine": q,
            "answers_by_status": {str(k): v for k, v in codes.items()}, "validate": VALIDATE}


@app.post("/admin/trouble")
def set_trouble(spec: dict):
    """{"mode": "503" or "slow" or "off", "count": 2, "seconds": 3}: the next `count` calls fail on purpose."""
    with lock:
        trouble.update(mode=None if spec.get("mode") == "off" else str(spec.get("mode")),
                       left=int(spec.get("count", 1)), seconds=float(spec.get("seconds", 3)))
    return {"trouble": dict(trouble)}


@app.post("/admin/reset")
def reset():
    """The notebook's start_clean: forget the answer counters and any planned trouble."""
    with lock:
        answers.clear()
        trouble.update(mode=None, left=0)
    return {"ok": True}


@app.get("/health")
def health():
    return {"ok": True, "service": "ingest", "version": "1.0", "session": 2, "validate": VALIDATE}


@app.get("/metrics")
def get_metrics():
    try:
        with pool.connection(timeout=1) as conn:
            n = conn.execute("SELECT count(*) AS n FROM events").fetchone()["n"]
        db = {"name": "db", "ok": True, "detail": f"{n} events stored"}
    except Exception as e:
        db = {"name": "db", "ok": False, "detail": f"down: {type(e).__name__}"}
    return metrics.snapshot(deps=[db], validate=VALIDATE)
