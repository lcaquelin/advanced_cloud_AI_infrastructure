# Architecture (on localhost)

Owner: Louise Caquelin   
Group: 7   
Modules picked: card D (the late-delivery apology) + card C (the coupon
budget optimiser)

Step 3 (the functional view) and step 5 (the boxes) of the method. Margaux's second question: what does your
product change, and how will we know? Every number below was measured on `packaged_app/` and comes from
[DECISIONS.md](DECISIONS.md) ("The whole product"), except the response times (p95), measured on 3 Dec
(section "Performance and security"); a number we did not measure is marked **not measured**.
The cloud version of these boxes is [CLOUD.md](CLOUD.md).

## The product in two sentences

- **Who uses it, and for what?** Marketing (Margaux) reads one page every morning: who got a gesture this week,
  which one, and what it cost. The customers only see the result: one push on their phone at 17:30.
- **What does it do that one module alone doesn't?** One weekly budget for two gestures: customers delivered late
  get an apology first (card D), within a cap, and what is left goes to at-risk customers as retention coupons
  (card C). One gesture per customer per week, never over budget, so support and marketing never pay twice for
  the same customer.

## The functional view (step 3)

The steps in business words, no technology names.

| Step | Who starts it | Data it needs | How fresh |
| --- | --- | --- | --- |
| 1. Learn that a delivery was late | the courier app, when a delivery ends | the promised time, the real delivery time | as it happens |
| 2. Find who is about to leave | the system, every night | a year of orders, deliveries and complaints | yesterday |
| 3. Apologise to the late customers | the system, every night, right after step 2 | the week's late orders, each customer's risk, what is left of the apology cap | the risk: less than 24 h old |
| 4. Spend what is left on customers worth winning back (the weekly closing night, Friday) | the system, Friday night | the risk, each customer's value, what the apologies left; a group held out | the risk: less than 24 h old |
| 5. Send the gestures | the system, at 17:30 | the gestures decided, and whether the customer ordered since | now |
| 6. Read the week | Margaux, every morning | the gestures, the budget split, the alerts, what was sent | last night |
| 7. Did it pay? | Margaux, 30 days later | who got a coupon, who was held out, who still orders | after 30 days |
| 8. Set the split | Margaux, every week | the weekly budget (2,000 EUR), the apology cap (800 EUR) | weekly |

The last-but-one row is the held-out group: the A/B test of session 3, on retention coupons only (D2).

## The system view (high level)

![System view](diagrams/system-view.png)

Source: [`diagrams/system-view.excalidraw`](diagrams/system-view.excalidraw) (open it on excalidraw.com).

Six boxes, one public door. The courier app pushes delivery events to `ingest`; every night `pipeline` scores
every customer and decides the week's gestures; at 17:30 `pipeline` sends them to the phone push provider
(`push`, a stand-in here); marketing reads the result on `desk`. Everything meets in `db`; `minio` is the lake
the night computes on.

## The detailed architecture (low level)

![Detailed architecture](diagrams/detailed-architecture.png)

Source: [`diagrams/detailed-architecture.excalidraw`](diagrams/detailed-architecture.excalidraw).

The drawing shows exactly the six services of `packaged_app/docker-compose.yml`, nothing more.

### Public and private

| Box | Port in the box | Published on the laptop? | Who may call it |
| --- | --- | --- | --- |
| `desk` | 8000 | **yes, the only one: `127.0.0.1:8000`** (this laptop only) | marketing's browser |
| `ingest` | 8030 | no | the courier app (here: `drill.py`, from inside the network) |
| `push` | 8090 | no | `pipeline` (send) and `desk` (counts) |
| `db` | 5432 | no | `ingest`, `pipeline`, `desk` |
| `minio` | 9000 (console 9001) | no | `pipeline` only |
| `pipeline` | none | no | nobody: it calls the others |

Private boxes are reached by name on the compose network (`db:5432`, `minio:9000`, `push:8090`). In the cloud,
`ingest` becomes the second public door, for the courier app only ([CLOUD.md](CLOUD.md)).

### No load balancer

Every service runs **one copy**: nobody waits on our product in real time (Level 1, D4), and the heaviest
moment we measured, 300 late deliveries in one evening, went through `ingest` in 1.3 to 1.5 s. A load balancer
and copies would buy availability we do not need, and two copies of `pipeline` would decide the same night twice.
What would change our mind: real-time apologies (Level 2), where the courier's event must be answered within
seconds.

