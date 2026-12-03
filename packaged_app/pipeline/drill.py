"""Thomas's three drills, on the running product. Run inside the pipeline box:

    docker compose exec pipeline python drill.py check          ALL of them, in order, each with what must hold:
                                                               PASS or FAIL per line, exit code 1 on a FAIL.
                                                               It starts and ends with a reset (about 30 s)

    docker compose exec pipeline python drill.py rainy-friday   300 orders delivered more than 10 min late on
                                                               Friday 30 Oct evening, through ingest (the
                                                               courier app's door), then the night again
    docker compose exec pipeline python drill.py stale          the churn scores become 30 hours old, then the
                                                               night again: no coupon on a stale score
    docker compose exec pipeline python send.py --crash-after 20   the crash between send and record (send.py)
    docker compose exec pipeline python drill.py reset          back to the plain week: drill orders deleted,
                                                               fresh scores, the week decided again (unsent)

The night replayed is Friday 6 Nov (the world's today): it closes the week Fri 30 Oct to Thu 5 Nov.
"""
import argparse
import json
import os
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

import decide
import gestures
import score
from db import connect

INGEST_URL = os.environ.get("INGEST_URL", "http://ingest:8030")
NIGHT = date(2026, 11, 6)      # the night that closes the week
WEEK_END = date(2026, 11, 5)   # Thursday
FRIDAY = date(2026, 10, 30)    # the rainy Friday, the first day of that week


def post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def rainy_friday(n=300, seed=7):
    """n orders placed between 18:00 and 21:59 on Friday, each delivered 11 to ~90 min late."""
    rng = random.Random(seed)
    t0 = time.perf_counter()
    with connect() as conn:
        customers = [r[0] for r in conn.execute("SELECT customer_id FROM customers ORDER BY customer_id")]
        already = conn.execute("SELECT count(*) FROM orders WHERE placed_by = 'drill'").fetchone()[0]
        if already:
            print(f"drill: {already} drill orders are already there (run `drill.py reset` first to start over)")
            return None
        who = rng.sample(customers, n)
        orders = []
        for cid in who:   # the checkout's way: one order and its delivery, status 'placed'
            at = datetime.combine(FRIDAY, datetime.min.time()) + timedelta(minutes=18 * 60 + rng.randrange(240))
            oid = conn.execute("SELECT 'O-' || lpad(nextval('order_number')::text, 6, '0')").fetchone()[0]
            conn.execute("INSERT INTO orders (order_id, customer_id, placed_at, total_eur, items, placed_by) "
                         "VALUES (%s, %s, %s, %s, %s, 'drill')", (oid, cid, at, round(rng.uniform(15, 80), 2),
                                                                   rng.randint(2, 12)))
            conn.execute("INSERT INTO deliveries (order_id, promised_min) VALUES (%s, 30)", (oid,))
            orders.append((oid, at))
    codes = {}
    for oid, at in orders:   # the courier app's way: one 'delivered' event per order, through ingest
        late = 11 + min(int(rng.expovariate(1 / 15)), 80)
        code = post(f"{INGEST_URL}/events", {"event_id": f"drill-{oid}", "type": "delivered", "order_id": oid,
                                             "at": (at + timedelta(minutes=30 + late)).isoformat(timespec="seconds"),
                                             "delivered_after_min": 30 + late})
        codes[code] = codes.get(code, 0) + 1
    print(f"drill: {n} orders on Friday {FRIDAY} evening, delivered late through ingest "
          f"(answers {dict(sorted(codes.items()))}) in {time.perf_counter() - t0:.1f} s; the night of {NIGHT} again:")
    return gestures.run(NIGHT)


def stale(hours=30):
    with connect() as conn:
        n = conn.execute("UPDATE decisions SET scored_at = now() - %s * interval '1 hour'", (hours,)).rowcount
    print(f"drill: the {n} churn scores are now {hours} hours old (last night's run 'failed'); the night of {NIGHT} again:")
    return gestures.run(NIGHT)


def reset():
    with connect() as conn:
        d = conn.execute("DELETE FROM orders WHERE placed_by = 'drill'").rowcount   # their deliveries cascade
        conn.execute("DELETE FROM events WHERE event_id LIKE 'drill-%'")
        conn.execute("DELETE FROM gestures WHERE week_end = %s", (WEEK_END,))
        conn.execute("DELETE FROM gesture_nights WHERE week_end = %s", (WEEK_END,))
    print(f"drill: reset: {d} drill order(s) deleted, the week ending {WEEK_END} forgotten (the push provider keeps "
          f"what it already sent: same keys, so nothing is sent twice). Scoring again, then the night of {NIGHT}:")
    score.run(NIGHT)    # fresh scores, from the features already in the lake
    decide.run(NIGHT)
    return gestures.run(NIGHT)


def provider_keys():
    with urllib.request.urlopen(f"{gestures_push_url()}/keys", timeout=5) as r:
        return set(json.loads(r.read()))


def provider_duplicates():
    with urllib.request.urlopen(f"{gestures_push_url()}/stats", timeout=5) as r:
        return json.loads(r.read())["duplicates_refused"]


def gestures_push_url():
    return os.environ.get("PUSH_URL", "http://push:8090")


