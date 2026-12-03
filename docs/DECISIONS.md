# Decisions

Owner: shared. Each member writes the decisions of their part (the name is on each entry).

Two parts: **our numbers** first (what we measured), then **one entry per decision** (why we chose it). The
decisions point at the numbers instead of repeating them.

A number counts only if we measured it and say where. The numbers of the two modules come from our synthetic
run (`synthetic/`, seed 7, 8 weeks, 2,000 customers a week): the course world has no coupon data, so we simulate
it with an effect we planted (assumptions in `synthetic/README.md`). Variants are run by changing one line of
`ASSUMPTIONS` in `generate.py`. The numbers of the whole product are measured on `packaged_app/`, on the course
world's real deliveries.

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

Measured on `packaged_app/`, on the course world. Real deliveries, not synthetic: the week Fri 30 Oct to Thu
5 Nov, closed by the night of Fri 6 Nov. Measured by Miguel Negron.

| What we measured | Value | Where and how | Date |
| --- | --- | --- | --- |
| first start, from a fresh copy | 114 s to build (no cache, base images already downloaded) + 21 s to start, first night included | `docker compose build --no-cache`, then `up -d --wait` | 1 Dec |
| memory of all boxes at rest | about 355 MiB: minio 221, ingest 45, db 43, desk 30, push 14, pipeline 2 | `docker stats --no-stream` | 1 Dec |
| one nightly run end to end (load, tests, features, score, decide, gestures) | 10.2 s on the first night (loading 33,364 orders: 8.5 s), 1.5 to 2.2 s on a rerun; the gestures step itself: 0.1 s | pipeline logs (`run_all.py`) | 1 Dec |
| a normal week, real deliveries (540 orders, 47 late by more than 10 min) | 44 late customers: 96.70 EUR of apologies (25 got only a 0 EUR message); 237 coupons (1,896 EUR), 57 held out; 1,992.70 EUR of 2,000 | the desk, after the first start (the closing night alone, catching up the week) | 1 Dec |
| the same week, night by night (Sat 31 Oct to Fri 6 Nov) | 44 late customers again, but 86.70 EUR of apologies; 239 coupons. One customer late twice got the first order's 0 EUR message, not the second's 10 EUR (one gesture a week) | `gestures.run()` for each night, in the pipeline box | 1 Dec |
| the push provider down at 17:30 | `send.py` stops after 3 failures in a row (11.7 s) and exits with code 1; nothing marked sent; the next run sent all 281 | `docker compose stop push`, `send.py`, start, `send.py` | 1 Dec |
| the late customers' churn risk, against the 0.5 threshold of D3 | 44 late customers: 15 under 0.1, 15 from 0.1 to 0.2, 9 from 0.2 to 0.3, 4 from 0.3 to 0.4, 1 from 0.4 to 0.5, none above. Threshold 0.3: apologies 115.60 EUR (3 vouchers of 10 EUR); 0.2: 153.40 EUR (8); 0.5: 96.70 EUR (1) | `APOLOGY_RISK_THRESHOLD` on `gestures.py` | 1 Dec |
| all the drills at once (`drill.py check`) | 5 of 5 PASS in 8 s, twice in a row: normal week, 300 late orders, crash, stale scores, back to the plain week | `docker compose exec pipeline python drill.py check` | 1 Dec |
| a guardrail broken on purpose (an apology planted on an on-time order) | the night raised "no apology without a late order (1)" and rolled back: nothing written | a bad row inserted, then the night | 1 Dec |
| under a surge: 300 late deliveries in one evening | 300 events through `ingest` in 1.3 to 1.5 s, all `201`; the night again in 0.1 s: apologies 800 EUR (cap), 186 capped to a 0 EUR message, retention 1,200 EUR (150 coupons), total 2,000.00 | `drill.py rainy-friday` | 1 Dec; the 186 re-measured on 3 Dec on a fresh clone of `main`, after the ranking fix (145 before it) |
| crash between send and record | crash after push 20; the rerun pushed 469 and the provider refused 1 duplicate: 489 messages for 489 gestures | `send.py --crash-after 20`, then `send.py` | 1 Dec |
| scores 30 hours old | 0 coupons, 2 alerts (stale scores, no retention tonight). Apologies sized by the delay only: 96.70 EUR on the normal week, the same as with scores (no late customer is at risk); 800 EUR with the rainy-Friday orders, plus a 3rd alert (cap reached for 19) | `drill.py stale` | 1 Dec |

