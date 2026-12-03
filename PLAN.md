# Business case: one budget, two gestures

Group 7   Members: Carla Chaume, Miguel Negrón, Saumya Joshi, Louise Caquelin

One page, short lines. Kept at the root of the repository until the oral (Fri 4 Dec). Updated after Thomas's
feedback (30 Nov): apology cap, held-out group on retention only, simulated redemptions.

## The idea and its twist

- **Modules:** card D (the late-delivery apology) + card C (the coupon budget optimiser).
- **The idea:** one weekly budget for two gestures. Customers delivered late get an apology sized to the delay
  and their churn risk; what is left goes to at-risk customers worth winning back, the most valuable first.
- **Our twist:** support (apologies) and marketing (retention) share **one** budget and **one** rule: one
  decision per customer per week, never two gestures, never over budget. Like a contact policy: one central
  rule decides which message wins when two compete.
- **Our target:** Level 1, the nightly batch finished and measured. Level 2 (real-time apologies) is the next
  step, argued in DECISIONS.md.

## The pain (step 1)

- **Whose problem:** marketing and support, and Popote's margin. Illustrative: 2,000 € a week of coupons sent
  to everyone or at random; many go to loyal customers who would order anyway, or to customers already gone.
  Late deliveries are compensated only when the customer complains, the same for everyone.
- **What it costs:** each customer lost is about 100 € of future margin; each wasted coupon is 8 €.
- **The decision that changes:** who gets a gesture this week, which one, and how much. Who decides: the
  nightly pipeline; the budget split is set by Margaux every week.

## The rules (thresholds to adjust, recorded in DECISIONS.md)

- **The split:** apologies are capped at 40 % of the week (800 €); 1,200 € stay reserved for retention.
  Margaux sets the split weekly. An unused apology budget goes back to retention at the end of the week.
- **Late** = delivered more than 10 min after the promised time. Under 10 min: nothing.
- **10 to 20 min late:** free delivery on the next order, only if churn risk ≥ 0.5.
- **More than 20 min late:** 5 € voucher, 10 € if churn risk ≥ 0.5.
- **Repeated delays:** a 2nd late order within 30 days moves the customer up one level.
- **When the cap is reached** (a rainy Friday with 300 late orders): the biggest delays on the riskiest
  customers are served first; the others get a personal apology message, at 0 €. Retention keeps its 1,200 €.
- **Then retention:** the 1,200 € go to at-risk customers, the most valuable first.
- **Always:** one gesture per customer per week; the decision is written before it is sent, with a key
  (customer + week), so a retried send never sends two.
- **When:** scored at night, sent at 17:30, before the dinner orders. Just before sending, skip anyone who
  ordered since the score was computed (the stale profile, session 1).
- **Stale scores:** if the churn scores are older than 24 h, no retention coupons that night (alert);
  apologies still go out, sized by the delay only.

## The KPIs (step 2)

- **Business metric:** customers still ordering 30 days later, per 1,000 € of retention coupons, targeted vs a
  held-out group. Target (illustrative): 1.5× better than coupons sent at random.
- **Value line:** customers kept × 100 € − gestures used × their cost. Wrong by half: if only half as many
  customers are kept, does it still pay?
- **Guardrails:** weekly budget never exceeded; apology cap never exceeded; 0 customers with two gestures in a
  week; 0 gestures for orders that were not late; no retention decision on a score older than 24 h.
- **The held-out group applies to retention coupons only.** Business hypothesis, Margaux's answer: "we never
  ignore a customer we let down." For apologies we compare gesture sizes instead (5 € vs 10 €).
- **The data:** coupon redemptions do not exist in the course world. We simulate them with an effect we choose
  and write down (illustrative: a coupon lowers 30-day churn from 40 % to 30 % for at-risk customers, no effect
  on loyal ones), and show that our held-out comparison finds it. The synthetic data and its assumptions are
  sent to Thomas before the oral.
- **What we cannot measure at Level 1:** same-evening vs next-day apologies. Every apology goes out the next
  day, so there is nothing to compare; argued in DECISIONS.md, measured only with Level 2.

## The bricks we use (step 5)

| Brick (and its session) | Why we need it |
| --- | --- |
| churn model (S1) | the churn risk of every customer, scored every night |
| database, ingest (S2) | delivery events: promised vs actual minutes, to spot late orders |
| pipeline, data tests (S2) | one more nightly step after `decide.py`: apologies within the cap, then retention |
| decisions table (S2) | one gesture per customer per week, with `scored_at` and a key (customer + week) |
| A/B + notify (S3) | the held-out group on retention; send the gesture at 17:30 |
| dashboard (S3) | weekly spend (apologies vs retention), gestures sent, customers kept: targeted vs held-out |
| queue, outbox (S4) | Level 2 only: real-time apologies through a worker, with an idempotency key |

**First choice (DECISIONS.md):** everything is decided in the nightly batch and sent at 17:30. The apology
arrives the next day, not at delivery; in exchange, no new real-time service.

## Who owns what

| Member | Part owned |
| --- | --- |
| Miguel Negron | `packaged_app/` |
| Carla Chaume | `docs/BUSINESS.md` (and this PLAN.md) |
| Louise Caquelin | `docs/ARCHITECTURE.md` and `docs/CLOUD.md` |
| Saumya Joshi | `docs/OPERATIONS.md` |

---

## Session log (three lines after each session)

| Session | Worth bringing in | To watch out for | What we change |
| --- | --- | --- | --- |
| S3 | the held-out group gives us the A/B test | a held-out group on apologies is a business choice | held-out on retention only |
| S4 | queue, outbox, idempotency key | a crash between send and record | decision written before send, with a key |
| S5 | the chatbot can grant a gesture as a tool | the bot giving more than the rule | Level 3 only, capped per customer and per day |
| S6 | the cloud bill: managed services that scale to zero, one public door, one account per box | a churn model that ages without anyone noticing; a machine left on all weekend; a store with a public door | plan the cloud box by box: all sleeps but the database, with max instances and a budget alert; retrain on a schedule |
| S7 | clocks are not dependencies: one DAG, an atomic write, a freshness check; containers, Postgres and Parquet lower lock-in | the worst failures look green; a lift-and-shift with no bill; files and talk that disagree | a cloud-agnostic plan with a provider section; the readiness checklist answered for every box; figures re-measured before sending |
