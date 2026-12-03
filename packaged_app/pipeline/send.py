"""17:30, before the dinner orders: send what the nights decided, one push per gesture (D4).

    python send.py                     send every gesture still 'decided'
    python send.py --crash-after 20    the drill: the box dies after the 20th push, BEFORE it records it as sent

For each gesture, in this order: (1) the push, carrying the gesture's key (customer + week); (2) the row
becomes 'sent'. A crash between (1) and (2) leaves the row 'decided': the next run sends it again, with
the SAME key, and the push provider keeps it once (it answers "duplicate"). At least once on our side,
exactly once on the customer's phone: the key, not our code, decides.

Just before a retention coupon: skip anyone who ordered since the night that decided it (the stale
profile of session 1): they are not leaving, the 8 EUR would be wasted.
"""
import argparse
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request

from db import connect

PUSH_URL = os.environ.get("PUSH_URL", "http://push:8090")
TEXTS = {
    "message": "Sorry, your order {order_id} arrived {delay_min} min late. We are on it.",
    "free_delivery": "Sorry, your order {order_id} arrived {delay_min} min late: your next delivery is free.",
    "voucher_5": "Sorry, your order {order_id} arrived {delay_min} min late: 5 EUR off your next order.",
    "voucher_10": "Sorry, your order {order_id} arrived {delay_min} min late: 10 EUR off your next order.",
    "coupon_8": "We miss you! 8 EUR off your next Popote order, this week only.",
}

TO_SEND = """
SELECT g.key, g.week_end, g.customer_id, g.family, g.gesture, g.order_id, g.delay_min, g.decided_on,
       EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = g.customer_id AND o.placed_at >= g.decided_on) AS ordered
FROM gestures g WHERE g.status = 'decided'
ORDER BY g.week_end, g.family, g.priority DESC, g.customer_id
"""


def push(key, customer_id, text):
    body = json.dumps({"key": key, "customer_id": customer_id, "text": text}).encode()
    req = urllib.request.Request(f"{PUSH_URL}/push", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())["status"]   # "sent" (a new key) or "duplicate" (a key it already has)


def run(crash_after=None):
    t0 = time.perf_counter()
    counts = {"sent": 0, "duplicate": 0, "skipped": 0, "failed": 0}
    in_a_row = 0
    with connect(autocommit=True) as conn:   # each row is recorded on its own, as soon as its push is done
        rows = conn.execute(TO_SEND).fetchall()
        for key, _week_end, cid, family, gesture, order_id, delay, _decided_on, ordered in rows:
            if family == "retention" and ordered:
                conn.execute("UPDATE gestures SET status = 'skipped', note = 'ordered since the score: not sent' "
                             "WHERE key = %s", (key,))
                counts["skipped"] += 1
                continue
            try:
                answer = push(key, cid, TEXTS[gesture].format(order_id=order_id, delay_min=delay))
            # Left 'decided': the next run tries again. A connection cut while reading the answer may hide a
            # push that did arrive: the retry carries the same key, so the provider answers "duplicate".
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
                counts["failed"] += 1
                in_a_row += 1
                print(f"send: push failed for {key}: {e}; it stays 'decided' for the next run")
                if in_a_row == 3:   # the provider is down: stop, rather than wait 5 s on every message
                    print("send: 3 failures in a row: the push provider looks down, stopping; the rest stays 'decided'")
                    break
                continue
            in_a_row = 0
            counts[answer] += 1
            if crash_after and counts["sent"] + counts["duplicate"] >= crash_after:
                print(f"send: CRASH (drill) after push #{crash_after} ({key}): pushed, NOT recorded as sent")
                os._exit(1)   # no cleanup, no commit: like a box killed by its host
            conn.execute("UPDATE gestures SET status = 'sent', sent_at = now() WHERE key = %s", (key,))
    print(f"send: {len(rows)} to send: {counts['sent']} pushed, {counts['duplicate']} already on the phone "
          f"(duplicate key, nothing sent twice), {counts['skipped']} skipped (ordered since), "
          f"{counts['failed']} failed, in {time.perf_counter() - t0:.1f} s")
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--crash-after", type=int, help="the drill: crash after this many pushes")
    if run(ap.parse_args().crash_after)["failed"]:
        sys.exit(1)   # a failed push is an exit code the scheduler can alert on
