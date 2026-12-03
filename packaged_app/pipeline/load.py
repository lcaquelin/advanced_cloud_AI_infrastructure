"""Step 1 of the night (01:00): copy the orders from the database (the truth) into the lake.

    python load.py --nightly                     the nightly job: every day after the watermark, up to
                                                 yesterday (the first run: the whole history)
    python load.py --nightly --today 2026-11-07  the same, as if tonight were the night of 7 Nov
    python load.py --day 2026-11-06              (re)load ONE day: its folder is replaced
    python load.py --day 2026-11-06 --append     the sloppy way: a second file next to the first
    python load.py --full                        a full reload: every day, again

INCREMENTAL: the job remembers the last day it copied (the WATERMARK, in the table pipeline_state) and
copies only the days after it. It misses what changed in a day already copied (an order delivered
after the load): `--day` reloads that day. IDEMPOTENT: each day REPLACES its folder, so a rerun never
counts an order twice. The small tables (customers, tickets) are copied whole every night: a full load.
"""
import argparse
import time
from collections import defaultdict
from datetime import timedelta

import pyarrow as pa

import lake
from db import WORLD_TODAY, connect, day, yesterday

ORDERS_SQL = """
SELECT o.order_id, o.customer_id, c.store_id, o.placed_at, o.total_eur::float8 AS total_eur, o.items,
       d.promised_min, d.delivered_min, d.status
FROM orders o JOIN customers c ON c.customer_id = o.customer_id
LEFT JOIN deliveries d ON d.order_id = o.order_id
WHERE o.placed_at >= %(start)s AND o.placed_at < %(end)s
ORDER BY o.placed_at, o.order_id
"""


def watermark(conn):
    row = conn.execute("SELECT value FROM pipeline_state WHERE name = 'orders_loaded_until'").fetchone()
    return day(row[0]) if row else None


def set_watermark(conn, last_day):
    conn.execute("INSERT INTO pipeline_state (name, value) VALUES ('orders_loaded_until', %s) "
                 "ON CONFLICT (name) DO UPDATE SET value = excluded.value, updated_at = now()", (str(last_day),))
    conn.commit()


def copy_days(conn, fs, first, last, append=False):
    """Copy the days first..last (dates, included) with ONE query, then one file per day."""
    cur = conn.execute(ORDERS_SQL, {"start": first, "end": last + timedelta(days=1)})
    names = [c.name for c in cur.description]
    by_day = defaultdict(list)
    for row in cur:
        by_day[row[names.index("placed_at")].date()].append(dict(zip(names, row)))
    rows, d = 0, first
    while d <= last:   # every day gets its folder, even an empty one (so a rerun replaces it)
        table = pa.Table.from_pylist(by_day.get(d, []), schema=lake.ORDERS)
        lake.write_day(fs, "orders", d, table, append=append)
        rows += table.num_rows
        d += timedelta(days=1)
    return rows, (last - first).days + 1


def copy_small_tables(conn, fs):
    """customers and tickets: small, copied whole every night (a full load)."""
    for name, sql in [("customers", "SELECT customer_id, first_name, last_name, store_id, usual_delivery_min, "
                                    "signup_date FROM customers ORDER BY 1"),
                      ("tickets", "SELECT ticket_id, customer_id, order_id, opened_at, reason FROM tickets ORDER BY 1")]:
        cur = conn.execute(sql)
        names = [c.name for c in cur.description]
        lake.write_whole(fs, name, pa.Table.from_pylist([dict(zip(names, r)) for r in cur]))


def run(nightly=False, today=None, one_day=None, append=False, full=False):
    """Returns the days copied, oldest first (the tests check the last one)."""
    start = time.perf_counter()
    today = today or WORLD_TODAY
    fs = lake.bucket()
    lake.ensure_bucket(fs)
    with connect() as conn:
        if one_day:
            first = last = one_day
            how = "the sloppy way: a NEW file next to the old ones" if append else "its folder is replaced"
            print(f"load: one day, {one_day} ({how})")
        else:
            last, mark = yesterday(today), watermark(conn)
            if full or mark is None:
                first = conn.execute("SELECT min(placed_at)::date FROM orders").fetchone()[0]
                print(f"load: {'full reload' if full else 'first run, no watermark yet: the whole history'}, "
                      f"{first} to {last}")
            elif mark >= last:
                print(f"load: watermark {mark}, tonight is {today}: nothing new to copy, the lake is up to date")
                copy_small_tables(conn, fs)
                return []
            else:
                first = mark + timedelta(days=1)
                print(f"load: incremental, watermark {mark}: copy {first} to {last}")
        rows, n_days = copy_days(conn, fs, first, last, append=append)
        copy_small_tables(conn, fs)
        if not one_day:
            set_watermark(conn, last)
    print(f"load: {rows:,} orders in {n_days} day folder(s), plus customers and tickets, "
          f"in {time.perf_counter() - start:.1f} s" + ("" if one_day else f"; watermark now {last}"))
    return [first + timedelta(days=i) for i in range(n_days)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--nightly", action="store_true")
    ap.add_argument("--today", type=day, help="the night's date (default: the world's today, 2026-11-06)")
    ap.add_argument("--day", type=day, dest="one_day")
    ap.add_argument("--append", action="store_true")
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    if not (a.nightly or a.one_day or a.full):
        ap.error("say --nightly, --day YYYY-MM-DD or --full")
    run(a.nightly, a.today, a.one_day, a.append, a.full)
