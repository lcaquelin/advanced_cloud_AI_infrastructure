"""Step 5 of the night (02:05): turn each score into an action, one row per customer in `decisions`.

    python decide.py --today 2026-11-07    reads lake/scores/date=2026-11-07/, writes the decisions table

The rule (a rule on the model's score, written here and nowhere else):
    score above 0.7      coupon_20            (very likely to leave: a 20% coupon)
    0.5 to 0.7           priority_delivery    (at risk: first in the courier queue)
    below 0.5            none
The table is a CONTRACT: customer_id, score, action, scored_at, model_version. Every strategy reads
it; scored_at lets a strategy refuse a stale score, model_version says which model decided.
"""
import argparse
import time
from collections import Counter

import lake
from db import WORLD_TODAY, connect, day

COUPON_ABOVE, PRIORITY_ABOVE = 0.7, 0.5


def action(score):
    if score > COUPON_ABOVE:
        return "coupon_20"
    if score >= PRIORITY_ABOVE:
        return "priority_delivery"
    return "none"


def run(today=None):
    start = time.perf_counter()
    today = today or WORLD_TODAY
    scores = lake.read_day(lake.bucket(), "scores", str(today)).to_pylist()
    if not scores:
        raise RuntimeError(f"no scores for {today}: run score.py --today {today} first")
    rows = [(s["customer_id"], s["score"], action(s["score"]), s["scored_at"], s["model_version"]) for s in scores]
    with connect() as conn:
        with conn.cursor() as cur:   # one transaction: every customer's decision changes at once, or none
            cur.executemany(
                "INSERT INTO decisions (customer_id, score, action, scored_at, model_version) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (customer_id) DO UPDATE SET score = excluded.score, "
                "action = excluded.action, scored_at = excluded.scored_at, model_version = excluded.model_version",
                rows)
    counts = Counter(r[2] for r in rows)
    print(f"decide: {len(rows):,} decisions written in {time.perf_counter() - start:.1f} s: "
          + ", ".join(f"{counts[a]} {a}" for a in ("coupon_20", "priority_delivery", "none")))
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", type=day)
    run(ap.parse_args().today)
