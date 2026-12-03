"""Step 6 of the night (02:10): our product. One weekly budget, two gestures (PLAN.md, DECISIONS.md D1 to D5).

    python gestures.py --today 2026-11-06    the night of Fri 6 Nov: it closes the week Fri 30 Oct to Thu 5 Nov

The Popote week runs Friday to Thursday: its last night (Friday, 02:10) decides the coupons, sent Friday
at 17:30, before the weekend's orders. Every night:
  1. APOLOGIES. Every late order (more than 10 min) of the week whose customer has no gesture yet this
     week (worst order per customer), ranked by delay x churn risk, sized by the rule (D3), within what
     is left of the weekly apology cap (D1). Above the cap, or when no voucher is due: a 0 EUR message.
  2. RETENTION, on the night that closes the week only (the night of Friday). What the week's apologies left
     of the budget goes to customers with churn risk >= 0.5 and no gesture this week, ranked by risk x
     value (their spend over the last 365 days). One in five of them is HELD OUT (D2), drawn BEFORE the
     ranking from a hash of their key, so a rerun draws the same customers: the comparison group.
  STALE SCORES (older than 24 h, D5): no retention coupon on a stale score (an alert); apologies are
  sized by the delay only (a late order is a fact, not a prediction).

Everything is written in ONE transaction and checked before the commit (the guardrails below): a breach
rolls the whole night back, and nothing is sent. Rerunning a night replaces its own unsent rows only:
idempotent, like load.py replacing a day's folder. A missed night is caught up by the next one (it takes
every late order of the week that has no gesture yet).
"""
import argparse
import hashlib
import os
import time
from collections import Counter
from datetime import timedelta

from db import WORLD_TODAY, connect, day


def env(name, default):
    return type(default)(os.environ.get(name, default))


BUDGET = env("WEEKLY_BUDGET_EUR", 2000.0)
APOLOGY_CAP = env("APOLOGY_CAP_EUR", 800.0)          # D1: 40 % of the week
COUPON_EUR = env("COUPON_EUR", 8.0)
FREE_DELIVERY_EUR = env("FREE_DELIVERY_EUR", 3.90)
MIN_RISK = env("RETENTION_MIN_RISK", 0.5)
APOLOGY_RISK = env("APOLOGY_RISK_THRESHOLD", 0.5)   # D3: "at risk" for the size of an apology
HELD_OUT_SHARE = env("HELD_OUT_SHARE", 0.20)         # D2
MAX_SCORE_AGE_H = env("MAX_SCORE_AGE_HOURS", 24.0)   # D5
LATE_MIN = 10                                        # D3: late = more than 10 min after the promise
LEVELS = [("message", 0.0), ("free_delivery", FREE_DELIVERY_EUR), ("voucher_5", 5.0), ("voucher_10", 10.0)]


class GuardrailBroken(Exception):
    pass


def week_of(today):
    """The night of `today` handles yesterday. Returns the week (Friday, Thursday) that holds yesterday."""
    yesterday = today - timedelta(days=1)
    end = yesterday + timedelta(days=(3 - yesterday.weekday()) % 7)   # 3 = Thursday
    return end - timedelta(days=6), end


def apology_level(delay, risk, prior_late):
    """D3. 0 message, 1 free delivery, 2 voucher 5 EUR, 3 voucher 10 EUR. risk None = stale score (D5).
    "At risk" means a churn score of APOLOGY_RISK_THRESHOLD or more (0.5 by default)."""
    if delay <= LATE_MIN:
        return 0
    if risk is None:                       # delay only: as if nobody were at risk
        level = 0 if delay <= 20 else 2
    elif delay <= 20:
        level = 1 if risk >= APOLOGY_RISK else 0
    else:
        level = 3 if risk >= APOLOGY_RISK else 2
    return min(level + 1, 3) if prior_late else level   # a 2nd late order within 30 days: one level up


def held_out(key):
    """D2: the same customer and week always draw the same number, so a rerun holds out the same people."""
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) / 2 ** 32 < HELD_OUT_SHARE


def key_of(customer_id, week_end):
    return f"{customer_id}-w{week_end:%Y%m%d}"


