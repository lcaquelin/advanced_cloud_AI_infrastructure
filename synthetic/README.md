# Synthetic data: one budget, two gestures (group 7)

The course world has no coupon data. This folder simulates it with an effect we **plant**, runs our rule on
it, and checks that our measurement (targeted vs held-out) finds the planted effect.

```
python generate.py                    8 normal weeks           -> data/
python generate.py --rainy-friday     + 300 late orders each Friday evening -> use --out data_rainy
python measure.py --check             guardrails, spend, uplift; then compares with truth.csv -> data/report.md
```

## Files

| File | What it is | Read by measure.py |
| --- | --- | --- |
| `customers.csv` | churn risk (the model's score) and value, per customer and week | yes |
| `deliveries.csv` | orders: promised vs delivered minutes | yes |
| `gestures.csv` | what our rule decided: apology, coupon, held-out; committed, redeemed, spent | yes |
| `outcomes.csv` | still ordering 30 days later | yes |
| `truth.csv` | the planted truth: real churn probability, planted uplift | **only with --check** |
| `assumptions.json` | every number below | yes |

## Our assumptions (all in `ASSUMPTIONS`, at the top of generate.py)

- **Customers:** 2,000 a week (like the course world). Churn risk ~ Beta(2, 3), mean 0.40. The true 30-day
  churn is the score + noise (sd 0.05): the model is good, not perfect. Value: lognormal, median 100 EUR.
- **Orders:** 60 % of customers order in a week; 12 % of orders are late, by 15 min on average.
  `--rainy-friday` adds 300 orders more than 10 min late on Friday evening.
- **A late order (> 10 min) adds 6 points of churn**, before any gesture.
- **Planted coupon effect:** 0 points for loyal customers (risk < 0.3), **10 points for at-risk customers
  (0.3 to 0.8)**, 2 points for those almost gone (> 0.8).
- **Planted apology effect:** 0 EUR message 1 point, free delivery 2, 5 EUR voucher 3, 10 EUR voucher 5.
- **Redemption:** 35 % of at-risk customers use the coupon, 60 % of loyal ones.
- **The rule (PLAN.md):** 2,000 EUR a week, apologies capped at 800 EUR (biggest delay x risk first; above
  the cap a 0 EUR message), then 8 EUR coupons to customers with risk >= 0.5, highest risk x value first.
  20 % of eligible customers are held out, drawn **before** the ranking, so they are compared with the
  customers we would have targeted. One gesture per customer per week (key = customer + week).

## What we find (seed 7)

| | Normal weeks | Rainy Fridays |
| --- | --- | --- |
| Apologies, per week | about 250 to 380 EUR | 800 EUR (the cap binds) |
| Retention, per week | about 1,600 to 1,740 EUR | 1,200 EUR (protected) |
| Planted coupon effect on targeted customers | 9.0 points | 8.8 points |
| Measured after 8 weeks | 11.2 points [+6.2, +16.2] | 7.9 points [+1.8, +13.9] |
| Week the interval first excludes 0 | 5 | 5 |

The planted effect is inside the measured interval in both runs, and every guardrail holds. The price: with
about 200 coupons and 50 held-out customers a week, **we need about 5 weeks of data, plus the 30-day horizon**,
before we can tell that the coupon works. That is the "you learn slowly" point.

## Known simplifications (challenge them)

- Each week draws a fresh population: no customer history across weeks, so "repeated delays" is a random flag.
- Nobody churns because of the coupon itself, and coupons have no effect beyond 30 days.
- The apology effect is planted but not measured: there is no held-out group on apologies (business choice).
- Costs are committed at face value; only redeemed coupons are spent.
