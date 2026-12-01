"""desk: the page marketing opens in the morning (http://localhost:8000). Read-only.

    GET /            the week: the budget split, the guardrails, the alerts, who gets what, what was sent
    GET /api/week    the same numbers, as JSON
    GET /health

It reads the gestures table (db) and asks the push provider how many messages it holds. It never
decides anything: the nightly step decides, send.py sends. Standard library + psycopg (the pipeline's image).
"""
import html
import json
import os
import urllib.request
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from db import connect
from gestures import APOLOGY_CAP, BUDGET, GUARDRAILS, LATE_MIN, MAX_SCORE_AGE_H, MIN_RISK

PUSH_URL = os.environ.get("PUSH_URL", "http://push:8090")


def push_stats():
    try:
        with urllib.request.urlopen(f"{PUSH_URL}/stats", timeout=2) as r:
            return json.loads(r.read())
    except Exception as e:   # the provider is down: the desk still shows the week
        return {"error": type(e).__name__}


def push_latest(n=8):
    """The last messages the push provider holds: what the customers' phones received."""
    try:
        with urllib.request.urlopen(f"{PUSH_URL}/pushes?limit={n}", timeout=2) as r:
            return json.loads(r.read())
    except Exception:
        return []


def week(week_end=None):
    with connect() as conn:
        weeks = [r[0] for r in conn.execute("SELECT DISTINCT week_end FROM gesture_nights ORDER BY 1 DESC")]
        if not weeks:
            return None
        end = week_end if week_end in [str(w) for w in weeks] else str(weeks[0])
        q = lambda sql, *a: conn.execute(sql, a).fetchall()   # noqa: E731
        by = q("SELECT family, gesture, status, count(*), coalesce(sum(cost_eur), 0)::float8 FROM gestures "
               "WHERE week_end = %s GROUP BY 1, 2, 3 ORDER BY 1, 2, 3", end)
        nights = q("SELECT decided_on, ran_at, late_orders, apology_eur::float8, retention_eur::float8, closing_night, "
                   "stale_scores, alerts FROM gesture_nights WHERE week_end = %s ORDER BY decided_on", end)
        p = {"end": end, "budget": BUDGET, "cap": APOLOGY_CAP, "late": LATE_MIN, "min_risk": MIN_RISK,
             "hours": MAX_SCORE_AGE_H, "today": nights[-1][0] if nights else end}
        guard = [(name, conn.execute(sql, p).fetchone()[0]) for name, sql in GUARDRAILS]
        apologies = q("SELECT g.customer_id, c.first_name || ' ' || c.last_name, g.order_id, g.delay_min, g.score, "
                      "g.gesture, g.cost_eur::float8, g.status, g.note FROM gestures g JOIN customers c USING "
                      "(customer_id) WHERE week_end = %s AND family = 'apology' ORDER BY g.priority DESC, "
                      "g.customer_id LIMIT 40", end)
        retention = q("SELECT g.customer_id, c.first_name || ' ' || c.last_name, g.score, g.value_eur::float8, "
                      "g.gesture, g.cost_eur::float8, g.status, g.note FROM gestures g JOIN customers c USING "
                      "(customer_id) WHERE week_end = %s AND family = 'retention' ORDER BY g.priority DESC, "
                      "g.customer_id LIMIT 25", end)
        scores = conn.execute("SELECT count(*), max(scored_at), min(scored_at), max(model_version) FROM decisions"
                              ).fetchone()
        coupon_night = conn.execute("SELECT max(decided_on) FROM gestures WHERE week_end = %s AND family = 'retention'",
                                    (end,)).fetchone()[0]
    return {"week_end": end, "weeks": [str(w) for w in weeks], "by": by, "nights": nights, "guardrails": guard,
            "apologies": apologies, "retention": retention, "scores": scores, "push": push_stats(),
            "latest": push_latest(), "coupon_night": coupon_night}


def as_json(w):
    if w is None:
        return {"week_end": None}
    total = lambda fam=None, st=None: sum(r[4] for r in w["by"] if (fam is None or r[0] == fam)   # noqa: E731
                                          and (st is None or r[2] == st))
    return {"week_end": w["week_end"], "budget_eur": BUDGET, "apology_cap_eur": APOLOGY_CAP,
            "apology_eur": total("apology"), "retention_eur": total("retention"), "total_eur": total(),
            "counts": [{"family": f, "gesture": g, "status": s, "n": n, "eur": e} for f, g, s, n, e in w["by"]],
            "guardrails": {name: n == 0 for name, n in w["guardrails"]},
            "alerts": [a for night in w["nights"] for a in night[7]], "push": w["push"]}


