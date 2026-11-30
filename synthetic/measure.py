"""measure.py: what Popote would measure, from the observable tables only (never truth.csv).

    python measure.py              the guardrails, the spend, the uplift of retention coupons, week by week
    python measure.py --check      then opens truth.csv: did we find the effect we planted?

Writes data/report.md.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def uplift(df):
    """Churn of the held-out group minus churn of the targeted group, with a 95 % interval."""
    t = df[df.gesture == "coupon_8"]
    c = df[df.gesture == "held_out"]
    pt, pc = 1 - t.ordering_after_30d.mean(), 1 - c.ordering_after_30d.mean()
    se = np.sqrt(pt * (1 - pt) / len(t) + pc * (1 - pc) / len(c))
    est = pc - pt
    return len(t), len(c), pc, pt, est, est - 1.96 * se, est + 1.96 * se


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="compare with the planted truth")
    ap.add_argument("--data", default="data")
    a = ap.parse_args()
    d = Path(a.data)
    A = json.loads((d / "assumptions.json").read_text())
    gest = pd.read_csv(d / "gestures.csv")
    deliv = pd.read_csv(d / "deliveries.csv")
    outc = pd.read_csv(d / "outcomes.csv")
    lines = [f"# Synthetic run{' (rainy Fridays)' if A['rainy_friday'] else ''}: what we measure", ""]

    # 1. guardrails and spend, per week
    lines += ["## Guardrails and spend, per week", "",
              "| Week | Late orders (>10 min) | Apologies committed | Retention committed | Total | "
              "0 EUR messages | Coupons sent | Double gestures | Gestures on non-late orders |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    deliv["delay"] = deliv.delivered_min - deliv.promised_min
    ok = True
    for w, g in gest.groupby("week"):
        dl = deliv[deliv.week == w]
        late_ids = set(dl.loc[dl.delay > 10, "customer_id"])
        apo = g.loc[g.family == "apology", "committed_eur"].sum()
        ret = g.loc[g.family == "retention", "committed_eur"].sum()
        doubles = g.key.duplicated().sum()
        not_late = (~g.loc[g.family == "apology", "customer_id"].isin(late_ids)).sum()
        ok &= apo <= A["apology_cap_eur"] and apo + ret <= A["weekly_budget_eur"] and doubles == 0 and not_late == 0
        lines.append(f"| {w} | {len(late_ids)} | {apo:,.0f} EUR | {ret:,.0f} EUR | {apo + ret:,.0f} EUR | "
                     f"{(g.gesture == 'message').sum()} | {(g.gesture == 'coupon_8').sum()} | {doubles} | {not_late} |")
    lines += ["", f"Guardrails (cap {A['apology_cap_eur']} EUR, budget {A['weekly_budget_eur']} EUR, no double, "
              f"no apology without a late order): **{'all respected' if ok else 'BROKEN'}**.", ""]

    # 2. retention uplift, cumulative week by week
    ret = gest[gest.family == "retention"].merge(outc, on=["week", "customer_id"])
    lines += ["## Retention coupons: held-out vs targeted, cumulative", "",
              "| Up to week | Targeted | Held-out | Churn held-out | Churn targeted | Uplift | 95 % interval |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    first_sure = None
    for w in sorted(ret.week.unique()):
        nt, nc, pc, pt, est, lo, hi = uplift(ret[ret.week <= w])
        if lo > 0 and first_sure is None:
            first_sure = w
        lines.append(f"| {w} | {nt} | {nc} | {pc:.1%} | {pt:.1%} | {est * 100:+.1f} pts | "
                     f"[{lo * 100:+.1f}, {hi * 100:+.1f}] |")
    nt, nc, pc, pt, est, lo, hi = uplift(ret)
    kept = est * nt
    spent = gest.loc[gest.gesture == "coupon_8", "spent_eur"].sum()
    value = kept * A["value_eur_median"] - spent
    lines += ["",
              f"After {ret.week.max()} weeks: the coupon keeps about **{est * 100:.1f} customers in 100** "
              f"(interval {lo * 100:+.1f} to {hi * 100:+.1f}). "
              + (f"The interval first excludes 0 at **week {first_sure}**: that is how long we wait to know."
                 if first_sure else "The interval never excludes 0: we cannot conclude yet."),
              "",
              f"Value line (retention): about {kept:.0f} customers kept x {A['value_eur_median']} EUR "
              f"- {spent:,.0f} EUR of coupons redeemed = **{value:,.0f} EUR**. "
              f"Wrong by half: {kept / 2 * A['value_eur_median'] - spent:,.0f} EUR.", ""]

    # 3. the guardrail on wasted coupons: redeemed by customers who would have stayed
    cust = pd.read_csv(d / "customers.csv")
    cp = gest[gest.gesture == "coupon_8"].merge(cust, on=["week", "customer_id"])
    lines += [f"Coupons redeemed: {cp.redeemed.mean():.0%} of those sent "
              f"({cp.loc[cp.churn_risk < 0.3, 'redeemed'].mean() if (cp.churn_risk < 0.3).any() else 0:.0%} "
              f"among low-risk customers, who would mostly stay anyway).", ""]

    # 4. the planted truth
    if a.check:
        truth = pd.read_csv(d / "truth.csv")
        t = gest[gest.gesture == "coupon_8"].merge(truth, on=["week", "customer_id"])
        planted = t.planted_uplift.mean()
        found = lo <= planted <= hi
        lines += ["## Check against the planted truth (truth.csv)", "",
                  f"Planted: on the customers we targeted, a coupon removes on average **{planted * 100:.1f} "
                  f"points** of churn. Measured: {est * 100:.1f} points, interval [{lo * 100:+.1f}, {hi * 100:+.1f}]. "
                  f"**{'Found: the planted effect is inside the interval.' if found else 'NOT found.'}**", ""]
    report = "\n".join(lines)
    (d / "report.md").write_text(report)
    print(report)


if __name__ == "__main__":
    main()
