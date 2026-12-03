"""Step 3 of the night (01:30): from the lake, one row per customer: the numbers the churn model reads.

    python features.py --today 2026-11-07     the features as of that night, written to
                                              lake/features/date=2026-11-07/part-0.parquet

DuckDB (a warehouse that runs inside this program) reads the Parquet files of the lake with SQL. The
SQL computes the same profile as churn's live query (churn/db.py) and as the model's training
(world/features.py): the same feature computed two ways would make the model see two worlds.
Only the orders placed BEFORE the night count (placed_at < today).
"""
import argparse
import time

import duckdb

import lake
from db import WORLD_TODAY, day

FEATURES_SQL = """
WITH o AS (                                   -- every order before tonight, with its age and lateness
    SELECT customer_id, order_id, placed_at, total_eur,
           date_diff('day', CAST(placed_at AS DATE), DATE '{today}')            AS age_days,
           coalesce(greatest(delivered_min - promised_min, 0), 0)              AS late_min,
           row_number() OVER (PARTITION BY customer_id ORDER BY placed_at DESC, order_id DESC) AS newest
    FROM orders WHERE placed_at < TIMESTAMP '{today}'
),
per_customer AS (
    SELECT customer_id,
           min(age_days)                                              AS recency_days,
           count(*) FILTER (WHERE age_days < 30)                      AS orders_30d,
           count(*) FILTER (WHERE age_days < 90)                      AS orders_90d,
           count(*) FILTER (WHERE age_days < 365)                     AS orders_365d,
           coalesce(sum(total_eur) FILTER (WHERE age_days < 365), 0)  AS basket_365d,
           count(*) FILTER (WHERE age_days < 90 AND late_min > 10)    AS late_90d,
           coalesce(sum(late_min) FILTER (WHERE newest <= 5), 0)      AS delay_last5,
           count(*) FILTER (WHERE newest <= 5)                        AS n_last5
    FROM o GROUP BY customer_id
),
complaints AS (
    SELECT customer_id, count(*) FILTER (WHERE age_days < 90) AS complaints_90d, min(age_days) AS days_since
    FROM (SELECT customer_id, date_diff('day', opened_at, DATE '{today}') AS age_days
          FROM tickets WHERE opened_at < DATE '{today}')
    GROUP BY customer_id
)
SELECT c.customer_id, c.first_name || ' ' || c.last_name                  AS name, c.store_id,
       coalesce(p.recency_days, 999)                                      AS recency_days,
       coalesce(p.orders_30d, 0)                                          AS orders_30d,
       coalesce(p.orders_90d, 0)                                          AS orders_90d,
       coalesce(p.orders_365d, 0)                                         AS orders_365d,
       CASE WHEN p.orders_365d > 0 THEN round(p.basket_365d / p.orders_365d, 2) ELSE 0 END AS avg_basket_eur,
       date_diff('day', c.signup_date, DATE '{today}')                    AS tenure_days,
       CASE WHEN p.orders_90d > 0 THEN round(p.late_90d / p.orders_90d, 3) ELSE 0 END   AS late_share_90d,
       CASE WHEN p.n_last5 > 0 THEN round(p.delay_last5 / p.n_last5, 1) ELSE 0 END      AS avg_delay_last5_min,
       coalesce(k.complaints_90d, 0)                                      AS complaints_90d,
       coalesce(k.days_since, 999)                                        AS days_since_complaint,
       c.usual_delivery_min                                               AS delivery_minutes
FROM customers c
LEFT JOIN per_customer p ON p.customer_id = c.customer_id
LEFT JOIN complaints k ON k.customer_id = c.customer_id
ORDER BY c.customer_id
"""


def run(today=None):
    start = time.perf_counter()
    today = today or WORLD_TODAY
    fs = lake.bucket()
    con = duckdb.connect()
    for name in ("orders", "customers", "tickets"):   # the lake's files, seen by DuckDB as tables
        con.register(name, lake.dataset(fs, name))
    table = con.sql(FEATURES_SQL.format(today=today)).to_arrow_table()   # the result, as an Arrow table
    lake.write_day(fs, "features", today, table)
    print(f"features: {table.num_rows:,} customers x {table.num_columns - 3} features, as of {today}, "
          f"in {time.perf_counter() - start:.1f} s -> lake/features/date={today}/")
    return table


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--today", type=day)
    run(ap.parse_args().today)
