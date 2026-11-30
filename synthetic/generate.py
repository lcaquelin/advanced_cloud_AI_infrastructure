"""generate.py: a synthetic Popote, with an effect we PLANT, to test our measurement.

The course world has no coupon data: nobody knows who redeemed a coupon or who was still ordering 30 days
later. So we simulate it. Every assumption is in ASSUMPTIONS below (also written to data/assumptions.json):
change one, rerun, and see if measure.py still finds the truth.

    python generate.py                     8 normal weeks
    python generate.py --rainy-friday      the same, with 300 late orders on each Friday

Writes, in data/:
    customers.csv   what Popote knows: churn risk (the model's score), value
    deliveries.csv  this week's orders: promised vs actual minutes
    gestures.csv    what OUR RULE decided: apology, coupon, held-out, nothing (+ cost, redeemed)
    outcomes.csv    still ordering 30 days later? (what Popote observes a month later)
    truth.csv       the planted truth per customer: what measure.py must NOT read
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ASSUMPTIONS = {
    "seed": 7,
    "weeks": 8,
    "customers": 2000,                     # the course world has 2,000 profiles (lab 1)
    "churn_risk_beta": [2, 3],             # the model's score: Beta(2, 3), mean 0.40
    "model_noise_sd": 0.05,                # true 30-day churn = score + noise: the model is good, not perfect
    "value_eur_median": 100,               # future margin of a customer kept (slides: about 100 EUR)
    "value_eur_sigma": 0.5,                # lognormal spread: some customers are worth much more
    "order_prob_per_week": 0.6,            # share of customers who order in a given week
    "late_prob": 0.12,                     # share of orders late by more than 0 min (normal day)
    "rainy_friday_late_orders": 300,       # --rainy-friday: 300 extra orders, all more than 10 min late
    "delay_mean_min": 15,                  # minutes late, exponential, among late orders
    "prior_late_30d_prob": 0.15,           # a late customer already had a late order in the last 30 days
    # the rule (PLAN.md)
    "weekly_budget_eur": 2000,
    "apology_cap_eur": 800,                # 40 % of the week
    "coupon_eur": 8,
    "free_delivery_eur": 3.90,
    "retention_min_risk": 0.5,
    "held_out_share": 0.20,                # retention only: 1 in 5 eligible customers gets nothing
    # the PLANTED effects: what measure.py must find (in points of 30-day churn)
    "coupon_uplift_by_risk": [             # [min risk, max risk, churn points removed by a coupon]
        [0.0, 0.3, 0.00],                  # loyal: would stay anyway, the coupon changes nothing
        [0.3, 0.8, 0.10],                  # at risk: the coupon keeps 10 in 100 of them
        [0.8, 1.01, 0.02],                 # almost gone: the coupon barely helps
    ],
    "apology_uplift": {"message": 0.01, "free_delivery": 0.02, "voucher_5": 0.03, "voucher_10": 0.05},
    "late_harm": 0.06,                     # a late order (> 10 min) adds 6 points of churn, before any gesture
    "redemption_prob": {"loyal": 0.60, "at_risk": 0.35},   # loyal customers use coupons MORE (the guardrail)
}
A = ASSUMPTIONS


def customers(rng, week):
    n = A["customers"]
    risk = rng.beta(*A["churn_risk_beta"], n)
    value = rng.lognormal(np.log(A["value_eur_median"]), A["value_eur_sigma"], n)
    true_p = np.clip(risk + rng.normal(0, A["model_noise_sd"], n), 0.01, 0.99)
    return pd.DataFrame({"week": week, "customer_id": [f"C-{i:04d}" for i in range(n)],
                         "churn_risk": risk.round(3), "value_eur": value.round(2), "true_churn_p": true_p})


def deliveries(rng, cust, week, rainy_friday):
    ordered = cust[rng.random(len(cust)) < A["order_prob_per_week"]]
    day = rng.integers(0, 7, len(ordered))                       # 0 Monday ... 4 Friday
    late = rng.random(len(ordered)) < A["late_prob"]
    delay = np.where(late, rng.exponential(A["delay_mean_min"], len(ordered)), 0).round()
    promised = rng.integers(25, 41, len(ordered))
    df = pd.DataFrame({"customer_id": ordered["customer_id"].values, "day": day, "promised_min": promised,
                       "delivered_min": promised + delay,
                       "prior_late_30d": late & (rng.random(len(ordered)) < A["prior_late_30d_prob"])})
    if rainy_friday:   # the drill: 300 late orders (> 10 min) in one Friday evening
        n = A["rainy_friday_late_orders"]
        who = rng.choice(cust["customer_id"].values, n, replace=False)
        p = rng.integers(25, 41, n)
        df = pd.concat([df, pd.DataFrame({"customer_id": who, "day": 4, "promised_min": p,
                                          "delivered_min": p + 11 + rng.exponential(A["delay_mean_min"], n).round(),
                                          "prior_late_30d": rng.random(n) < A["prior_late_30d_prob"]})])
    df.insert(0, "order_id", [f"O-{week}{i:05d}" for i in range(len(df))])
    df.insert(0, "week", week)
    return df


def apology_level(delay, risk, prior_late):
    """PLAN.md rule. Levels: 0 nothing, 1 free delivery, 2 voucher 5, 3 voucher 10."""
    if delay <= 10:
        return 0
    if delay <= 20:
        level = 1 if risk >= 0.5 else 0
    else:
        level = 3 if risk >= 0.5 else 2
    return min(level + 1, 3) if prior_late and level else (1 if prior_late else level)


LEVELS = {0: ("none", 0.0), 1: ("free_delivery", A["free_delivery_eur"]), 2: ("voucher_5", 5.0), 3: ("voucher_10", 10.0)}


def decide(rng, cust, deliv, week):
    """The nightly rule: apologies within the cap (biggest harm first), then retention within what is left.
    One gesture per customer per week; the key (customer + week) makes a retried send harmless."""
    c = cust.set_index("customer_id")
    late = deliv.assign(delay=deliv.delivered_min - deliv.promised_min)
    late = late[late.delay > 10].copy()
    late["churn_risk"] = c.loc[late.customer_id, "churn_risk"].values
    late = late.sort_values("delay", ascending=False).drop_duplicates("customer_id")   # worst order per customer
    late["priority"] = late.delay * late.churn_risk
    rows, spent_apology = [], 0.0
    for r in late.sort_values("priority", ascending=False).itertuples():
        kind, cost = LEVELS[apology_level(r.delay, r.churn_risk, r.prior_late_30d)]
        if kind == "none" or spent_apology + cost > A["apology_cap_eur"]:
            kind, cost = "message", 0.0           # the cap is reached (or no voucher due): a 0 EUR apology
        spent_apology += cost
        rows.append((r.customer_id, "apology", kind, cost, int(r.delay)))
    done = {x[0] for x in rows}

    # retention: what is left of the week; held-out drawn at random BEFORE ranking (fair comparison)
    left = A["weekly_budget_eur"] - spent_apology
    elig = cust[(cust.churn_risk >= A["retention_min_risk"]) & ~cust.customer_id.isin(done)].copy()
    elig["held_out"] = rng.random(len(elig)) < A["held_out_share"]
    elig["expected_value"] = elig.churn_risk * elig.value_eur
    spent_ret = 0.0
    for r in elig.sort_values("expected_value", ascending=False).itertuples():
        if spent_ret + A["coupon_eur"] > left:
            break
        if r.held_out:                            # would have been targeted: the control group
            rows.append((r.customer_id, "retention", "held_out", 0.0, 0))
        else:
            spent_ret += A["coupon_eur"]
            rows.append((r.customer_id, "retention", "coupon_8", A["coupon_eur"], 0))
    g = pd.DataFrame(rows, columns=["customer_id", "family", "gesture", "committed_eur", "delay_min"])
    g.insert(0, "week", week)
    g["key"] = g.customer_id + "-w" + str(week)
    return g


def outcomes(rng, cust, deliv, gest):
    c = cust.set_index("customer_id").copy()
    p = c.true_churn_p.copy()
    late_ids = deliv.loc[deliv.delivered_min - deliv.promised_min > 10, "customer_id"].unique()
    p.loc[late_ids] += A["late_harm"]
    planted = pd.Series(0.0, index=c.index)
    g = gest.set_index("customer_id")
    for cid, row in g.iterrows():
        if row.gesture == "coupon_8":
            for lo, hi, up in A["coupon_uplift_by_risk"]:
                if lo <= c.at[cid, "churn_risk"] < hi:
                    planted[cid] = up
        elif row.family == "apology":
            planted[cid] = A["apology_uplift"][row.gesture]
    p = (p - planted).clip(0.01, 0.99)
    churned = rng.random(len(p)) < p.values
    redeem_p = np.where(c.churn_risk < 0.3, A["redemption_prob"]["loyal"], A["redemption_prob"]["at_risk"])
    redeemed = pd.Series(rng.random(len(c)) < redeem_p, index=c.index)
    gest = gest.copy()
    gest["redeemed"] = (gest.committed_eur > 0) & redeemed.loc[gest.customer_id].values
    gest["spent_eur"] = np.where(gest.redeemed, gest.committed_eur, 0.0)
    out = pd.DataFrame({"week": cust.week.iloc[0], "customer_id": c.index, "ordering_after_30d": ~churned})
    truth = pd.DataFrame({"week": cust.week.iloc[0], "customer_id": c.index,
                          "true_churn_p_before": c.true_churn_p.round(3).values,
                          "planted_uplift": planted.values})
    return gest, out, truth


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rainy-friday", action="store_true", help="300 late orders on each Friday")
    ap.add_argument("--out", default="data")
    a = ap.parse_args()
    rng = np.random.default_rng(A["seed"])
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    tables = {k: [] for k in ("customers", "deliveries", "gestures", "outcomes", "truth")}
    for week in range(1, A["weeks"] + 1):
        cust = customers(rng, week)
        deliv = deliveries(rng, cust, week, a.rainy_friday)
        gest = decide(rng, cust, deliv, week)
        gest, outc, truth = outcomes(rng, cust, deliv, gest)
        tables["customers"].append(cust.drop(columns="true_churn_p"))
        tables["deliveries"].append(deliv)
        tables["gestures"].append(gest)
        tables["outcomes"].append(outc)
        tables["truth"].append(truth)
    for name, parts in tables.items():
        pd.concat(parts).to_csv(out / f"{name}.csv", index=False)
    (out / "assumptions.json").write_text(json.dumps({**A, "rainy_friday": a.rainy_friday}, indent=2))
    g = pd.concat(tables["gestures"])
    print(f"{A['weeks']} weeks, {A['customers']} customers a week{' (rainy Fridays)' if a.rainy_friday else ''}: "
          f"{len(pd.concat(tables['deliveries']))} orders, {len(g)} gestures -> {out}/")


if __name__ == "__main__":
    main()
