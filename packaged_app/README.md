# Popote: one budget, two gestures

Group 7   Owner of `packaged_app/`: Miguel Negron   Modules: card D (the late-delivery apology) + card C (the coupon
budget optimiser)

Every night, one step after lab 2's `decide.py` spends **one weekly budget** where it keeps customers. First it sends
an apology to every customer delivered late, sized to the delay and their churn risk, within a cap. Then the rest
goes to at-risk customers as retention coupons, with a held-out group to prove they work. Marketing reads the result
on one page every morning.

## Start it (one command)

```bash
cd packaged_app
docker compose up -d --build --wait
```

It returns once the first night has run. That took 2 min 15 s on our laptop: 114 s to build without cache (the
base images were already downloaded), then 21 s to start, including the first night (10 s). On a laptop that must
also download the base images (Postgres, MinIO, Python), count 3 to 5 minutes.

Port 8000 already used? Set another one first: `DESK_PORT=8100 docker compose up -d --build --wait` (or put
`DESK_PORT=8100` in a `.env` file in this folder).

## Open

- http://localhost:8000 is the desk, the page marketing opens. It shows the week of **Fri 30 Oct to Thu 5 Nov**
  (the world's last week, closed by the night of Fri 6 Nov):
  - the budget split (apologies vs retention, with the cap);
  - the five guardrails;
  - the alerts;
  - who gets what, and what was sent;
  - the comparison group, and the date its 30-day result can be read;
  - the latest messages on the phones (the push provider's side).

  It refreshes every 10 s. `/api/week` gives the same numbers as JSON.

## Three things to try

1. **Read the week on the desk.** On a normal week:
   - 44 late customers got an apology, for 96.70 EUR in all: 15 got a 5 EUR voucher, 1 a 10 EUR voucher, 3 a free
     delivery, and 25 a 0 EUR message (low risk, under 20 min late).
   - Then 237 retention coupons of 8 EUR went out (1,896 EUR), and 57 customers were held out.
   - The week used 1,992.70 EUR of the 2,000 EUR, and all five guardrails show 0 breaches.
2. **A rainy Friday: 300 late orders in one evening.**

   ```bash
   docker compose exec pipeline python drill.py rainy-friday
   ```

   300 orders are placed on Fri 30 Oct evening. They are delivered late through `ingest` (the courier app's
   webhook), then the night runs again. On the desk:
   - apologies stop at the 800 EUR cap, and 145 customers get a 0 EUR message instead of a voucher (an alert says so);
   - retention keeps its 1,200 EUR (150 coupons);
   - the week totals exactly 2,000 EUR, and every guardrail holds.
3. **The crash between send and record.** Run the 17:30 send, which dies after the 20th push before recording
   it, then run it again:

   ```bash
   docker compose exec pipeline python send.py --crash-after 20
   docker compose exec pipeline python send.py
   ```

   The second run sends everything again that is not recorded as sent, the 20th push included. The push provider
   refuses that one: the desk shows "1 duplicate(s) refused", and one message per gesture on the phones (the table
   "On the phones" at the bottom). Each push carries the gesture's key (customer + week).

**All of it at once, before a demo:**

```bash
docker compose exec pipeline python drill.py check
```

It runs the normal week, the 300 late orders, the crash and the stale scores, each with what must hold, then
puts the week back. It prints PASS or FAIL per line and exits with code 1 on a FAIL. On our laptop: 5 of 5 PASS in
8 s, twice in a row.

More drills:
- **Scores 30 hours old:** `docker compose exec pipeline python drill.py stale`. Run it after `drill.py reset`
  (below), before any coupon is sent. No coupons go out, an alert is raised, and apologies are sized by the delay
  only.
- **Start the week over:** `docker compose exec pipeline python drill.py reset`. It deletes the drill orders,
  rescores everyone and decides the week again. The push provider keeps what it already sent, so a resend shows
  duplicates.
- **Run the whole night by hand:** `docker compose exec pipeline python run_all.py --today 2026-11-06`. A rerun only
  replaces what that night has not sent yet.
- **Change who counts as "at risk" for an apology** (D3; 0.5 by default). No late customer reaches 0.5 on this
  world, so the 10 EUR voucher only comes from repeated delays. Try 0.3 on tonight's run:
  `docker compose exec -e APOLOGY_RISK_THRESHOLD=0.3 pipeline python gestures.py --today 2026-11-06`.
  Apologies go from 96.70 to 115.60 EUR, with 3 vouchers of 10 EUR instead of 1. Run it again without `-e` to go
  back.
- **Change any other rule:** e.g. `APOLOGY_CAP_EUR=600 docker compose up -d pipeline desk`, then run the night
  again. The settings are in `docker-compose.yml`: budget, cap, risk threshold, held-out share, score age.

## The boxes

| Box | From | What it does | Published port | Survives a restart? `down -v`? |
| --- | --- | --- | --- | --- |
| `desk` | new | the page marketing opens (read-only) | 8000, on 127.0.0.1 | nothing to keep |
| `pipeline` | lab 2 + new | the night: load, tests, features, score, decide, **gestures**; `send.py` at 17:30; the drills | none | its work is in `db` and `minio` |
| `db` | lab 2 | Postgres: orders, deliveries, scores (`decisions`), **gestures**, **gesture_nights** | none | yes / no |
| `minio` | lab 2 | the lake (Parquet by day) | none | yes / no |
| `ingest` | lab 2 | the courier app's webhook: delivery events, each `event_id` kept once | none | in `db` |
| `push` | new | a stand-in for the phone push provider: one message per key | none | yes (SQLite on a volume) / no |

`docker compose config` prints the whole file. The world (customers, orders, deliveries, churn model) is `../world`,
copied unchanged from the course and mounted read-only.

## What doesn't work yet

- **No scheduler.** The night runs once, when the box first starts. 01:00 (`run_all.py`) and 17:30 (`send.py`)
  are run by hand here. In production they would be a scheduler's two jobs (cron, Airflow, Cloud Scheduler).
- **One week only.** The world has no order after Thu 5 Nov, so the night of Fri 6 Nov is the only closing night
  to replay.
- **No real phones.** `push` is a stand-in for the provider, and the texts are placeholders in English.
- **No outcome yet.** Redemptions and "still ordering 30 days later" don't exist in the course world. The product
  records who was held out, so the comparison can be made 30 days later. The measurement itself is shown on
  synthetic data in `../synthetic/`.
- **The week is decided in one go on the first start.** The closing night runs alone and catches up the week,
  which is the same as missing every other night. Run night by night, the same week answers the same 44 late
  customers, but spends 86.70 EUR on apologies, not 96.70. A customer late twice in a week keeps the first
  order's gesture: one gesture a week (DECISIONS.md, D7).
- **A failed closing night means no coupons that week.** It must be rerun before Friday 17:30.
- **Stale scores, "sized by the delay only":** 10 to 20 min late gets a 0 EUR message, more than 20 min a 5 EUR
  voucher, as if nobody were at risk; a repeated delay still moves one level up.
- **The `action` column** that `decide.py` writes (`coupon_20`, `priority_delivery`) is lab 2's old rule, kept
  unchanged. Our product reads only the score: `gestures.py` replaces that rule.
- **Two clocks.** `scored_at` is the real time of the run (Dec 2026 on the desk), so the 24-hour freshness rule
  works. The orders are on the world's calendar (Nov 2026).
- **"Value" is a stand-in:** a customer's spend over the last 365 days, not their margin.
- **The lab's churn model** scores 1,199 of 2,000 customers at 0.5 or more (mean 0.59). The retention budget runs
  out long before the eligible customers do.
- **The drills write into the database:** `drill.py reset` brings it back.
- **The desk has no login.** It is published on 127.0.0.1 only.

## Stop it

```bash
docker compose down        # docker compose down -v also deletes the volumes (database, lake, pushes)
```
