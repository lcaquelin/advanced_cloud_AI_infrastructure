# Operations

Owner: Saumya

Step 7 of the method. Margaux's third question: what breaks when we're ten times bigger, and who fixes it at
19:05 on a Friday? At the oral, the committee picks a failure and you walk them through it.

How the product runs (`packaged_app/`): every night `run_all.py` loads, tests, scores and decides, then
`gestures.py` writes the week's gestures into the `gestures` table (one row per customer per week) and the
night's summary into `gesture_nights`. At 17:30 `send.py` pushes every row still `decided` to the push
provider (`push`), each push carrying the key `customer_id-wYYYYMMDD`, then marks the row `sent`. Marketing
reads everything on the desk (http://localhost:8000).

## What we watch

| Number | Why it matters | Where we read it | Normal value |
| --- | --- | --- | --- |
| 30-day retention uplift (coupon vs. the 20% held-out group, retention coupons only, D2) | Proves the retention coupons reduce churn (BUSINESS.md) | Today: `synthetic/measure.py`, table 2. In the product: `gestures` rows `sent` vs `held_out`; the desk shows the date the 30-day result can be read | Synthetic: +7.4 pts at week 5 (interval first excludes 0), +11.2 pts at week 8 |
| Score freshness | No coupon on a score older than 24 h (D5) | `decisions.scored_at`, checked by `gestures.py` (`MAX_SCORE_AGE_HOURS=24`); alert "STALE SCORES" on the desk | 0 stale scores |
| The five guardrails | Budget never exceeded, apology cap never exceeded, no apology without a late order, no coupon on a stale or low score, one gesture per customer per week | Checked by `gestures.py` before the night commits; shown on the desk | 0 breaches on all five |
| Night duration and 17:30 send duration | The night must be committed long before 17:30 | `run_all.py` and `send.py` logs | Night: 10.2 s on the first night (8.5 s of it loading a year of orders), 1.5 to 2.2 s after; the gestures step 0.1 s. Send: 281 pushes in 2.7 s |
| Nightly success and weekly spend | Every night runs; 2,000 EUR/week, 800 EUR/week apology cap | `gesture_nights` (one row per night: apology EUR, retention EUR, alerts) and the desk's budget bar | Normal week: 96.70 EUR apologies + 1,896 EUR retention = 1,992.70 EUR. Rainy Friday: apologies stop at 800 EUR |
| Duplicates refused by the push provider | Each one is a crash or a rerun that the key caught | The desk ("duplicate(s) refused"), `push` `/stats` | No new ones on a normal day; +1 after the crash drill (the counter adds up over time) |
| Cost per day | Stays under the CTO's 300 EUR/month cap | In the cloud: the billing report, and a budget alert at 50/90/100 % of 25 USD a month (CLOUD.md) | About 0.31 USD a day: 9.45 USD a month ÷ 30, Google Cloud prices read 3 Dec 2026 (CLOUD.md; planned, not deployed) |

## Our promise

- This is a nightly batch (Level 1, D4), so **customers never wait on it at checkout**. The gestures reach
  phones at 17:30, before the dinner orders.
- Our internal promise: **every night is committed before 06:00, and the 17:30 send finishes in under one
  minute.** Measured: the night takes 10.2 s at most, the send 2.7 s for 281 pushes.
- **0 gestures on the phone twice** (the push provider keeps one message per key), **0 coupons on a score
  older than 24 h**, and **0 guardrail breaches**: a breach rolls the whole night back before anything is
  promised (D8).

## The three likeliest failures

| Failure | How we see it (the alert) | What the customer sees | First action, and who does it |
| --- | --- | --- | --- |
| 1. **30-hour-old churn scores** (the scoring step failed) | `gestures.py` raises "STALE SCORES" and "NO RETENTION TONIGHT"; both on the desk | **No retention coupon that night.** Late customers still get their apology, sized by the delay only: 10 to 20 min late gets a 0 EUR message, more than 20 min a 5 EUR voucher (D5). Drill: 0 coupons, 2 alerts, apologies unchanged at 96.70 EUR | **Saumya (Ops):** do not lower the age limit. Rerun the night once the scores are fresh: `docker compose exec pipeline python run_all.py --today <night>`. A rerun replaces only what is not sent yet (D8). On Friday (the closing night) it must be done before 17:30, or there are no coupons that week |
| 2. **Rainy Friday: 300 late orders** in one evening | Apologies reach the **800 EUR cap**; alert "APOLOGY LIMIT REACHED" on the desk | Late customers are ranked by delay × churn risk: the top ones get their voucher, **the other 186 get a 0 EUR apology message** (nobody late gets nothing; re-measured on 3 Dec). Retention keeps its 1,200 EUR (150 coupons); the week totals exactly 2,000.00 EUR | **Saumya (Ops):** check on the desk that all five guardrails show 0 and the week is ≤ 2,000 EUR. Tell Carla (Business) how many got only a message, in case Margaux wants another split next week |
| 3. **Crash between the push and the record** at 17:30 | `send.py` stops with a non-zero exit code; the rows not recorded stay `decided` | **Nothing twice.** Each push carries the key `customer_id-wYYYYMMDD`; when the row is sent again, the push provider answers "duplicate" and keeps one message. Drill: crash after push 20, the rerun pushed 469 and the provider refused 1: 489 messages for 489 gestures | **Saumya (Ops):** rerun `docker compose exec pipeline python send.py`. Same if the provider was down: `send.py` stops after 3 failures in a row and exits with code 1, nothing is marked sent, and the next run sends everything (281 of 281 in our drill) |

Two more we drilled: a **guardrail breach** (an apology planted on an on-time order) rolls the night back
and writes nothing, so late customers wait one more day; and a **failed closing night** means no coupons that
week unless it is rerun before Friday 17:30.

## What ages over six months

| What ages (model, index, prompt, rules, data) | How we notice | Who refreshes it, and how often |
| --- | --- | --- |
| Churn risk model | The held-out uplift drops toward 0, or the scores drift. Already visible: late customers' mean risk is 0.16 and none reaches 0.5, so the risk part of D3 never fires on real data | Data/ML owner, **every quarter (3 months)** |
| Apology and coupon rules (8 EUR coupon, > 10 min late, 0.5 risk threshold, 800/2,000 EUR caps, 20% held out) | The cap binds every week, the uplift shrinks, or the 0.5 threshold never fires (today: 1 voucher of 10 EUR in a normal week; 0.3 would give 3) | Business (Carla) + Ops (Saumya), **every quarter**. All of them are settings in `packaged_app/docker-compose.yml` |
| Customer behaviour (learning to expect coupons) | Repeat-late customers show a lower uplift than first-time late customers | Data/Business, **every 6 months** |

## A new version of the model (or rules)

- **The bar it must beat:** the current version's **30-day retention uplift** on the **20% held-out group**
  (95% interval excluding 0, so **5+ weeks**), without breaking the **2,000 EUR/week** budget or the
  **800 EUR/week** apology cap, on normal and rainy-Friday weeks alike.
- **How it reaches customers, and how we go back:**
  1. **Shadow (1 week):** run the new version on a copy of the database, compare its gestures with the
     desk's, send nothing. (Not built in `packaged_app` yet.)
  2. **10% canary (2 weeks):** 10% of the eligible customers get the new version; the 20% held out stays.
     (Not built yet either.)
  3. **Everyone:** the new version for all treated customers; 20% still held out.
  4. **Rollback:** put the previous values back in `docker-compose.yml`, `docker compose up -d pipeline desk`,
     and rerun the night. Under a minute (a rerun takes 1.5 to 2.2 s), and it only replaces rows not sent yet
     (D8): after 17:30, the week's coupons stay as they were.

## At ×10

- **What breaks first:** the budget, not a box. In the surge drill (300 late deliveries in 1.5 s through
  `ingest`, the night in 0.1 s) no box suffered; the 800 EUR cap did, and 186 late customers got only a
  message. At ×10 the cap and the budget must grow with the customers (D7).
- **The first box to suffer:** `pipeline`. It runs on one CPU. The load is already incremental (8.5 s for a year of orders on the
  first start, then only the new days: a whole night reruns in 1.5 to 2.2 s), but the features step reads every
  order each night, so that time grows with the orders. Then the 17:30 send: one push after the other (281 in
  2.7 s today), so about 2,800 pushes at ×10, and the provider's rate limit becomes the risk. We did not
  measure ×10.
- **What we change:**
  1. Compute the features from the new days only (each customer's profile updated, not rebuilt from a year of
     orders): the load already works that way.
  2. Send in waves through a queue with several workers (D4), each push keeping the same key, so a retry stays
     harmless.
  3. The indexes the night needs already exist: `orders (customer_id)`, `gestures` primary key
     `(customer_id, week_end)` and `gestures (week_end, family)`. Add one only where a ×10 run shows a slow
     query.