def apology_priority(row):
    """Sort key for a row of LATE_SQL: the largest delay x churn risk first, then the customer id.

    A stale or missing score counts as a risk of 0.5, the same value the row's stored priority uses.
    """
    customer_id, _order_id, delay, _prior_late, score, _scored_at, fresh = row
    risk = score if fresh else 0.5
    return -(delay * risk), customer_id


LATE_SQL = """
WITH late AS (
    SELECT o.order_id, o.customer_id, o.placed_at, d.delivered_min - d.promised_min AS delay
    FROM orders o JOIN deliveries d USING (order_id)
    WHERE o.placed_at >= %(start)s AND o.placed_at < %(today)s
      AND d.status = 'delivered' AND d.delivered_min - d.promised_min > %(late)s
)
SELECT DISTINCT ON (l.customer_id) l.customer_id, l.order_id, l.delay,
       EXISTS (SELECT 1 FROM orders o2 JOIN deliveries d2 USING (order_id)
               WHERE o2.customer_id = l.customer_id AND o2.order_id <> l.order_id
                 AND o2.placed_at >= l.placed_at - interval '30 days' AND o2.placed_at < l.placed_at
                 AND d2.delivered_min - d2.promised_min > %(late)s)                 AS prior_late,
       s.score, s.scored_at, s.scored_at > now() - (%(hours)s * interval '1 hour') AS fresh
FROM late l LEFT JOIN decisions s USING (customer_id)
WHERE NOT EXISTS (SELECT 1 FROM gestures g WHERE g.customer_id = l.customer_id AND g.week_end = %(end)s)
ORDER BY l.customer_id, l.delay DESC, l.order_id
"""

ELIGIBLE_SQL = """
SELECT s.customer_id, s.score, s.scored_at,
       coalesce((SELECT sum(o.total_eur) FROM orders o WHERE o.customer_id = s.customer_id
                 AND o.placed_at >= %(today)s::timestamp - interval '365 days'
                 AND o.placed_at < %(today)s), 0)::float8 AS value_eur
FROM decisions s
WHERE s.score >= %(min_risk)s AND s.scored_at > now() - (%(hours)s * interval '1 hour')
  AND NOT EXISTS (SELECT 1 FROM gestures g WHERE g.customer_id = s.customer_id AND g.week_end = %(end)s)
"""

INSERT_SQL = """
INSERT INTO gestures (week_end, customer_id, key, family, gesture, cost_eur, order_id, delay_min, score, scored_at,
                      value_eur, priority, decided_on, status, note)
VALUES (%(week_end)s, %(customer_id)s, %(key)s, %(family)s, %(gesture)s, %(cost_eur)s, %(order_id)s, %(delay_min)s,
        %(score)s, %(scored_at)s, %(value_eur)s, %(priority)s, %(decided_on)s, %(status)s, %(note)s)
"""

# The guardrails of PLAN.md, as queries on the week AFTER tonight's rows: each must return 0.
GUARDRAILS = [
    ("budget never exceeded",
     "SELECT count(*) FROM (SELECT 1 FROM gestures WHERE week_end = %(end)s HAVING sum(cost_eur) > %(budget)s) x"),
    ("apology cap never exceeded",
     "SELECT count(*) FROM (SELECT 1 FROM gestures WHERE week_end = %(end)s AND family = 'apology' "
     "HAVING sum(cost_eur) > %(cap)s) x"),
    ("no apology without a late order",
     "SELECT count(*) FROM gestures g JOIN deliveries d USING (order_id) WHERE g.week_end = %(end)s "
     "AND g.family = 'apology' AND (d.status <> 'delivered' OR d.delivered_min - d.promised_min <= %(late)s)"),
    # The score must have been fresh when the coupon was decided (decided_at), not when the check runs:
    # the desk runs these queries again later, and comparing with now() would flag every coupon after 24 h.
    ("no coupon on a stale or low score",
     "SELECT count(*) FROM gestures WHERE week_end = %(end)s AND gesture = 'coupon_8' AND decided_on = %(today)s "
     "AND (score < %(min_risk)s OR scored_at <= decided_at - (%(hours)s * interval '1 hour'))"),
    ("one gesture per customer per week",   # the primary key already refuses it: checked anyway, for the desk
     "SELECT count(*) FROM (SELECT customer_id FROM gestures WHERE week_end = %(end)s GROUP BY 1 "
     "HAVING count(*) > 1) x"),
]


