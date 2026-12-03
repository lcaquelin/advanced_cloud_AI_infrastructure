# Popote: one budget, two gestures

Group 7   Members: Saumya Joshi, Miguel Negron, Louise Caquelin, Carla Chaume

**In one sentence:** one weekly budget for two gestures: customers delivered late get an apology sized to the
delay and their churn risk, then what is left goes to at-risk customers worth winning back, the most valuable
first. One gesture per customer per week, never over budget.

- **Modules:** card D (the late-delivery apology) + card C (the coupon budget optimiser).
- **The decision it changes:** who gets a gesture this week, which one, and how much. Decided every night,
  sent at 17:30, before the dinner orders.
- **The KPI:** customers still ordering 30 days later per 1,000 EUR of retention coupons, targeted vs a held-out
  group (retention only).
- **The guardrails:** budget never above 2,000 EUR a week, apologies never above 800 EUR; no customer with two
  gestures in a week; no apology for an order that was not late; no retention decision on a score older than 24 h.
- **How it runs:** two steps after the churn scores: `gestures.py` (every night, writes the week's gestures) and
  `send.py` (pushes them at 17:30, with a key per customer and week so a rerun never sends twice). Batch, not real
  time (Level 1).

## Run it (5 steps)

You need Docker (Docker Desktop started) and nothing else. On a fresh clone of `main` (3 Dec): 48 s to build
without cache, then 17 s to start; count 3 to 5 minutes if the base images (Postgres, MinIO, Python) must be
downloaded first.

1. Get the repository and go to the product's folder:
   ```bash
   git clone https://github.com/lcaquelin/advanced_cloud_AI_infrastructure.git
   cd advanced_cloud_AI_infrastructure/packaged_app
   ```
2. Start everything with one command. It returns once the first night has run:
   ```bash
   docker compose up -d --build --wait
   ```
   Port 8000 already used (a course lab still running)? `DESK_PORT=8100 docker compose up -d --build --wait`,
   then use port 8100 below.
3. Open http://localhost:8000: the desk, the page marketing reads every morning. Expected: the week of Fri 30 Oct
   to Thu 5 Nov, 1,992.70 EUR spent of 2,000 EUR, all five guardrails at 0.
4. Check everything at once:
   ```bash
   docker compose exec pipeline python drill.py check
   ```
   Expected: `5 of 5 PASS` (a normal week, 300 late orders in one evening, a crash between send and record, stale
   scores, back to the plain week). The same three things to try one by one, and what does not work yet:
   [`packaged_app/README.md`](packaged_app/README.md).
5. Stop and leave nothing behind:
   ```bash
   docker compose down -v
   ```

## The repository

```
PLAN.md                  our business case, one page
packaged_app/            our product: docker-compose.yml, README.md (how to start it), the service folders
docs/BUSINESS.md         the pain, the decision, the KPIs, the value line, wrong by half
docs/ARCHITECTURE.md     the functional view, the system view, the detailed architecture
docs/DECISIONS.md        our numbers, then one record per trade-off
docs/OPERATIONS.md       what we watch, the three likeliest failures, what ages
docs/CLOUD.md            box by box in the cloud, the monthly bill
docs/diagrams/           the drawings (.excalidraw sources and their PNG exports)
synthetic/               simulated coupon data with a planted effect, and the measurement that finds it
world/                   copied from the course, unchanged (the compose file reads it as ../world)
```

## Who owns what

| Part | Owner |
| --- | --- |
| `packaged_app/` (the product and its README) | Miguel Negron |
| `docs/BUSINESS.md` (and `PLAN.md`) | Carla Chaume |
| `docs/ARCHITECTURE.md` and `docs/CLOUD.md` | Louise Caquelin |
| `docs/OPERATIONS.md` | Saumya Joshi |

`docs/DECISIONS.md` is shared: each member writes the decisions of their part. Each member owns one part and
answers the question on it at the oral. The curveballs are prepared as a group; one is picked live at the oral.

## Start here

1. [`packaged_app/README.md`](packaged_app/README.md): start the product with one command, and three things to try.
2. [`docs/BUSINESS.md`](docs/BUSINESS.md), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md),
   [`docs/OPERATIONS.md`](docs/OPERATIONS.md), then [`docs/CLOUD.md`](docs/CLOUD.md): the four parts of the oral.
3. [`docs/DECISIONS.md`](docs/DECISIONS.md): every trade-off, with our numbers.
4. [`synthetic/README.md`](synthetic/README.md): our assumptions on coupons, to challenge.


## Status

| Date | Done | Next |
| --- | --- | --- |
| Mon 16 Nov | `PLAN.md` sent | `docs/BUSINESS.md`, first decisions |
| Mon 30 Nov |  `PLAN.md`, `synthetic/`, `DECISIONS.md` D1 to D5 | product, operations, architecture |
| Wed 2 Dec | `docs/BUSINESS.md`, `docs/OPERATIONS.md` + D6, `packaged_app/` (Level 1) + D7, D8 | `docs/ARCHITECTURE.md`, `docs/CLOUD.md`, the 3 oral slides |
| Thu 3 Dec | `docs/ARCHITECTURE.md` (with p95 measured on `packaged_app/`), `docs/CLOUD.md` (cloud-agnostic plan + Google Cloud, prices read on Google's pages: about 9.45 USD a month), three drawings in `docs/diagrams/`, D9, D10, cost per day in `docs/OPERATIONS.md` | the oral slides (PDF), everything sent by Thu 3 Dec 23:59 |
