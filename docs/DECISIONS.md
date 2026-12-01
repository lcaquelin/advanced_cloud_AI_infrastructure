# Decisions

Owner: shared. Each member writes the decisions of their part (the name is on each entry).

Two parts: **our numbers** first (what we measured), then **one entry per decision** (why we chose it). The
decisions point at the numbers instead of repeating them.

A number counts only if we measured it and say where. The numbers below come from our synthetic run
(`synthetic/`, seed 7, 8 weeks, 2,000 customers a week): the course world has no coupon data, so we simulate it
with an effect we planted (assumptions in `synthetic/README.md`). Variants are run by changing one line of
`ASSUMPTIONS` in `generate.py`.

---

## Our numbers

### Module 1: the late-delivery apology (card D)

| What we measured | Before | After | Where and how | Date |
| --- | --- | --- | --- | --- |
| Apology spend per week, normal weeks | no rule | 256 to 379 EUR | `python generate.py && python measure.py`, table 1 | 30 Nov |
| Apology spend per week, 300 late orders on Friday, **no cap** | | 1,608 to 1,769 EUR | variant `apology_cap_eur = 2000`, `--rainy-friday` | 30 Nov |
| Same, **cap 800 EUR** | | 796 to 798 EUR, then 250 to 284 free messages a week | `--rainy-friday --out data_rainy`, table 1 | 30 Nov |
| Double gestures, gestures on non-late orders | | 0 and 0, every week, every run | `measure.py`, table 1 | 30 Nov |

What surprised us: without a cap, one rainy Friday a week leaves only 224 to 384 EUR for retention (28 to 48
coupons instead of 150). The apologies do not just cost money: they crowd out the gesture that pays most.

### Module 2: the coupon budget (card C)

| What we measured | Before | After | Where and how | Date |
| --- | --- | --- | --- | --- |
| Retention coupons sent per week | random | 202 to 217 (normal), 150 (rainy, 1,200 EUR protected) | `measure.py`, table 1 | 30 Nov |
| Uplift: churn held-out minus targeted, after 8 weeks | | +11.2 pts [+6.2, +16.2] (planted 9.0) | `measure.py --check`, data/ | 30 Nov |
| Same, rainy Fridays | | +7.9 pts [+1.8, +13.9] (planted 8.8) | `measure.py --check --data data_rainy` | 30 Nov |
| Week the interval first excludes 0 (held-out 20 %) | | week 5 | `measure.py`, table 2 | 30 Nov |
| Width of the interval after 8 weeks: held-out 20 % vs 10 % | | 10 pts vs 14 pts | variant `held_out_share = 0.10` | 30 Nov |
| Value line (retention, 8 weeks) | | 14,085 EUR normal, 6,028 EUR rainy | `measure.py`, value line | 30 Nov |

What surprised us: even with a 10-point effect planted, we need about 5 weeks of data, plus the 30-day horizon,
before we can say the coupon works. We learn slowly.

### The whole product

To fill on `packaged_app/` (product owner).

| What we measured | Value | Where and how | Date |
| --- | --- | --- | --- |
| memory of all boxes at rest (`docker stats`) |  |  |  |
| one nightly run end to end (scores, apologies, coupons) |  |  |  |
| under a surge (Control Room Traffic panel, x5 or x20) |  |  |  |

Which box is the first to suffer, and how did you see it? ........

---

## The decisions

### D1 · Apologies are capped at 40 % of the weekly budget (800 EUR); retention keeps 1,200 EUR

Date and session: 30 Nov, after Thomas's feedback on PLAN.md. Written by: Carla Chaume.

**The decision.** Apologies go first but stop at 800 EUR a week; above the cap a late customer gets a 0 EUR
personal message. Margaux sets the split every week; unused apology budget goes back to retention.

**The options we dropped.** No cap, apologies first: a rainy Friday eats the week. A fixed 50/50 split:
simple, but wastes the apology half on normal weeks (we spend 256 to 379 EUR). A daily cap: protects each day,
but a bad Friday would still leave late customers with nothing while Monday's share sits unused.

**Our number.** Module 1: rainy weeks without a cap leave 224 to 384 EUR for retention; with the cap, 1,200 EUR,
and the value line stays at 6,028 EUR over 8 weeks.

**What breaks first.** Customers who got only a message after a big delay complain. We would see it in the
count of 0 EUR messages per week (250 to 284 on rainy weeks) and in their churn.

**With ten times more customers.** The cap must scale with the budget, not stay at 800 EUR; on a city-wide
storm, more customers get messages. We would rank by delay x risk (already the rule) and review the split weekly.

### D2 · The held-out group applies to retention coupons only (20 %)

Date and session: 30 Nov, after Thomas's feedback. Written by: Carla Chaume.

**The decision.** 1 in 5 customers eligible for a retention coupon gets nothing, drawn at random before the
ranking. Late customers always get an apology. Business hypothesis, Margaux's answer: "we never ignore a
customer we let down."

**The options we dropped.** A held-out group on apologies too: we could measure them, but holding back an
apology from a customer we failed costs trust. No held-out at all: we could never prove the coupon works.
10 % held-out: fewer coupons lost, but a wider interval.