CSS = """
:root { --bg:#f7f5f0; --card:#fff; --ink:#1d1b16; --muted:#6b665c; --line:#e4dfd4; --apo:#c2410c; --ret:#0f766e;
        --left:#e7e2d6; --ok:#15803d; --bad:#b91c1c; }
@media (prefers-color-scheme: dark) { :root { --bg:#16150f; --card:#1f1d17; --ink:#ede9df; --muted:#a39d90;
        --line:#353128; --apo:#f97316; --ret:#2dd4bf; --left:#353128; --ok:#4ade80; --bad:#f87171; } }
* { box-sizing:border-box } body { margin:0; background:var(--bg); color:var(--ink);
  font:15px/1.45 system-ui,-apple-system,Segoe UI,sans-serif } main { max-width:1100px; margin:0 auto; padding:24px 16px 48px }
h1 { font-size:24px; margin:0 0 4px } h2 { font-size:17px; margin:28px 0 10px } .muted { color:var(--muted) }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; margin-top:16px }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 14px }
.card b { display:block; font-size:22px; font-variant-numeric:tabular-nums } .card span { color:var(--muted); font-size:13px }
.bar { display:flex; height:22px; border-radius:6px; overflow:hidden; background:var(--left); margin:14px 0 6px; position:relative }
.bar i { display:block } .cap { position:absolute; top:-4px; bottom:-4px; border-left:2px dashed var(--ink) }
.legend span { margin-right:16px; font-size:13px } .sw { display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:5px }
table { width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:10px;
  overflow:hidden; font-size:13.5px } th,td { text-align:left; padding:7px 10px; border-bottom:1px solid var(--line) }
th { color:var(--muted); font-weight:600 } td.n { text-align:right; font-variant-numeric:tabular-nums }
.wrap { overflow-x:auto } .ok { color:var(--ok); font-weight:600 } .bad { color:var(--bad); font-weight:600 }
.alert { background:var(--card); border-left:4px solid var(--apo); padding:8px 12px; margin:6px 0; border-radius:4px }
code { background:var(--left); padding:1px 5px; border-radius:4px; font-size:12.5px }
"""