def run(today=None, quiet=False):
    t0 = time.perf_counter()
    today = today or WORLD_TODAY
    start, end = week_of(today)
    closing = today - timedelta(days=1) == end
    p = {"start": start, "end": end, "today": today, "late": LATE_MIN, "hours": MAX_SCORE_AGE_H,
         "min_risk": MIN_RISK, "budget": BUDGET, "cap": APOLOGY_CAP}
    alerts, rows = [], []
    with connect() as conn, conn.cursor() as cur:   # ONE transaction: the whole night, or nothing
        # A rerun of this night replaces what this night decided and has not sent yet: its unsent apologies,
        # and its retention block (coupons AND held-out) only while none of the week's coupons has gone out.
        # Once one has, the block stays whole: deleting the held-out rows would lose the comparison group.
        cur.execute("DELETE FROM gestures WHERE decided_on = %(today)s AND family = 'apology' AND status = 'decided'", p)
        replaced = cur.rowcount
        cur.execute("DELETE FROM gestures WHERE decided_on = %(today)s AND family = 'retention' AND NOT EXISTS ("
                    "SELECT 1 FROM gestures s WHERE s.week_end = %(end)s AND s.family = 'retention' "
                    "AND s.status IN ('sent', 'skipped'))", p)
        replaced += cur.rowcount
        n_scores, n_fresh = cur.execute(
            "SELECT count(*), count(*) FILTER (WHERE scored_at > now() - (%(hours)s * interval '1 hour')) "
            "FROM decisions", p).fetchone()
        stale = n_fresh < n_scores or n_scores == 0
        if stale:
            alerts.append(f"STALE SCORES: {n_scores - n_fresh} of {n_scores} churn scores are older than "
                          f"{MAX_SCORE_AGE_H:g} h: no retention coupon on them, apologies sized by the delay only")

        # 1. apologies, within what is left of the cap (and of the budget, if coupons already went out)
        spent_before, kept_retention = (float(x) for x in cur.execute(
            "SELECT coalesce(sum(cost_eur) FILTER (WHERE family = 'apology'), 0), "
            "coalesce(sum(cost_eur) FILTER (WHERE family = 'retention'), 0) FROM gestures WHERE week_end = %(end)s",
            p).fetchone())
        limit = min(APOLOGY_CAP, BUDGET - kept_retention)
        late = cur.execute(LATE_SQL, p).fetchall()
        spent = spent_before
        ranked = sorted(late, key=apology_priority)
        capped = 0
        for cid, order_id, delay, prior_late, score, scored_at, fresh in ranked:
            risk = score if fresh else None
            gesture, cost = LEVELS[apology_level(delay, risk, prior_late)]
            note = "repeated delay: one level up" if prior_late else None
            if cost and spent + cost > limit:
                gesture, cost, note, capped = "message", 0.0, "apology cap reached: a 0 EUR message", capped + 1
            elif cost == 0:
                note = "no voucher due: a 0 EUR message"
            if risk is None:
                note = (note + "; " if note else "") + "stale score: sized by the delay only"
            spent += cost
            rows.append(dict(week_end=end, customer_id=cid, key=key_of(cid, end), family="apology", gesture=gesture,
                             cost_eur=cost,
                             order_id=order_id, delay_min=delay, score=risk, scored_at=scored_at if risk is not None
                             else None, value_eur=None, priority=delay * (risk if risk is not None else 0.5),
                             decided_on=today, status="decided", note=note))
        if capped:
            alerts.append(f"APOLOGY LIMIT REACHED ({limit:,.2f} EUR: the cap, or what the budget had left): "
                          f"{capped} late customer(s) got a 0 EUR message instead of a voucher")
        cur.executemany(INSERT_SQL, rows)

        # 2. retention, on the closing night, with what the week's apologies left
        retention_eur, n_coupons, n_held = 0.0, 0, 0
        already = cur.execute("SELECT count(*) FROM gestures WHERE week_end = %(end)s AND family = 'retention'",
                              p).fetchone()[0]
        if closing and already:
            alerts.append(f"retention already sent for the week ending {end}: not decided again")
        elif closing:
            left = BUDGET - spent
            eligible = cur.execute(ELIGIBLE_SQL, p).fetchall()
            if stale and not eligible:
                alerts.append("NO RETENTION TONIGHT: no fresh score to decide on")
            ret = []
            for cid, score, scored_at, value in sorted(eligible, key=lambda r: (-(r[1] * r[3]), r[0])):
                if retention_eur + COUPON_EUR > left:
                    break
                out = held_out(key_of(cid, end))
                if not out:
                    retention_eur += COUPON_EUR
                ret.append(dict(week_end=end, customer_id=cid, key=key_of(cid, end), family="retention",
                                gesture="held_out" if out else "coupon_8", cost_eur=0.0 if out else COUPON_EUR,
                                order_id=None, delay_min=None, score=score, scored_at=scored_at, value_eur=value,
                                priority=score * value, decided_on=today, status="held_out" if out else "decided",
                                note="held out: the comparison group (D2)" if out else None))
            n_held = sum(r["status"] == "held_out" for r in ret)
            n_coupons = len(ret) - n_held
            if eligible and len(ret) == len(eligible):
                alerts.append(f"budget not spent: only {len(eligible)} eligible customer(s), "
                              f"{left - retention_eur:,.2f} EUR left over")
            cur.executemany(INSERT_SQL, ret)

        # 3. the guardrails, before the commit
        broken = []
        for name, sql in GUARDRAILS:
            n = cur.execute(sql, p).fetchone()[0]
            if n:
                broken.append(f"{name} ({n})")
        if broken:
            raise GuardrailBroken("guardrail(s) broken, the night is rolled back: " + "; ".join(broken))

        late_left = len(late)
        week_ret = float(cur.execute("SELECT coalesce(sum(cost_eur), 0) FROM gestures WHERE week_end = %(end)s "
                                     "AND family = 'retention'", p).fetchone()[0])
        cur.execute(
            "INSERT INTO gesture_nights (decided_on, week_end, budget_eur, apology_cap, apology_eur, retention_eur, "
            "late_orders, closing_night, stale_scores, alerts) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (decided_on) DO UPDATE SET week_end = excluded.week_end, ran_at = now(), "
            "budget_eur = excluded.budget_eur, apology_cap = excluded.apology_cap, apology_eur = excluded.apology_eur, "
            "retention_eur = excluded.retention_eur, late_orders = excluded.late_orders, "
            "closing_night = excluded.closing_night, stale_scores = excluded.stale_scores, alerts = excluded.alerts",
            (today, end, BUDGET, APOLOGY_CAP, spent, week_ret, late_left, closing, stale, alerts))

    kinds = Counter(r["gesture"] for r in rows)
    summary = {"week": f"{start} to {end}", "closing_night": closing, "replaced": replaced,
               "late_customers": len(rows), "apologies": dict(kinds), "apology_eur": round(spent, 2),
               "coupons": n_coupons, "held_out": n_held, "retention_eur": round(week_ret, 2),
               "total_eur": round(spent + week_ret, 2), "alerts": alerts}
    if not quiet:
        print(f"gestures: the week {start} to {end}{' (closing night)' if closing else ''}"
              + (f", {replaced} unsent row(s) of this night replaced" if replaced else ""))
        print(f"gestures: {len(rows)} late customer(s): "
              + (", ".join(f"{n} {k}" for k, n in sorted(kinds.items())) or "none")
              + f"; apologies {spent:,.2f} EUR of the {APOLOGY_CAP:,.0f} EUR cap")
        if closing:
            print(f"gestures: retention tonight {retention_eur:,.2f} EUR: {n_coupons} coupon(s), {n_held} held out; "
                  f"week total {spent + week_ret:,.2f} EUR of {BUDGET:,.0f} EUR")
        for a in alerts:
            print(f"gestures: ALERT {a}")
        print(f"gestures: all {len(GUARDRAILS)} guardrails hold, committed in {time.perf_counter() - t0:.1f} s")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", type=day)
    run(ap.parse_args().today)
