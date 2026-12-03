"""The whole night, in order: a DAG of six steps, each one starts when the one before has finished.

    python run_all.py                          tonight = the world's today (6 Nov 2026)
    python run_all.py --today 2026-11-07       the night of 7 Nov: copies 6 Nov
    python run_all.py --day 2026-11-06 --today 2026-11-07    rerun that night, reloading 6 Nov (a backfill)

    01:00 load      db -> lake/orders/date=.../        (load.py)
    01:20 tests     lake/orders: is yesterday right?   (tests.py)  a failure STOPS the night here
    01:30 features  lake -> lake/features/             (features.py)
    02:00 score     lake/features -> lake/scores/      (score.py)
    02:05 decide    lake/scores -> decisions (db)      (decide.py)
    02:10 gestures  decisions + deliveries -> gestures (db)   (gestures.py)  OUR PRODUCT: apologies, then coupons

Lab 2's warehouse step (Kevin's report) is left out: our product does not use it. At 17:30, send.py sends
what the night decided (see start.sh: in production, a scheduler runs both).

A step that fails stops everything after it: the decisions and gestures tables keep last night's rows, and
gestures.py refuses scores older than 24 h. An orchestrator (Airflow,
Dagster) does the same, plus retries, alerts and backfills.
"""
import argparse
import sys
import time

import decide
import features
import gestures
import load
import score
import tests
from db import WORLD_TODAY, day, yesterday


def main(today, one_day=None, append=False):
    tested = one_day or yesterday(today)
    steps = [("01:00 load", lambda: load.run(nightly=not one_day, today=today, one_day=one_day, append=append)),
             ("01:20 tests", lambda: tests.run(tested)),
             ("01:30 features", lambda: features.run(today)),
             ("02:00 score", lambda: score.run(today)),
             ("02:05 decide", lambda: decide.run(today)),
             ("02:10 gestures", lambda: gestures.run(today))]
    print(f"=== the night of {today} (copies {yesterday(today)}) ===")
    start = time.perf_counter()
    for i, (name, step) in enumerate(steps):
        print(f"--- {name}")
        try:
            step()
        except Exception as e:   # the step failed: nothing after it runs
            print(f"\nSTOPPED at {name}: {type(e).__name__}: {e}")
            print("not run: " + ", ".join(n for n, _ in steps[i + 1:]) + ". The decisions and gestures "
                  "tables keep last night's rows.")
            sys.exit(1)
    print(f"=== done: {len(steps)} steps in {time.perf_counter() - start:.1f} s ===")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", type=day, default=WORLD_TODAY)
    ap.add_argument("--day", type=day, dest="one_day", help="reload this day instead of the nightly increment")
    ap.add_argument("--append", action="store_true", help="with --day: the sloppy load (a second file)")
    a = ap.parse_args()
    main(a.today, a.one_day, a.append)
