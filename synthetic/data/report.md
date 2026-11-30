# Synthetic run: what we measure

## Guardrails and spend, per week

| Week | Late orders (>10 min) | Apologies committed | Retention committed | Total | 0 EUR messages | Coupons sent | Double gestures | Gestures on non-late orders |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 86 | 379 EUR | 1,616 EUR | 1,995 EUR | 27 | 202 | 0 | 0 |
| 2 | 63 | 277 EUR | 1,720 EUR | 1,997 EUR | 20 | 215 | 0 | 0 |
| 3 | 66 | 280 EUR | 1,712 EUR | 1,992 EUR | 21 | 214 | 0 | 0 |
| 4 | 79 | 318 EUR | 1,680 EUR | 1,998 EUR | 25 | 210 | 0 | 0 |
| 5 | 84 | 356 EUR | 1,640 EUR | 1,996 EUR | 22 | 205 | 0 | 0 |
| 6 | 76 | 324 EUR | 1,672 EUR | 1,996 EUR | 23 | 209 | 0 | 0 |
| 7 | 61 | 256 EUR | 1,736 EUR | 1,992 EUR | 21 | 217 | 0 | 0 |
| 8 | 71 | 291 EUR | 1,704 EUR | 1,995 EUR | 21 | 213 | 0 | 0 |

Guardrails (cap 800 EUR, budget 2000 EUR, no double, no apology without a late order): **all respected**.

## Retention coupons: held-out vs targeted, cumulative

| Up to week | Targeted | Held-out | Churn held-out | Churn targeted | Uplift | 95 % interval |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 202 | 54 | 61.1% | 60.9% | +0.2 pts | [-14.4, +14.9] |
| 2 | 417 | 111 | 64.0% | 59.7% | +4.3 pts | [-5.8, +14.3] |
| 3 | 631 | 172 | 62.8% | 58.0% | +4.8 pts | [-3.4, +13.0] |
| 4 | 841 | 219 | 64.4% | 57.6% | +6.8 pts | [-0.3, +14.0] |
| 5 | 1046 | 263 | 65.8% | 58.4% | +7.4 pts | [+0.9, +13.8] |
| 6 | 1255 | 311 | 66.2% | 58.6% | +7.6 pts | [+1.7, +13.5] |
| 7 | 1472 | 357 | 66.4% | 58.1% | +8.3 pts | [+2.8, +13.8] |
| 8 | 1685 | 421 | 68.6% | 57.4% | +11.2 pts | [+6.2, +16.2] |

After 8 weeks: the coupon keeps about **11.2 customers in 100** (interval +6.2 to +16.2). The interval first excludes 0 at **week 5**: that is how long we wait to know.

Value line (retention): about 189 customers kept x 100 EUR - 4,784 EUR of coupons redeemed = **14,085 EUR**. Wrong by half: 4,650 EUR.

Coupons redeemed: 35% of those sent (0% among low-risk customers, who would mostly stay anyway).

## Check against the planted truth (truth.csv)

Planted: on the customers we targeted, a coupon removes on average **9.0 points** of churn. Measured: 11.2 points, interval [+6.2, +16.2]. **Found: the planted effect is inside the interval.**
