# Operations

Owner: Saumya

Step 7 of the method. Margaux's third question: what breaks when we're ten times bigger, and who fixes it at
19:05 on a Friday? At the oral, the committee picks a failure and you walk them through it.

## What we watch

| Number | Why it matters | Where we read it | Normal value |
| --- | --- | --- | --- |
| 30-day retention uplift (treated vs. 20% held-out control) | Proves apologies + retention coupons actually reduce churn (from BUSINESS.md) | `synthetic/measure.py` / weekly A/B report | +8 to +11 pts (95% CI excludes 0 after 5+ weeks) |
| Score freshness & guardrail violations | Prevents acting on stale churn scores (> 24 h), duplicate gestures, or non-late apologies | `scores.updated_at` in `decide.py` + `idempotency_key` (`customer_id-w{week}`) logs | Score age < 24 h; 0 duplicates; 0 non-late apologies |
| `notify` / batch job p95 latency | Ensures nightly gesture runs finish before morning (customers don't wait at checkout) | `[TBD: Miguel's packaged_app logs / Control Room]` | `[TBD: measured p95 from Miguel]` |
| Nightly job success rate & weekly spend | Confirms 100% completion and enforces 2,000 EUR/week (800 EUR/week apology cap) | `[TBD: Miguel's decisions/gestures table]` | 100% job success; 250–380 EUR apologies (800 EUR cap on Rainy Fridays); ≤ 2,000 EUR total |
| Cost per day | Stays under the CTO's 300 EUR/month cap | `[TBD: Louise's CLOUD.md monthly bill ÷ 30]` | `[TBD: Louise's daily cost]` (< 10 EUR/day) |

## Our promise

- This is a nightly batch pipeline (`decide.py` → `notify`), so **customers never wait on it at checkout**. Our internal SLA: **95% of nightly `decide.py` + `notify` runs complete in under `[TBD: Miguel's measured batch time]`**, with **0% duplicate gestures or decisions on > 24 h stale scores**.

## The three likeliest failures

| Failure | How we see it (the alert) | What the customer sees | First action, and who does it |
| --- | --- | --- | --- |
| 1. **30-hour-old churn scores** (upstream scoring job failed) | `decide.py` freshness check fails (`score_age > 24 h`) and aborts; error in batch logs | **Nothing wrong**—fail-closed means no one gets a wrong coupon | **Saumya (Ops):** Do not force-run `decide.py`. Fix/rerun the upstream scoring job, then rerun `decide.py` once scores are < 24 h old. |
| 2. **Rainy Friday: 300 late orders** (spike in `late_minutes > 10`) | Apology spend hits the **800 EUR/week cap**; warning in `decide.py` summary | Top ~100 highest-risk customers (`delay × churn_risk`) get the apology; the rest get nothing (no budget overrun) | **Saumya (Ops):** Confirm the 800 EUR cap held and 0 duplicate/over-budget gestures fired. Report the cap hit to Business (Carla) if they want to adjust the cap next week. |
| 3. **Crash between `notify` send and DB record** | `notify` job exits non-zero; outbox rows remain in `pending` state | Risk of a customer receiving a second email/coupon if naively retried | **Saumya (Ops):** Because `decide.py` writes `pending` rows to `[TBD: Miguel's table]` *before* `notify` sends (Outbox pattern) and passes `customer_id-w{week}` as the idempotency key, **safely rerun `notify`**—the provider deduplicates any already-sent key, and `notify` marks rows `sent` (0 double coupons). |

## What ages over six months

| What ages (model, index, prompt, rules, data) | How we notice | Who refreshes it, and how often |
| --- | --- | --- |
| Churn risk model | 20% held-out A/B uplift drops toward 0 or calibration drifts | Data/ML owner, **every quarter (3 months)** |
| Apology & coupon rules (8 EUR coupon, > 10 min late, 800/2,000 EUR caps) | Apology cap hits every week or uplift shrinks | Business (Carla) + Ops (Saumya), **every quarter** |
| Customer behavior (learning to expect coupons) | Repeat-late customers show lower uplift than first-time late customers | Data/Business, **reviewed every 6 months** |

## A new version of the model (or prompt, or rules)

- **The bar it must beat:** Must beat the current champion on **30-day retention uplift** (with 95% CI excluding 0, measured over **5+ weeks** on the **20% held-out control group**), without exceeding the **2,000 EUR/week** budget or **800 EUR/week** apology cap. Checked across both **high-value** and **rainy-Friday (late-order)** segments.
- **How it reaches customers & rollback:**
  1. **Shadow (1 week):** Run new model/rules alongside production, log decisions without sending.
  2. **10% canary (2 weeks):** Route 10% of eligible customers to the new version, keeping the 20% held-out control.
  3. **Everyone:** Promote to 80% treated (20% still held out).
  4. **Rollback:** Flip the config flag in `decide.py` back to the previous version and rerun (< 2 minutes).

## At ×10

- **Which box breaks first:** `notify` making synchronous HTTP calls to the email/coupon provider (slows down or hits rate limits at 10× volume), and `decide.py` doing full-table scans on orders/customers.
- **What we change:**
  1. Put a **queue + rate-limited workers** between `decide.py` and `notify` so `notify` retries safely with backoff.
  2. Add **SQL indexes** on `(customer_id, week)` and `(order_id, delivered_at)` in `[TBD: Miguel's DB]` so `decide.py` stays fast at 10× rows.