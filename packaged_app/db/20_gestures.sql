-- Our product: one weekly budget, two gestures (PLAN.md). Written by pipeline/gestures.py every night,
-- read by pipeline/send.py at 17:30 and by the desk (the page marketing opens).
--
-- The Popote week runs Friday to Thursday; week_end is the Thursday that closes it. The night of Friday
-- closes the week: it decides the retention coupons with what the apologies left (sent Friday 17:30).

-- One row per customer per week, whatever happened: the PRIMARY KEY is the rule "never two gestures in
-- the same week", enforced by the database itself, whatever the code does. key travels with the push:
-- a retried send carries the same key, and the push provider keeps it once.
CREATE TABLE gestures (
    week_end      date NOT NULL,
    customer_id   text NOT NULL REFERENCES customers,
    key           text NOT NULL UNIQUE,                       -- customer + week: 'C-0042-w20261105'
    family        text NOT NULL CHECK (family IN ('apology', 'retention')),
    gesture       text NOT NULL CHECK (gesture IN ('message', 'free_delivery', 'voucher_5', 'voucher_10',
                                                   'coupon_8', 'held_out')),
    cost_eur      numeric(6, 2) NOT NULL CHECK (cost_eur >= 0),
    order_id      text REFERENCES orders ON DELETE CASCADE,   -- the late order (apologies only)
    delay_min     int,                                        -- how late it was (apologies only)
    score         real,                                       -- the churn risk used (NULL: stale, delay only)
    scored_at     timestamptz,
    value_eur     numeric(8, 2),                              -- spend over the last 365 days (retention)
    priority      real NOT NULL,                              -- delay x risk, or risk x value: the ranking
    decided_on    date NOT NULL,                              -- the night that decided it
    decided_at    timestamptz NOT NULL DEFAULT now(),
    status        text NOT NULL DEFAULT 'decided' CHECK (status IN ('decided', 'sent', 'skipped', 'held_out')),
    sent_at       timestamptz,
    note          text,
    PRIMARY KEY (customer_id, week_end),
    CHECK ((family = 'apology') = (order_id IS NOT NULL)),
    CHECK (family = 'retention' OR delay_min > 10),               -- no apology without a late order
    CHECK ((gesture = 'held_out') = (status = 'held_out')),
    CHECK (gesture <> 'held_out' OR cost_eur = 0)
);
CREATE INDEX gestures_by_week ON gestures (week_end, family);

-- One row per night: what the step decided, against which budget, and the alerts it raised.
CREATE TABLE gesture_nights (
    decided_on     date PRIMARY KEY,
    week_end       date NOT NULL,
    ran_at         timestamptz NOT NULL DEFAULT now(),
    budget_eur     numeric(8, 2) NOT NULL,
    apology_cap    numeric(8, 2) NOT NULL,
    apology_eur    numeric(8, 2) NOT NULL,     -- the week's apologies after tonight
    retention_eur  numeric(8, 2) NOT NULL,     -- tonight's retention coupons (closing night only)
    late_orders    int NOT NULL,               -- late orders (> 10 min) of the week, not yet answered
    closing_night  boolean NOT NULL,
    stale_scores   boolean NOT NULL,
    alerts         text[] NOT NULL DEFAULT '{}'
);
