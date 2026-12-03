-- Lab 2's tables that our product keeps, on top of the world's (../world/db/01_schema.sql and 02_seed.sql
-- run first: the files of /docker-entrypoint-initdb.d run in name order, ONCE, on the first start of an
-- empty volume). Lab 2's stock and sales (the oat milk race) are left out: our product does not use them.

-- Where each delivery stands. The seed's history is all delivered; a new order starts 'placed'.
-- ingest moves it forward when the courier app says picked, delivered or cancelled.
ALTER TABLE deliveries ADD COLUMN status text NOT NULL DEFAULT 'placed';
UPDATE deliveries SET status = 'delivered' WHERE delivered_min IS NOT NULL;

-- The courier app's events, as they came. event_id is the key: the same event sent twice is one row.
CREATE TABLE events (
    event_id    text PRIMARY KEY,
    type        text NOT NULL,                       -- picked, delivered, cancelled
    order_id    text NOT NULL,
    payload     jsonb NOT NULL,                      -- the whole body, exactly as received
    api         text NOT NULL,                       -- 'v1' (/events) or 'v2' (/v2/events)
    received_at timestamptz NOT NULL DEFAULT now()
);

-- What ingest refused, and why.
CREATE TABLE quarantine (
    id          serial PRIMARY KEY,
    received_at timestamptz NOT NULL DEFAULT now(),
    reason      text NOT NULL,
    payload     text NOT NULL
);

-- The churn score of every customer, written by decide.py every night (lab 2's contract, unchanged:
-- scored_at lets a reader refuse a stale score, model_version says which model scored).
CREATE TABLE decisions (
    customer_id   text PRIMARY KEY REFERENCES customers,
    score         real NOT NULL CHECK (score BETWEEN 0 AND 1),
    action        text NOT NULL CHECK (action IN ('coupon_20', 'priority_delivery', 'none')),
    scored_at     timestamptz NOT NULL,
    model_version text NOT NULL
);

-- The pipeline's memory: the watermark of the incremental load (the last day copied to the lake).
CREATE TABLE pipeline_state (
    name       text PRIMARY KEY,
    value      text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX orders_by_customer ON orders (customer_id);   -- lab 2, section 3: every order of ONE customer

ANALYZE;
