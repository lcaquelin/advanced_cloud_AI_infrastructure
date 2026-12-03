#!/bin/sh
# The pipeline box. On its first start (an empty gestures table) it runs the night of Friday 6 Nov (the
# world's today), the night that closes the week Fri 30 Oct to Thu 5 Nov, so the desk has a week to show.
# Then it waits: in production a scheduler (cron, Airflow, Cloud Scheduler) would run
#     01:00  python run_all.py      (load, tests, features, score, decide, gestures)
#     17:30  python send.py
# Its healthcheck passes once the first night is done: "docker compose up --wait" waits for it.

already() {
    python -c "import sys, db; c = db.connect(); sys.exit(0 if c.execute('SELECT count(*) FROM gesture_nights').fetchone()[0] else 1)"
}

if already 2>/dev/null; then
    echo "pipeline: a night has already run (the volume db_data keeps it): nothing to do on start"
    touch /tmp/ready
else
    for try in 1 2 3; do   # the bucket may need a few seconds more than the database
        if python run_all.py --today 2026-11-06; then
            touch /tmp/ready
            break
        fi
        echo "pipeline: the first night failed (try $try of 3), again in 5 s"
        sleep 5
    done
    [ -f /tmp/ready ] || { echo "pipeline: THE FIRST NIGHT FAILED 3 TIMES, read the lines above"; exit 1; }
fi
exec sleep infinity
