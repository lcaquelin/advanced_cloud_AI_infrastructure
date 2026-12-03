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

## The repository

```
PLAN.md                  our business case, one page
packaged_app/            our product: docker-compose.yml, README.md (how to start it), the service folders
docs/BUSINESS.md         the pain, the decision, the KPIs, the value line, wrong by half
docs/ARCHITECTURE.md     the functional view, the system view, the detailed architecture
docs/DECISIONS.md        our numbers, then one record per trade-off
docs/OPERATIONS.md       what we watch, the three likeliest failures, what ages
docs/CLOUD.md            box by box in the cloud, the monthly bill
synthetic/               simulated coupon data with a planted effect, and the measurement that finds it
world/                   copied from the course, unchanged (the compose file reads it as ../world)
```

## Who owns what

| Part | Owner |
| --- | --- |
| `packaged_app/` (the product and its README) | Miguel Negron |
<<<<<<< HEAD
| `docs/BUSINESS.md` (and `PLAN.md`) | ........ |
| `docs/ARCHITECTURE.md` and `docs/CLOUD.md` | ........ |
| `docs/OPERATIONS.md` | ........ |
=======
| `docs/BUSINESS.md` (and `PLAN.md`) | Carla Chaume |
| `docs/ARCHITECTURE.md` and `docs/CLOUD.md` | Louise Caquelin |
| `docs/OPERATIONS.md` | Saumya Joshi |
>>>>>>> origin/main

`docs/DECISIONS.md` is shared: each member writes the decisions of their part. Each member owns one part and
answers the question on it at the oral. The curveballs are prepared as a group; one is picked live at the oral.

## Start here

1. [`packaged_app/README.md`](packaged_app/README.md): start the product with one command, and three things to try.
2. [`docs/BUSINESS.md`](docs/BUSINESS.md), then [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and
   [`docs/OPERATIONS.md`](docs/OPERATIONS.md): the three parts of the oral.
3. [`docs/DECISIONS.md`](docs/DECISIONS.md): every trade-off, with our numbers.
4. [`synthetic/README.md`](synthetic/README.md): our assumptions on coupons, to challenge.


## Status

| Date | Done | Next |
| --- | --- | --- |
| Mon 16 Nov | `PLAN.md` sent | `docs/BUSINESS.md`, first decisions |
| Mon 30 Nov |  `PLAN.md`, `synthetic/`, `DECISIONS.md` D1 to D5 | product, operations, architecture |
| Wed 2 Dec | `docs/BUSINESS.md`, `docs/OPERATIONS.md` + D6, `packaged_app/` (Level 1) | `docs/ARCHITECTURE.md`, `docs/CLOUD.md`, the 3 oral slides |