What surprised us:
- **Apologies are much cheaper on real data than in the simulation:** 96.70 EUR against 256 to 379 EUR. The world
  has fewer orders (540 a week against about 1,200), though more of them late (8.7 % against 5 to 7 %). But above
  all, **no late customer is "at risk"**: their mean churn score is 0.16 (0.59 for everyone), and none reaches 0.5.
  They ordered recently, and recency drives the model. So the risk-based sizing of D3 never fires on real data:
  the 10 EUR voucher and the free deliveries came only from repeated delays. D3's 0.5 threshold needs another look.
- **The model scores more customers at risk than the simulation assumed:** 1,199 of 2,000 at 0.5 or more. The
  budget, not the list of eligible customers, decides how many coupons go out.

Which box is the first to suffer, and how did you see it? None did in the surge drill: 300 events in 1.5 s, and
the night in 0.1 s. **The budget is what breaks first**: the cap binds, and 186 late customers get only a
message (the desk's alert). Among the boxes, `pipeline` grows with the customers: one CPU, and the load step
took 8.5 s to load a year of orders on the first start (later nights load only the new days), and the features
step reads every order each night. We did not measure ×10.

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

**The decision.** 10 min or less: nothing. 11 to 20 min: free delivery if churn risk >= 0.5, otherwise an apology
message with no voucher (0 EUR). Over 20 min: 5 EUR, 10 EUR if risk >= 0.5. A 2nd late order within 30 days moves
the customer up one level (a 0 EUR message becomes a free delivery).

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

### D7 · The week runs Friday to Thursday: apologies every night against the weekly cap, coupons on the closing night

Date and session: 1 Dec, building `packaged_app/`. Written by: Miguel Negron.

**The decision.** Every night, `gestures.py` answers the week's late orders that have no gesture yet, within
what is left of the 800 EUR cap. The night of Friday closes the week (Fri to Thu): it gives the coupons what the
apologies left, and they are sent at 17:30, before the weekend's orders. Gestures are read from the database (the
truth), not the lake.

**The options we dropped.** Everything once a week: a customer delivered late on Saturday would wait 6 days for
an apology. Coupons every night with a seventh of the budget: a rainy Friday could no longer take from that
week's coupons, so the cap would protect nothing, and the held-out group would be 8 customers a night. Reading
late orders from the lake: an order delivered after the nightly load would be missed, and the rainy-Friday
orders would trip lab 2's volume test.

**Our number.** The whole product: a normal week spends 96.70 EUR on apologies and 1,896 EUR on 237 coupons;
on the rainy Friday the cap binds at 800 EUR and retention keeps 1,200 EUR. A missed night is caught up: run
night by night or as the closing night alone, the same 44 late customers are answered.

**What breaks first.** Three things, all visible on the desk:
- **A second late order in the same week gets nothing more.** Night by night, one customer got a 0 EUR message
  for a first, small delay, then nothing for a 10 EUR one two days later (86.70 EUR against 96.70 EUR when the
  week is decided at once). One gesture a week wins over "repeated delays move up one level" inside a week.
- **A failed closing night means no coupons that week.** The next night belongs to the next week, so it must be
  rerun before Friday 17:30.
