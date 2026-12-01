"""push: a stand-in for the phone push provider (Firebase, APNs). Not ours in production: we call it.

    POST /push   {"key": "C-0042-w20261105", "customer_id": "C-0042", "text": "..."}
                 -> 201 {"status": "sent"}        a new key: the message goes to the phone
                 -> 200 {"status": "duplicate"}   a key it already has: nothing is sent twice
    GET  /stats  {"pushes": 312, "duplicates_refused": 20}
    GET  /pushes?limit=20   the latest messages
    GET  /keys   every key it holds
    GET  /health

The key is the idempotency key of session 4: our sender may send twice (a crash between the push and
its record), the customer's phone rings once. Its memory: a SQLite file on the volume push-data
(survives a restart; "docker compose down -v" deletes it). Standard library only.
"""
import json
import os
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

DB = os.environ.get("PUSH_DB", "/data/push.sqlite")
lock = threading.Lock()


def db():
    conn = sqlite3.connect(DB, timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS pushes (key TEXT PRIMARY KEY, customer_id TEXT NOT NULL, "
                 "text TEXT NOT NULL, at TEXT NOT NULL DEFAULT (datetime('now')))")
    conn.execute("CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, n INTEGER NOT NULL)")
    return conn


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if urlparse(self.path).path != "/push":
            return self.reply(404, {"error": "not found"})
        try:
            m = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            key, cid, text = str(m["key"]), str(m["customer_id"]), str(m["text"])
        except (ValueError, KeyError, TypeError):
            return self.reply(422, {"error": "a JSON body with key, customer_id and text"})
        with lock, db() as conn:   # the key decides: INSERT OR IGNORE, then did a row go in?
            new = conn.execute("INSERT OR IGNORE INTO pushes (key, customer_id, text) VALUES (?, ?, ?)",
                               (key, cid, text)).rowcount == 1
            if not new:
                conn.execute("INSERT INTO counters VALUES ('duplicates', 1) "
                             "ON CONFLICT (name) DO UPDATE SET n = n + 1")
        self.reply(201 if new else 200, {"status": "sent" if new else "duplicate", "key": key})

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            return self.reply(200, {"ok": True, "service": "push"})
        with lock, db() as conn:
            if url.path == "/stats":
                n = conn.execute("SELECT count(*) FROM pushes").fetchone()[0]
                d = conn.execute("SELECT coalesce(max(n), 0) FROM counters WHERE name = 'duplicates'").fetchone()[0]
                return self.reply(200, {"pushes": n, "duplicates_refused": d})
            if url.path == "/keys":   # every key it holds (drill.py check compares them with what we sent)
                return self.reply(200, [r[0] for r in conn.execute("SELECT key FROM pushes")])
            if url.path == "/pushes":
                limit = int(parse_qs(url.query).get("limit", ["20"])[0])
                rows = conn.execute("SELECT key, customer_id, text, at FROM pushes ORDER BY at DESC, key LIMIT ?",
                                    (limit,)).fetchall()
                return self.reply(200, [dict(zip(("key", "customer_id", "text", "at"), r)) for r in rows])
        self.reply(404, {"error": "not found"})

    def log_message(self, *args):   # quiet: one line per push would flood the logs
        pass


if __name__ == "__main__":
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    db().close()
    print("push: listening on 8090", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()
