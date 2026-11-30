# Synthetic run (rainy Fridays): what we measure

## Guardrails and spend, per week

| Week | Late orders (>10 min) | Apologies committed | Retention committed | Total | 0 EUR messages | Coupons sent | Double gestures | Gestures on non-late orders |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 377 | 797 EUR | 1,200 EUR | 1,997 EUR | 284 | 150 | 0 | 0 |
| 2 | 353 | 796 EUR | 1,200 EUR | 1,996 EUR | 254 | 150 | 0 | 0 |
| 3 | 348 | 797 EUR | 1,200 EUR | 1,997 EUR | 250 | 150 | 0 | 0 |
| 4 | 364 | 798 EUR | 1,200 EUR | 1,998 EUR | 267 | 150 | 0 | 0 |
| 5 | 356 | 797 EUR | 1,200 EUR | 1,997 EUR | 260 | 150 | 0 | 0 |
| 6 | 360 | 798 EUR | 1,200 EUR | 1,998 EUR | 265 | 150 | 0 | 0 |
| 7 | 364 | 798 EUR | 1,200 EUR | 1,998 EUR | 266 | 150 | 0 | 0 |
| 8 | 357 | 797 EUR | 1,200 EUR | 1,997 EUR | 259 | 150 | 0 | 0 |

Guardrails (cap 800 EUR, budget 2000 EUR, no double, no apology without a late order): **all respected**.

## Retention coupons: held-out vs targeted, cumulative

| Up to week | Targeted | Held-out | Churn held-out | Churn targeted | Uplift | 95 % interval |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 150 | 33 | 66.7% | 55.3% | +11.3 pts | [-6.6, +29.3] |
| 2 | 300 | 75 | 61.3% | 57.7% | +3.7 pts | [-8.7, +16.0] |
| 3 | 450 | 103 | 59.2% | 56.0% | +3.2 pts | [-7.3, +13.8] |
| 4 | 600 | 161 | 62.7% | 54.5% | +8.2 pts | [-0.2, +16.7] |
| 5 | 750 | 197 | 64.0% | 55.1% | +8.9 pts | [+1.3, +16.5] |
| 6 | 900 | 236 | 64.4% | 56.0% | +8.4 pts | [+1.5, +15.3] |
| 7 | 1050 | 270 | 64.4% | 56.4% | +8.1 pts | [+1.6, +14.5] |
| 8 | 1200 | 303 | 64.4% | 56.5% | +7.9 pts | [+1.8, +13.9] |

After 8 weeks: the coupon keeps about **7.9 customers in 100** (interval +1.8 to +13.9). The interval first excludes 0 at **week 5**: that is how long we wait to know.

Value line (retention): about 94 customers kept x 100 EUR - 3,400 EUR of coupons redeemed = **6,028 EUR**. Wrong by half: 1,314 EUR.

Coupons redeemed: 35% of those sent (0% among low-risk customers, who would mostly stay anyway).

## Check against the planted truth (truth.csv)

Planted: on the customers we targeted, a coupon removes on average **8.8 points** of churn. Measured: 7.9 points, interval [+1.8, +13.9]. **Found: the planted effect is inside the interval.**