**Our number.** Module 2: with 20 %, the interval is 10 points wide after 8 weeks and excludes 0 at week 5;
with 10 %, it is 14 points wide.

**What breaks first.** The measurement, not the system: with few coupons a week, the interval stays wide. We
would see it in table 2 of `measure.py`. To measure apologies anyway, we compare two sizes (5 EUR vs 10 EUR).

**With ten times more customers.** Ten times more coupons: the interval shrinks and we could lower the
held-out to 10 % and give more coupons, at the same precision.

### D3 · Late means more than 10 minutes; the gesture grows with the delay and the churn risk

Date and session: 16 Nov (PLAN.md), confirmed 30 Nov. Written by: Carla Chaume.

**The decision.** Under 10 min: nothing. 10 to 20 min: free delivery if churn risk >= 0.5. Over 20 min: 5 EUR,
10 EUR if risk >= 0.5. A 2nd late order within 30 days moves the customer up one level.

**The options we dropped.** A gesture for every delay: expensive, and customers learn to expect it. Only
at-risk customers: a loyal customer 40 minutes late gets nothing and becomes at risk. A fixed gesture: too
much for small delays, too little for big ones.

**Our number.** Module 1: 256 to 379 EUR a week on normal weeks, well under the 800 EUR cap.

**What breaks first.** Customers learn the rule ("40 min late = 10 EUR"). We would watch gestures per customer
over a month, and the share of late orders that end in a complaint.

**With ten times more customers.** The thresholds stay; the spend grows with the number of late orders, and
the cap (D1) decides. Thresholds should be set per store, from its own delays.

### D4 · Decided in the nightly batch, sent at 17:30, not in real time (Level 1)

Date and session: 16 Nov (PLAN.md) Written by: Carla Chaume

**The decision.** Every night the pipeline decides all gestures; they are sent at 17:30, before the dinner
orders. Just before sending, anyone who ordered since the score was computed is skipped.

**The options we dropped.** Real time (Level 2: a queue and an apology worker): the apology arrives at once,
but it needs a new service and an idempotency key. Sending in the morning: earlier, but the customer reads it
when not about to order.

**Our number.** None yet, on purpose: every apology goes out the next day, so there is nothing to compare.
Same-evening vs next-day apologies can only be measured with Level 2.

**What breaks first.** The apology arrives up to a day late, and some customers have already left. Between the
nightly decision and 17:30 the customer may have ordered (the stale profile, session 1): the check before
sending covers it.

**With ten times more customers.** One push at 17:30 hits many phones at once: send in waves through the queue
(session 4). Level 2 becomes worth it if same-evening apologies prove to keep more customers.

### D5 · Scores older than 24 hours: no retention coupons that night; apologies still go out

Date and session: 30 Nov (drill from Thomas's feedback). Written by: Carla Chaume.

**The decision.** If the churn scores are older than 24 h, the retention step sends nothing and raises an
alert. Apologies still go out, sized by the delay only: a late order is a fact, not a prediction.

**The options we dropped.** Use the old scores anyway: coupons to customers who already ordered. Stop
everything: late customers pay for a broken pipeline.

**Our number.** Lab 2 notebook, section 5: the coupon strategy refused Inès's 30-hour-old score.

**What breaks first.** Two failed nights in a row: no retention coupons for two days. We would see it in the
nightly job's success and in "coupons sent per day" dropping to 0.

**With ten times more customers.** Same rule; the nightly run gets longer, so the alert must fire before
17:30, not the next morning.

### D6 · Crash-safe outbox: the gesture is written first, sent with its key, then marked sent

Date and session: 1 Dec (Operations). Written by: Saumya Joshi.

**The decision.** The night writes every gesture in the `gestures` table as `decided`, with a unique key
`customer_id-wYYYYMMDD` (customer + week). At 17:30 `send.py` pushes it with that key, and only then marks the
row `sent`. The push provider keeps one message per key: a second push with the same key is answered
"duplicate" and never reaches the phone.

**The options we dropped.** Record first as sent, then push: a crash in between loses the gesture (it says
sent, nothing was pushed). Push without a key: a crash between the push and the record makes the retry send
it twice. Our choice sends at least once on our side and exactly once on the phone: the key decides, not our
code.

**Our number.** The crash drill on `packaged_app`: `send.py` killed right after push 20, before recording it;
the rerun pushed the 469 others and the provider refused 1 duplicate: 489 messages for 489 gestures. With the
provider down, `send.py` stopped after 3 failures in a row with exit code 1, marked nothing sent, and the next
run sent all 281.

**What breaks first.** The key only protects within a week: the same customer can rightly get a gesture next
week. And if the provider lost its record of keys, a rerun could send twice; we would see it as 0 duplicates
refused after a crash on the desk.

**With ten times more customers.** Same pattern: the send moves to a queue with several workers (D4), each
push keeping the gesture's key, so any retry stays harmless. With Level 2 (real-time apologies), the apology
worker uses the same key.