### The orchestrator: the night, then 17:30

One script, `run_all.py`, chains the six steps: each starts only when the one before has finished, and a failed
step stops everything after it (no clock between steps: the lesson of Kévin's coupon chain, S7).

| Time | Step | Reads | Writes | Waits for |
| --- | --- | --- | --- | --- |
| 01:00 | load | `db` (orders, deliveries, customers, tickets) | lake `orders/date=.../` (one folder per day) | nothing |
| 01:20 | tests | lake: yesterday's orders | nothing (a failure **stops the night**) | load |
| 01:30 | features | lake | lake `features/date=.../` | tests |
| 02:00 | score | lake features + the churn model (`/world/churn/model.json`, read-only) | lake `scores/date=.../` | features |
| 02:05 | decide | lake scores | `db.decisions` (one score per customer, with `scored_at`) | score |
| 02:10 | **gestures** (ours) | `db.decisions`, the week's late deliveries, what is left of the budget | `db.gestures`, `db.gesture_nights`, in **one transaction** checked by the five guardrails (D8) | decide |
| 17:30 | **send** (ours) | `db.gestures` still `decided` | `push`, then the row becomes `sent` (D6) | the night committed |

**Who starts them today: nobody.** There is no scheduler on the laptop: `pipeline` runs the night of 6 Nov once,
on its first start (`start.sh`), then waits. 01:00 and 17:30 are run by hand (`packaged_app/README.md`). In the
cloud, a scheduler starts both ([CLOUD.md](CLOUD.md)).

Measured: the whole night takes 10.2 s on the first start (8.5 s of it loading the whole history: 33,364
orders), 1.5 to 2.2 s on a rerun; the gestures step itself 0.1 s; the send 2.7 s for 281 pushes.

### Where each piece of data lives

| Data | Where | Fresh as of | Personal? | Survives a restart? `down -v`? |
| --- | --- | --- | --- | --- |
| customers, orders, deliveries, tickets | `db` (Postgres, volume `db_data`) | live (orders), as each event arrives (deliveries) | **yes**: first and last name, district | yes / **no** |
| courier events as received, and the refused ones | `db.events`, `db.quarantine` | as each event arrives | order ids only | yes / no |
| a copy of the orders, customers and tickets, by day | `minio`, the lake (volume `bucket_data`), Parquet | last night's load | **yes** (the customers table is copied whole) | yes / no |
| features and scores, by day | `minio`, the lake | last night | customer ids | yes / no |
| one churn score per customer | `db.decisions` (`scored_at`, `model_version`) | last night; refused after 24 h (D5) | customer ids | yes / no |
| the week's gestures and each night's summary | `db.gestures`, `db.gesture_nights` | last night; `sent` after 17:30 | customer ids, the amounts | yes / no |
| the messages already pushed, one per key | `push` (SQLite, volume `push_data`) | each push | customer ids, the message text | yes / no |
| the churn model and the world's data | `../world`, mounted **read-only** | fixed (trained in session 1) | names in `world/data/customers.json` | it is a folder of the repository |
| the settings (budget, cap, threshold, held-out share, score age) | environment variables in `docker-compose.yml` | read at each start | no | it is a file of the repository |

`db` is the truth; the lake is a copy made for the night's computations. `desk` keeps nothing.

### Every arrow: pulled or pushed, and what if it is lost, doubled or late

| Arrow | Kind | Pushed or pulled | Lost | Twice | Late |
| --- | --- | --- | --- | --- | --- |
| courier app → `ingest` `POST /events` | an event (webhook) | pushed by the courier app | `ingest` answers `201` only once the event is committed; without it, the courier app must retry. If `ingest` is down for long, the delivery stays `placed` and is never seen late | `event_id` is the primary key of `events`: the second one answers `200 duplicate`, nothing changes | the next night answers every late order of the week not yet answered (D7) |
| `ingest` → `db` | a call (one transaction: the event + the delivery's new status) | pushed | the transaction rolls back, the courier app gets an error and retries | impossible: same transaction as the key above | — |
| `db` → lake (load, 01:00) | a nightly job | pulled by `pipeline` | the night stops at tests; the watermark (`pipeline_state`) makes the next run copy the missing days | each day **replaces** its folder: a rerun never counts an order twice | an order delivered after the load is missed in the lake; the gestures read late orders from `db`, not the lake (D7) |
| lake → lake (tests, features, score) | nightly jobs | pulled | the night stops: `decisions` keeps last night's scores, which age | each day replaces its folder | — |
| lake → `db.decisions` (decide) | a nightly job | pushed by `pipeline` | `scored_at` gets older; after 24 h, no retention coupons (D5) | one row per customer (primary key): replaced, not added | same as lost |
| `db` → `db.gestures` (gestures) | a nightly job, one transaction | — | the night rolls back, nothing is written, nothing is sent; late customers wait one more day (D8) | primary key (customer, week): **never two gestures a week**; a rerun replaces only what is not sent (D8) | a failed **Friday** night must be rerun before 17:30, or no coupons that week (D7) |
| `pipeline` → `push` `POST /push` (send, 17:30) | a call, with the key `customer_id-wYYYYMMDD` | pushed | the row stays `decided`; after 3 failures in a row `send.py` exits with code 1; the next run sends it (281 of 281 in our drill) | `push` keeps one message per key: `200 duplicate` (drill: 489 messages for 489 gestures after a crash) | still sent; a retention coupon is skipped if the customer ordered since the night |
| `desk` → `db` | a call (read only) | pulled, on each page load (the page refreshes every 10 s) | the page shows an error; nothing is lost | harmless (read) | — |
| `desk` → `push` `GET /stats` | a call | pulled | the page still shows the week, without the counts (timeout 2 s) | harmless | — |
| marketing → `desk` `GET /` | a call | pulled | marketing reloads the page | harmless | — |

## Box by box

**`desk`** (new; the dashboard of session 3). The page marketing opens: the budget split, the five guardrails,
the alerts, who got what, the held-out group and when its 30-day result can be read. Routes: `GET /`,
`GET /api/week` (the same numbers as JSON), `GET /health`. It calls `db` (read only) and `push` (`/stats`); only
marketing's browser calls it. It keeps nothing. **When it is down:** marketing does not see the week; no
customer notices, and nothing else suffers: the night and the send do not need it.

**`pipeline`** (lab 2's nightly pipeline, session 2, plus our two steps `gestures.py` and `send.py`). The night
(`run_all.py`), the 17:30 send (`send.py`), and the drills (`drill.py`). It calls `db`, `minio` and `push`
(`POST /push`), and `ingest` during the rainy-Friday drill; nobody calls it. It keeps nothing itself: its work is
in `db` and the lake. **When it is down:** no new gestures and no send. Customers get no apology and no coupon
that day; the week's budget is untouched. If the Friday night is missed and not rerun before 17:30, there are no
coupons that week (D7). The desk keeps showing last night's week, so it is the first to look wrong.

**`db`** (Postgres 16; the world's database, sessions 1 and 2). The truth: customers, orders, deliveries,
courier events, scores, gestures, nights. Called by `ingest`, `pipeline`, `desk`; it calls nobody. It survives a
restart (volume `db_data`); `docker compose down -v` deletes it, and the next start rebuilds it from the world's
seed and reruns the night. **When it is down:** everything stops. `ingest` refuses the courier's events (the
courier app must retry), the night fails, the desk shows an error. No customer is charged twice, nothing is sent
half: the gestures are written in one transaction.

**`minio`** (the lake of session 2: a bucket, Parquet files by day). Called only by `pipeline`. It survives a
restart (volume `bucket_data`), not `down -v`; the next night rebuilds it from `db` (the first load copies the
whole history). **When it is down:** the night stops at the load or the features; `decisions` keeps last night's
scores, and after 24 h no retention coupons go out (D5). Apologies still go out. Customers see nothing that day.

**`ingest`** (lab 2's courier webhook, session 2). Receives delivery events: `POST /events` and `POST /v2/events`
(two versions of the contract, side by side), `GET /events/stats`, `GET /health`, `GET /metrics`. It checks each
event against the contract (refused ones go to `quarantine` with the reason), keeps each `event_id` once, and
moves the delivery forward in `db`. It is how a late delivery enters our product. Called by the courier app; it
calls `db`. It keeps nothing itself (all in `db`). **When it is down:** the courier app's calls fail; if it
retries, nothing is lost. If not, those deliveries stay `placed`, are never seen as late, and those customers get
no apology. `pipeline` suffers next, silently: fewer late orders than reality.

**`push`** (new: a stand-in for the phone push provider, Firebase or APNs; the idempotency key of session 4).
`POST /push` keeps one message per key; `GET /stats`, `/pushes`, `/keys`, `/health`. Called by `pipeline` and
`desk`. It keeps every key in SQLite on the volume `push_data` (survives a restart, not `down -v`). In production
it is not ours: we call the provider. **When it is down:** the 17:30 send stops after 3 failures in a row and
exits with code 1; nothing is marked sent; the rerun sends everything. Customers get their gesture later that
evening, or the next day if nobody reruns it.

## The readiness checklist (S7), one line per box

| Box | Public or private? | Lost, doubled or late: then what? | How fresh, and who refreshes it? |
| --- | --- | --- | --- |
| `desk` | the only published port, `127.0.0.1` only, no login (in the cloud: a login, CLOUD.md) | a read: reload the page | as fresh as last night; the night refreshes it |
| `pipeline` | private, no port | each step replaces its output; the night is one transaction; the send is at-least-once with a key | runs every night (by hand today) |
| `db` | private | transactions; primary keys on events, scores and gestures | live; written by `ingest` and the night |
| `minio` | private | each day replaces its folder; a watermark catches up missed days | last night's load |
| `ingest` | private here; public in the cloud, for the courier app only | `event_id` kept once; `201` only after commit | live |
| `push` | private | one message per key | each push |

## Performance and security (the pillars of S7)

- **Which call does someone wait for, and its p95?** No customer waits on our product: the gestures arrive at
  17:30. Two calls have someone waiting: marketing's `GET /` on `desk`, and the courier app's `POST /events` on
  `ingest`. Measured on 3 Dec on the laptop, one call after the other:
  - `desk` `GET /`, 200 calls from the laptop's browser side (`127.0.0.1:8000`), twice: **p95 48.5 and 50.5 ms**
    (p50 32 ms, worst 131 ms);
  - `ingest` `POST /events`, the 300 late deliveries of the rainy-Friday drill, timed one by one from inside the
    network: **p95 3.2 ms** for a new event (p50 2.2 ms, worst 30.1 ms), **p95 2.2 ms** for the same 300 sent
    again (all answered `200 duplicate`). The week was then put back with `drill.py reset` (338 gestures,
    1,992.70 EUR, as before).
- **At ×100 (200,000 customers), which box slows first?** `pipeline`: one CPU, every step one after the other.
  Two extrapolations from our measures, not measurements: the first load (33,364 orders in 8.5 s) would take
  about 14 minutes for 100 times more orders, and the send (281 pushes in 2.7 s, one after the other) about 4 to
  5 minutes for about 28,000 pushes, before the provider's rate limit. The nightly load stays small because it
  is incremental (only the days after the watermark). What we would change: send in waves through a queue with
  several workers (D4), and give the pipeline more CPU before anything else.
- **What did we copy to be fast, and how old may that copy be?** The lake is a copy of `db`, as old as last
  night's load. The scores in `decisions` are a copy of the model's output, refused after 24 h (D5). The gestures
  read late orders from `db`, not from the lake, so a late delivery after the load is not missed (D7).
- **What is public, and why that and nothing else?** Only `desk`, the page marketing must open, and only on this
  laptop. Every store stays private: a store with a public door is a leak waiting to happen (S6).
- **Which personal data, where, and who can read it?** Customer names in `db` and in the lake (the customers
  table is copied whole), and on the desk (who got what). Customer ids in `decisions`, `gestures` and `push`.
  Today anyone with this laptop can read them: the passwords are local practice ones and the desk has no login.
  In the cloud: one EU region, passwords in a secret manager, a login on the desk ([CLOUD.md](CLOUD.md)).

## How to start it

- The one command and what to open are in [`packaged_app/README.md`](../packaged_app/README.md):
  `docker compose up -d --build --wait` in `packaged_app/`, then http://localhost:8000.
- It starts the six boxes above: `desk` on port 8000 (the only published one, `DESK_PORT` to change it), and
  `pipeline`, `db`, `minio`, `ingest`, `push` with no port on the laptop. It returns once the first night has run
  (2 min 15 s measured, 114 s of it building the images). At rest, all boxes together use about 355 MiB.
- What does not work yet (the full list is in the README): no scheduler (01:00 and 17:30 run by hand), one week
  of data only, no real phones (`push` is a stand-in), no 30-day outcome yet (shown on synthetic data in
  `synthetic/`), the desk has no login.
