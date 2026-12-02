# Business case

Owner: Carla Chaume

Steps 1 and 2 of the method. Margaux's first two questions: whose problem is it, and what does it cost us
today? What does our product change, and how will we know?

## The pain

- **Who has it:** marketing and support, each with its own gesture, and Popote's margin.
  - Marketing sends retention coupons to everyone or at random. Many go to loyal customers who would order
    anyway, or to customers already gone.
  - Support compensates a late delivery only when the customer complains, the same for everyone.
  - The two teams don't see each other: the same customer can get a coupon from both in one week, or nothing
    from either.
- **What it costs Popote:**
  - Each customer who stops ordering is about **100 EUR of future margin** (course, session 2).
  - About **15 customers in 100** stop ordering each month (course, session 2, illustrative).
  - Each coupon redeemed costs **8 EUR** (course, session 2), and the budget is **2,000 EUR a week** (card C).
  - A coupon used by a customer who would have stayed is 8 EUR lost; a late customer who gets nothing is more
    likely to leave (assumed: +6 points of 30-day churn, see Assumptions).

## The decision our product changes

- **The decision:** who gets a gesture this week, which one, and how much: an apology after a late order, or a
  retention coupon. One decision per customer per week.
- **Who makes it, how often:** the nightly pipeline decides every night (`gestures.py`); the gestures are sent at
  17:30, before the dinner orders (`send.py`). Margaux sets the split of the budget every week: 800 EUR at most for
  apologies, 1,200 EUR protected for retention.
- **Today, without our product (the baseline):** coupons at random within the budget; apologies by hand, only on
  complaint; no shared rule between the two teams.

## How we'll know it works

| | What | Today | Target |
| --- | --- | --- | --- |
| Business metric | Customers still ordering 30 days later, per 1,000 EUR of retention coupons, targeted vs held-out | coupons at random | 1.5× better than random (illustrative) |
| Guardrail | Coupons used by customers who would have stayed (low churn risk) | not measured | as few as possible: we only target churn risk ≥ 0.5 |
| Guardrail | Weekly budget and apology cap | no cap | never above 2,000 EUR, apologies never above 800 EUR |
| Guardrail | Customers with two gestures in a week; gestures on orders that were not late | possible | 0 and 0 |
| Guardrail | Retention decisions made on a churn score older than 24 h | possible | 0 |

- **How we prove it:** a held-out group. 20 % of the customers eligible for a retention coupon are drawn at
  random, before the ranking, and get nothing. After 30 days we compare their churn with the targeted
  customers'.
- **Only on retention.** Business hypothesis, Margaux's answer: "we never ignore a customer we let down", so every
  late customer gets an apology. To learn about apologies, we compare two sizes (5 EUR vs 10 EUR) instead.
- **We learn slowly.** On our synthetic data, with about 200 coupons and 50 held-out customers a week, the
  measurement is sure only after **5 weeks**, plus the 30-day horizon (DECISIONS.md, Module 2).

## The value line

- **In words:** customers kept by a retention coupon × 100 EUR, minus coupons redeemed × 8 EUR, minus apologies
  paid.
- **On our synthetic data (8 weeks, retention only; apologies are a cost we accept for late customers):** about
  189 customers kept × 100 EUR − 4,784 EUR of coupons redeemed =
  **+14,085 EUR** on normal weeks; **+6,028 EUR** with 300 late orders every Friday (the cap holds, retention keeps
  its 1,200 EUR).
- **Our assumptions, each with its source:**

| Assumption | Value | Source |
| --- | --- | --- |
| Weekly budget | 2,000 EUR | course, card C |
| Cost of a coupon | 8 EUR | course, session 2 (the win-back engine) |
| Future margin of a customer kept | 100 EUR | course, session 2 |
| Apology spend on a normal week | 96.70 EUR | **measured** on `packaged_app/`, course data (Miguel) |
| Apology spend on a normal week | 256 to 379 EUR | **measured** on our synthetic data (`synthetic/`) |
| Apology cap | 800 EUR (40 %) | our choice, D1 in DECISIONS.md |
| Effect of a coupon on at-risk customers | −10 points of 30-day churn | **assumed** and planted in `synthetic/`: no coupon data in the course world |
| Customers who redeem a coupon | 35 % at risk, 60 % loyal | **assumed** (`synthetic/assumptions.json`) |
| A late order (> 10 min) | +6 points of 30-day churn | **assumed** (`synthetic/assumptions.json`) |

- **Wrong by half:** the assumption we are least sure of is the coupon effect. If a coupon keeps half as many
  customers, the value line falls from +14,085 EUR to **+4,650 EUR** over 8 weeks: it still pays on normal weeks. On
  rainy weeks it falls from +6,028 EUR to +1,314 EUR: still positive, but thin. Before raising the budget, we must
  prove the effect on the held-out group.

## Risks

- **Personal data:** names, phones (push), order history and the churn score. They stay in Popote's database and
  the push provider; marketing sees the decision (gesture, amount), not the score. GDPR: a customer can opt out of
  pushes, and must then get nothing by push.
- **Fairness:**
  - Customers who are never late and have a low churn risk never get anything: that is the point, but loyal
    customers could feel forgotten.
  - A district with more late deliveries gets more apologies; on a rainy Friday, customers ranked below the cap
    get a 0 EUR message while others get a voucher.
  - Customers learn the rule ("40 min late = 10 EUR"): we watch gestures per customer over a month.
- **If the model is wrong:**
  - Churn score too high: a loyal customer gets a coupon (8 EUR wasted, the customer is happy).
  - Churn score too low: an at-risk customer gets nothing and may leave. Apologies depend on the delay first, so a
    late customer always gets at least a message.
  - Scores older than 24 h: no retention coupons that night; apologies still go out, sized by the delay only (D5).