def the_week():
    """What the database holds for the week, after a drill: the numbers each check reads."""
    p = {"end": WEEK_END, "budget": gestures.BUDGET, "cap": gestures.APOLOGY_CAP, "late": gestures.LATE_MIN,
         "min_risk": gestures.MIN_RISK, "hours": gestures.MAX_SCORE_AGE_H, "today": NIGHT, "start": FRIDAY}
    with connect() as c:
        apo, ret, coupons, held, answered, waiting = c.execute(
            "SELECT coalesce(sum(cost_eur) FILTER (WHERE family = 'apology'), 0)::float8, "
            "coalesce(sum(cost_eur) FILTER (WHERE family = 'retention'), 0)::float8, "
            "count(*) FILTER (WHERE gesture = 'coupon_8'), count(*) FILTER (WHERE gesture = 'held_out'), "
            "count(*) FILTER (WHERE family = 'apology'), count(*) FILTER (WHERE status = 'decided') "
            "FROM gestures WHERE week_end = %(end)s", p).fetchone()
        late = c.execute("SELECT count(DISTINCT o.customer_id) FROM orders o JOIN deliveries d USING (order_id) "
                         "WHERE o.placed_at >= %(start)s AND o.placed_at < %(today)s AND d.status = 'delivered' "
                         "AND d.delivered_min - d.promised_min > %(late)s", p).fetchone()[0]
        broken = sum(c.execute(sql, p).fetchone()[0] for _, sql in gestures.GUARDRAILS)
        sent = {r[0] for r in c.execute("SELECT key FROM gestures WHERE week_end = %(end)s AND status = 'sent'", p)}
    return dict(apo=apo, ret=ret, coupons=coupons, held=held, answered=answered, late=late, broken=broken,
                waiting=waiting, sent=sent)


def check():
    """Every drill in order, each with what must hold. The product's self-test: run it before a demo."""
    t0 = time.perf_counter()
    results = []

    def expect(name, ok, detail):
        results.append(bool(ok))
        print(f"\ncheck: {'PASS' if ok else 'FAIL'}  {name}: {detail}\n")

    B, CAP, COUPON = gestures.BUDGET, gestures.APOLOGY_CAP, gestures.COUPON_EUR
    reset()
    w = the_week()
    share = w["held"] / max(w["held"] + w["coupons"], 1)
    expect("normal week", w["broken"] == 0 and w["apo"] + w["ret"] <= B and w["apo"] <= CAP
           and w["answered"] == w["late"] and 0.10 <= share <= 0.30,
           f"{w['answered']} of {w['late']} late customers answered, apologies {w['apo']:.2f} EUR, retention "
           f"{w['ret']:.2f} EUR ({w['coupons']} coupons, {w['held']} held out = {share:.0%}), {w['broken']} breach")

    s = rainy_friday()
    w = the_week()
    expect("300 late orders in one evening", w["broken"] == 0 and CAP - 10 <= w["apo"] <= CAP
           and w["ret"] >= B - CAP - COUPON and w["answered"] == w["late"]
           and any("LIMIT REACHED" in a for a in (s or {}).get("alerts", [])),
           f"apologies {w['apo']:.2f} EUR (cap {CAP:.0f}), retention {w['ret']:.2f} EUR kept, {w['answered']} of "
           f"{w['late']} late customers answered, cap alert raised, {w['broken']} breach")

    before, dup0 = provider_keys(), provider_duplicates()
    crash = subprocess.run([sys.executable, "send.py", "--crash-after", "20"])
    again = subprocess.run([sys.executable, "send.py"])
    w = the_week()
    after, dups = provider_keys(), provider_duplicates() - dup0
    expected = len(w["sent"] & before) + 1   # keys already on the phones, plus the one pushed before the crash
    expect("crash between send and record", crash.returncode == 1 and again.returncode == 0 and w["waiting"] == 0
           and w["sent"] <= after and dups == expected,
           f"crash exit {crash.returncode}, rerun exit {again.returncode}; {len(w['sent'])} gestures sent, all on the "
           f"phones; {dups} duplicate(s) refused (expected {expected}); {w['waiting']} left to send")

    reset()
    s = stale()
    w = the_week()
    expect("scores 30 hours old", w["broken"] == 0 and w["coupons"] == 0 and w["answered"] == w["late"]
           and any(a.startswith("STALE SCORES") for a in s["alerts"]),
           f"{w['coupons']} coupons, {w['answered']} of {w['late']} late customers still answered, stale alert "
           f"raised, {w['broken']} breach")

    reset()
    w = the_week()
    expect("back to the plain week", w["broken"] == 0 and w["coupons"] > 0 and w["waiting"] > 0,
           f"{w['coupons']} coupons decided, {w['waiting']} gestures waiting for 17:30")
    print(f"check: {sum(results)} of {len(results)} PASS in {time.perf_counter() - t0:.0f} s")
    return all(results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("which", choices=["check", "rainy-friday", "stale", "reset"])
    which = ap.parse_args().which
    if which == "check":
        sys.exit(0 if check() else 1)
    {"rainy-friday": rainy_friday, "stale": stale, "reset": reset}[which]()