def page(w):
    e = html.escape
    if w is None:
        return ("<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=5><title>Popote gestures</title>"
                f"<style>{CSS}</style><main><h1>No night has run yet</h1><p class=muted>The pipeline box runs the "
                "first night when it starts (about a minute). This page refreshes every 5 seconds.</p></main>")
    j = as_json(w)
    apo, ret, tot = j["apology_eur"], j["retention_eur"], j["total_eur"]
    n = lambda fam, st=None: sum(r[3] for r in w["by"] if r[0] == fam and (st is None or r[2] == st))  # noqa: E731
    coupons = sum(r[3] for r in w["by"] if r[1] == "coupon_8")
    held = sum(r[3] for r in w["by"] if r[1] == "held_out")
    msgs = sum(r[3] for r in w["by"] if r[1] == "message")
    sent = sum(r[3] for r in w["by"] if r[2] == "sent")
    waiting = sum(r[3] for r in w["by"] if r[2] == "decided")
    skipped = sum(r[3] for r in w["by"] if r[2] == "skipped")
    push = w["push"]
    pct = lambda x: f"{100 * x / BUDGET:.2f}%"   # noqa: E731
    out = [f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,"
           f"initial-scale=1'><meta http-equiv=refresh content=10><title>Popote gestures</title><style>{CSS}</style><main>",
           f"<h1>One budget, two gestures: the week ending {e(w['week_end'])}</h1>",
           f"<div class=muted>Week Friday to Thursday, coupons sent Friday 17:30. Budget {BUDGET:,.0f} EUR, apologies capped at {APOLOGY_CAP:,.0f} "
           f"EUR. Scores: {w['scores'][0]:,} customers, {e(str(w['scores'][3]))}, newest "
           f"{e(str(w['scores'][1])[:16])}. Refreshes every 10 s.</div>",
           "<div class=bar>"
           f"<i style='width:{pct(apo)};background:var(--apo)'></i><i style='width:{pct(ret)};background:var(--ret)'></i>"
           f"<span class=cap style='left:{pct(APOLOGY_CAP)}' title='apology cap'></span></div>",
           "<div class=legend>"
           f"<span><i class=sw style='background:var(--apo)'></i>apologies {apo:,.2f} EUR</span>"
           f"<span><i class=sw style='background:var(--ret)'></i>retention {ret:,.2f} EUR</span>"
           f"<span><i class=sw style='background:var(--left)'></i>left {BUDGET - tot:,.2f} EUR</span>"
           f"<span class=muted>dashed line: the {APOLOGY_CAP:,.0f} EUR cap</span></div>",
           "<div class=cards>",
           f"<div class=card><b>{n('apology')}</b><span>late customers answered ({msgs} with a 0 EUR message)</span></div>",
           f"<div class=card><b>{coupons}</b><span>retention coupons, 8 EUR</span></div>",
           f"<div class=card><b>{held}</b><span>held out (the comparison group)</span></div>",
           f"<div class=card><b>{sent} / {sent + waiting}</b><span>sent / to send at 17:30 ({skipped} skipped)</span></div>",
           "<div class=card><b>" + (f"{push['pushes']}" if "pushes" in push else "down") + "</b><span>messages on "
           "phones (push provider)" + (f", {push['duplicates_refused']} duplicate(s) refused" if "pushes" in push
                                       else "") + "</span></div>",
           "</div>"]
    if w["coupon_night"] and held:   # the comparison group, and when it can be read
        out.append(f"<p class=muted><b>The comparison group:</b> {held} customers held out, {coupons} got a coupon "
                   f"(sent {w['coupon_night']:%a %d %b} at 17:30). Their result, still ordering 30 days later, can be "
                   f"read from <b>{w['coupon_night'] + timedelta(days=30):%a %d %b %Y}</b>: the churn of the held-out "
                   "group minus the churn of the coupon group (the same measurement as <code>synthetic/measure.py"
                   "</code>).</p>")
    alerts = [(night[0], a) for night in w["nights"] for a in night[7]]
    if alerts:
        out.append("<h2>Alerts</h2>" + "".join(f"<div class=alert><b>{e(str(d))}</b> {e(a)}</div>" for d, a in alerts))
    out.append("<h2>Guardrails</h2><div class=wrap><table><tr><th>Rule</th><th>Breaches</th></tr>" + "".join(
        f"<tr><td>{e(name)}</td><td class={'ok' if b == 0 else 'bad'}>{'0, holds' if b == 0 else b}</td></tr>"
        for name, b in w["guardrails"]) + "</table></div>")
    out.append("<h2>The nights of this week</h2><div class=wrap><table><tr><th>Night</th><th>Ran at</th>"
               "<th class=n>Late customers</th><th class=n>Apologies (week)</th><th class=n>Retention</th>"
               "<th>Closing</th><th>Scores</th></tr>" + "".join(
                   f"<tr><td>{d}</td><td>{str(r)[:19]}</td><td class=n>{lo}</td><td class=n>{a:,.2f}</td>"
                   f"<td class=n>{rt:,.2f}</td><td>{'yes' if c else ''}</td><td>{'STALE' if s else 'fresh'}</td></tr>"
                   for d, r, lo, a, rt, c, s, _ in w["nights"]) + "</table></div>")
    out.append("<h2>Apologies (top 40, by delay x risk)</h2><div class=wrap><table><tr><th>Customer</th><th>Order</th>"
               "<th class=n>Late</th><th class=n>Risk</th><th>Gesture</th><th class=n>EUR</th><th>Status</th>"
               "<th>Note</th></tr>" + "".join(
                   f"<tr><td>{e(c)} {e(nm)}</td><td>{e(o)}</td><td class=n>{d} min</td><td class=n>"
                   f"{'' if s is None else f'{s:.2f}'}</td><td>{e(g)}</td><td class=n>{cost:.2f}</td><td>{e(st)}</td>"
                   f"<td class=muted>{e(note or '')}</td></tr>" for c, nm, o, d, s, g, cost, st, note in w["apologies"])
               + "</table></div>")
    out.append("<h2>Retention (top 25, by risk x value)</h2><div class=wrap><table><tr><th>Customer</th>"
               "<th class=n>Risk</th><th class=n>Value (365 d)</th><th>Gesture</th><th class=n>EUR</th><th>Status</th>"
               "<th>Note</th></tr>" + "".join(
                   f"<tr><td>{e(c)} {e(nm)}</td><td class=n>{s:.2f}</td><td class=n>{v:,.2f}</td><td>{e(g)}</td>"
                   f"<td class=n>{cost:.2f}</td><td>{e(st)}</td><td class=muted>{e(note or '')}</td></tr>"
                   for c, nm, s, v, g, cost, st, note in w["retention"]) + "</table></div>")
    if w["latest"]:
        out.append("<h2>On the phones (the push provider's latest messages)</h2><div class=wrap><table><tr><th>Key"
                   "</th><th>Customer</th><th>Message</th><th>Received (UTC)</th></tr>" + "".join(
                       f"<tr><td><code>{e(m['key'])}</code></td><td>{e(m['customer_id'])}</td><td>{e(m['text'])}</td>"
                       f"<td>{e(m['at'])}</td></tr>" for m in w["latest"]) + "</table></div>"
                   "<p class=muted>One message per key: a resend with the same key is refused, so the phone rings once."
                   "</p>")
    if len(w["weeks"]) > 1:
        out.append("<p class=muted>Other weeks: " + " ".join(f"<a href='/?week={x}'>{x}</a>" for x in w["weeks"]) + "</p>")
    out.append("<p class=muted>JSON: <code>/api/week</code>. Decided at night by <code>pipeline/gestures.py</code>, "
               "sent at 17:30 by <code>pipeline/send.py</code>.</p></main></html>")
    return "".join(out)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            return self.reply(200, '{"ok": true, "service": "desk"}', "application/json")
        try:
            w = week(parse_qs(url.query).get("week", [None])[0])
        except Exception as ex:   # the database is down: say so, plainly
            return self.reply(503, f"desk: the database is not answering ({type(ex).__name__})", "text/plain")
        if url.path == "/api/week":
            return self.reply(200, json.dumps(as_json(w), default=str), "application/json")
        if url.path == "/":
            return self.reply(200, page(w), "text/html; charset=utf-8")
        self.reply(404, "not found", "text/plain")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("desk: listening on 8000", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
