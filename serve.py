#!/usr/bin/env python3
"""Landnám Live: read-only public view of a world.

  python3 serve.py --db landnam.db --port 8080      then open http://server:8080
It only ever reads the database, so it is safe to put behind a public domain (see deploy/nginx.conf).
"""
import argparse
import json
import os
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ap = argparse.ArgumentParser()
ap.add_argument("--db", default="landnam.db")
ap.add_argument("--port", type=int, default=8080)
ap.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to listen on all interfaces")
ap.add_argument("--cache", type=float, default=2.0, help="seconds to reuse a computed state")
args = ap.parse_args()
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "index.html")
BIOMES = ["water", "plains", "forest", "hills", "mountain", "ruins", "saltflat"]
KEEP = ("id", "name", "model", "kind", "tribe", "gen", "parents", "children", "traits", "creed", "goal", "x", "y",
        "energy", "hp", "age", "lifespan", "alive", "inv", "techs", "skills", "notes", "thoughts", "life", "last",
        "born", "died", "cause", "kills", "sick", "mind", "look")
HEAD = ("birth", "death", "invent", "tribe", "discover", "drought", "sickness", "season", "era", "arrive", "promise", "intervention", "adopt")
_cache = {"t": 0.0, "body": {}}
_lock = threading.Lock()


def con():
    return sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)


def state():
    """Everything except tiles; cached. Queries are written to stay fast however long the world has run."""
    db = con()
    meta = dict(db.execute("SELECT k,v FROM meta"))
    tick = int(meta.get("tick", 0))
    agents = []
    q = ("SELECT data FROM agents WHERE alive=1", "SELECT data FROM agents WHERE alive=0 ORDER BY died DESC LIMIT 200")
    for sql in q:
        for (data,) in db.execute(sql):
            d = json.loads(data)
            a = {k: d.get(k) for k in KEEP}
            a["rel"] = len(d.get("relations", {}))
            agents.append(a)
    step = max(1, tick // 300)
    stats = [(t, json.loads(d)) for t, d in
             db.execute("SELECT tick,data FROM stats WHERE tick % ? = 0 OR tick = ? ORDER BY tick", (step, tick))]
    ws = json.loads(meta.get("ws", "{}"))
    ph = ",".join("?" * len(HEAD))
    out = {
        "name": meta.get("name", "Landnám"), "tick": tick, "version": meta.get("version", ""),
        "mode": meta.get("mode", "world"), "year_length": int(meta.get("year_length", 120)),
        "winter_length": int(meta.get("winter_length", 30)), "prompt_hash": meta.get("prompt_hash", ""),
        "heartbeat": int(meta.get("heartbeat", 0)), "status": meta.get("status", ""), "now": int(time.time()),
        "tick_seconds": float(meta.get("tick_seconds", 30)),
        "models": json.loads(meta.get("models", "{}")), "usage": json.loads(meta.get("usage", "{}")),
        "agents": agents, "acts": ws.get("acts", {}), "causes": ws.get("causes", {}), "opps": ws.get("opps", {}),
        "drought": ws.get("drought"), "cap_hits": ws.get("cap_hits", 0),
        "interventions": ws.get("interventions", {}), "usage_minds": ws.get("usage_minds", {}), "cap_refused": ws.get("cap_refused", {}),
        "total_beings": db.execute("SELECT COUNT(*) FROM agents").fetchone()[0],
        "stats": stats,
        "events": db.execute("SELECT id,tick,kind,actor,x,y,text FROM events ORDER BY id DESC LIMIT 250").fetchall(),
        "news": db.execute("SELECT id,tick,kind,actor,x,y,text FROM events WHERE imp >= 2 "
                           "ORDER BY id DESC LIMIT 120").fetchall(),
        "milestones": db.execute("SELECT id,tick,kind,actor,x,y,text FROM events WHERE kind IN "
                                 "('milestone','extinct','intervention','era') ORDER BY id").fetchall(),
        "saga": db.execute("SELECT tick,text FROM saga ORDER BY tick DESC LIMIT 60").fetchall(),
        "techs": [json.loads(d) for (d,) in db.execute("SELECT data FROM techs ORDER BY id DESC LIMIT 400")],
        "promises": [json.loads(d) for (d,) in db.execute("SELECT data FROM promises ORDER BY id DESC LIMIT 60")],
    }
    db.close()
    return out


def tiles(since):
    """Only tiles changed after turn `since` (the page keeps the rest), so the payload stays small."""
    db = con()
    rows = [[x, y, BIOMES.index(b), food, st or "", txt or "", stock if stock and stock != "{}" else ""]
            for x, y, b, food, st, txt, stock in
            db.execute("SELECT x,y,biome,food,structure,text,stock FROM tiles WHERE upd > ?", (since,))]
    db.close()
    return rows


def being(i):
    db = con()
    rows = db.execute("SELECT id,tick,kind,actor,x,y,text FROM events WHERE actor=? ORDER BY id DESC LIMIT 300",
                      (i,)).fetchall()
    db.close()
    return json.dumps({"events": rows}, separators=(",", ":")).encode()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        try:
            if u.path.endswith("/api/state"):
                with _lock:
                    if time.time() - _cache["t"] > args.cache:
                        _cache["body"], _cache["t"] = state(), time.time()
                    out = dict(_cache["body"])
                out["tiles"] = tiles(int(parse_qs(u.query).get("since", ["-1"])[0]))
                body, ctype = json.dumps(out, separators=(",", ":")).encode(), "application/json"
            elif u.path.endswith("/api/health"):
                db = con()
                m = dict(db.execute("SELECT k,v FROM meta WHERE k IN ('tick','heartbeat','status','day_calls','day')"))
                db.close()
                m["age_seconds"] = int(time.time()) - int(m.get("heartbeat", 0))
                body, ctype = json.dumps(m).encode(), "application/json"
            elif u.path.endswith("/api/being"):
                body, ctype = being(int(parse_qs(u.query).get("id", ["0"])[0])), "application/json"
            else:
                with open(WEB, "rb") as f:
                    body, ctype = f.read(), "text/html; charset=utf-8"
            self.send_response(200)
        except Exception as e:
            body, ctype = str(e).encode(), "text/plain"
            self.send_response(500)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)


print(f"Landnám Live on http://{args.host}:{args.port}  (db: {args.db})")
ThreadingHTTPServer((args.host, args.port), H).serve_forever()
