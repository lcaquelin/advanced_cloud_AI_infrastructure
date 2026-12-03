"""Step 2 of the night (01:20): test the data the load just wrote, BEFORE anything reads it.

    python tests.py --day 2026-11-06     test that day's folder of lake/orders

Five checks, each a line of code below, each with the bug it catches:
  not null         a delivered order has its delivered_min    (a renamed field in the courier's event)
  unique           one row per order_id                       (a load run twice the sloppy way)
  accepted values  status is placed, picked, delivered or cancelled   (a new status nobody handles)
  volume           the day's orders are between half and double the median of the 7 days before
                                                              (a half-loaded day)
  freshness        the newest order in the lake is from that day or later   (a load that stopped)
Any failure STOPS the run (an exception): the score does not run, yesterday's decisions stay.
"""
import argparse
import statistics
import sys
import time
from datetime import timedelta

import pyarrow.compute as pc

import lake
from db import day

STATUSES = {"placed", "picked", "delivered", "cancelled"}


class DataTestFailed(Exception):
    pass


def run(test_day):
    start = time.perf_counter()
    fs = lake.bucket()
    orders = lake.dataset(fs, "orders")   # the list of files, once
    t = orders.to_table(filter=pc.field("date") == str(test_day))
    ids, status, minutes = t.column("order_id"), t.column("status"), t.column("delivered_min")
    delivered = pc.equal(status, "delivered")
    checks = []

    # not null: the columns every reader needs, and the minutes of every delivered order
    missing = int(pc.sum(pc.and_(delivered, pc.is_null(minutes))).as_py() or 0)
    empty_keys = sum(t.column(c).null_count for c in ("order_id", "customer_id", "placed_at"))
    checks.append(("not null", missing == 0 and empty_keys == 0,
                   f"{missing} delivered order(s) with no delivered_min, {empty_keys} empty key(s)"))
    # unique: one row per order
    twice = t.num_rows - len(pc.unique(ids))
    checks.append(("unique", twice == 0, f"{t.num_rows} rows, {twice} order_id(s) seen more than once"))
    # accepted values
    odd = sorted({s for s in status.to_pylist() if s not in STATUSES}, key=str)
    checks.append(("accepted values", not odd, f"unknown status: {odd}" if odd else "every status is known"))
    # volume: against the median of the 7 days before, in the lake
    before = [orders.count_rows(filter=pc.field("date") == str(test_day - timedelta(days=i))) for i in range(1, 8)]
    before = [n for n in before if n]
    usual = statistics.median(before) if before else None
    ok = usual is None or usual / 2 <= t.num_rows <= usual * 2
    checks.append(("volume", ok, f"{t.num_rows} orders, usual {usual:g} (between {usual / 2:g} and {usual * 2:g})"
                   if usual else f"{t.num_rows} orders, no days before to compare"))
    # freshness: the lake holds this day, or later
    newest = max(lake.days(fs, "orders"), default=None)
    checks.append(("freshness", newest is not None and newest >= str(test_day),
                   f"newest day in the lake: {newest}"))

    for name, ok, detail in checks:
        print(f"tests: {'PASS' if ok else 'FAIL'}  {name:15} {detail}")
    failed = [f"{name} ({detail})" for name, ok, detail in checks if not ok]
    if failed:
        raise DataTestFailed(f"{len(failed)} data test(s) failed on {test_day}: " + "; ".join(failed))
    print(f"tests: all 5 passed on {test_day} in {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--day", type=day, required=True)
    try:
        run(ap.parse_args().day)
    except DataTestFailed as e:   # alone, a failure prints one clear line and ends with code 1
        sys.exit(f"STOPPED: {e}")