- **A late order after the coupons are sent** has only what the budget has left: 7.30 EUR in our drill (re-measured
  on 3 Dec on a fresh clone of `main`), so one 5 EUR voucher, and 257 late customers got a message (alert "APOLOGY
  LIMIT REACHED").

**With ten times more customers.** About 440 late customers and 2,400 coupons a week: the same steps, but the
cap and budget must grow with them, and 17:30 sends in waves (D4).

### D8 · One night = one transaction, checked before the commit; a rerun replaces only what is not sent

Date and session: 1 Dec (Thomas's drills: 300 late orders, 30-hour-old scores). Written by: Miguel Negron.

**The decision.** The night writes every gesture in one transaction and runs the five guardrails before the
commit: a breach rolls the night back, and nothing is sent. The primary key (customer, week) is the rule
"never two gestures in a week", enforced by the database itself. Rerunning a night replaces only its unsent
apologies, and its retention block (coupons and held-out) only while no coupon of the week is out. The send
side, the crash between send and record, is D6.

**The options we dropped.** Guardrails checked by a report the next morning: the money is already promised.
Checking in the code only: a bug in the code is exactly what a guardrail must catch, so the database checks
the week as it is about to be committed. Deleting and rewriting the whole night on a rerun: we did that first,
and a rerun after 17:30 deleted the 57 held-out customers, so the comparison group was gone. Found while
measuring, fixed before the commit.

**Our number.** An apology planted on an on-time order: the night raised "no apology without a late order (1)"
and wrote nothing. Five guardrails, 0 breaches in every drill. A rerun after sending keeps the 57 held-out rows.

**What breaks first.** A guardrail that fires stops the whole night, apologies included: the late customers
wait a day. The run's exit code and the missing night on the desk show it.

**With ten times more customers.** One transaction for about 2,800 rows is still small (0.1 s today). The
guardrail queries read one week: still small.

### D9 · In the cloud: a cloud-agnostic plan, Google Cloud first; everything sleeps except one small managed Postgres

Date and session: 3 Dec (S6 and S7: the cloud and its bill). Written by: Louise Caquelin.

**The decision.** The six boxes move as they are, from the same container images, onto generic bricks every
provider sells: container jobs started by a scheduler (`pipeline`), container services that scale to zero
(`desk`, `ingest`), one managed PostgreSQL (`db`), object storage through the S3 API (the lake). On Google Cloud:
Cloud Run jobs and services, Cloud Scheduler, Cloud SQL (the smallest shared-core size, `db-f1-micro`), Cloud
Storage, in `europe-west1`. Only the database stays on all month. Details and the bill: [CLOUD.md](CLOUD.md).

**The options we dropped.**
- **One rented machine running the compose file as it is** (lift-and-shift): the cheapest to set up, but we would
  patch, back up and restart it ourselves, and it bills every hour even at 3 a.m. with nobody ordering.
- **Kubernetes, a managed orchestrator or a provider's own data services** (GKE, managed Airflow, BigQuery,
  Pub/Sub): built for many teams and much more traffic than a 10-second nightly batch for 2,000 customers. Managed
  Airflow alone is about 230 EUR a month (S7), most of the 300 EUR budget, and each provider-specific service is a
  rewrite the day we leave.
- **A database that sleeps like the rest:** the courier's events arrive all day, so the database must answer all
  day.

**Our number.** At rest, our database used 43 MiB of memory; the night takes 10.2 s at most, the send 2.7 s
(this file, "The whole product"). That is why the smallest database and two short jobs a day are enough. On Google's
pricing pages (read 3 Dec 2026): **about 9.45 USD a month**, about 80 % of it the database (7.67 USD); the jobs and
services stay inside Cloud Run's free tier. About 3 % of the 300 EUR budget (CLOUD.md).

**What breaks first.** The always-on database, the one box that does not sleep: if it is down, every box stops
(ARCHITECTURE.md). `db-f1-micro` is not covered by the Cloud SQL SLA (pricing page, read 3 Dec
2026). Our promise tolerates an hour of downtime (the night must end before 06:00, the send runs at 17:30), as
long as the courier app retries. We would see it in the night job's failure alert. Second: a real push provider
does not refuse a second push with the same key as our stand-in does, so a crash between a push and its record
could ring a phone twice (CLOUD.md).

**With ten times more customers.** The same bricks. The jobs get more CPU and memory (`pipeline` is the first box
to slow down, OPERATIONS.md), the send goes out in waves (D4), and the database moves up one size if the night's
load slows down.

### D10 · Two public doors, each closed in its own way; everything else private

Date and session: 3 Dec (S6: one public front door, least privilege). Written by: Louise Caquelin.

**The decision.** In the cloud, only two boxes have an address on the internet. `desk` is closed by identity: the
provider checks the reader's account before the request reaches our container (IAP on Cloud Run), and only
marketing's and Margaux's accounts get in. `ingest` is open to the courier app only, which sends a shared secret
with each event. The database, the lake and the pipeline have no public address, and each box runs with its own
account and only the rights its job needs.

**The options we dropped.**
- **`desk` public with no login:** the page shows customers' names and what each one got: anyone with the URL
  could read them. A store with a public door is a leak waiting to happen (S6).
- **`desk` reachable only through a VPN:** invisible from the internet, but a VPN to set up, pay for every hour and
  keep running, for a page read once a day by a few people; and if the VPN is down, nobody sees the week.
- **`ingest` behind a provider login:** the courier app is a partner's system, not a person with a Google account.
  A shared secret is what it can send.

**Our number.** None measured: we deploy nothing. On the laptop the same split already holds: one published port
(`desk`, on `127.0.0.1`), every other box reached by name only (ARCHITECTURE.md).

**What breaks first.** A leaked shared secret: anyone could fake late deliveries and trigger apologies (within the
800 EUR cap of D1). We would see a jump of late orders on the desk. The secret lives in Secret Manager only, so
changing it takes a minute and no redeploy by hand. For `desk`, the risk left is a stolen marketing account.
`ingest` does not check a secret yet: one header check to add before the contract check (CLOUD.md).

**With ten times more customers.** The same two doors. More readers of the desk means more accounts in the access
list, not another design. If the desk ever let someone change something (the budget, the split), we would
reconsider the VPN.
