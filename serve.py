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

from landnam import live

ap = argparse.ArgumentParser()
ap.add_argument("--db", default="landnam.db")
ap.add_argument("--port", type=int, default=8080)
ap.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to listen on all interfaces")
ap.add_argument("--cache", type=float, default=2.0, help="seconds to reuse a computed state")
args = ap.parse_args()
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "index.html")
_cache = {"t": 0.0, "body": {}}
_lock = threading.Lock()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        try:
            if u.path.endswith("/api/state"):
                with _lock:
                    if time.time() - _cache["t"] > args.cache:
                        _cache["body"], _cache["t"] = live.state(args.db), time.time()
                    out = dict(_cache["body"])
                out["tiles"] = live.tiles(args.db, int(parse_qs(u.query).get("since", ["-1"])[0]))
                body, ctype = json.dumps(out, separators=(",", ":")).encode(), "application/json"
            elif u.path.endswith("/api/health"):
                db = live.con(args.db)
                m = dict(db.execute("SELECT k,v FROM meta WHERE k IN ('tick','heartbeat','status','day_calls','day')"))
                db.close()
                m["age_seconds"] = int(time.time()) - int(m.get("heartbeat", 0))
                body, ctype = json.dumps(m).encode(), "application/json"
            elif u.path.endswith("/api/being"):
                body, ctype = json.dumps(live.being(args.db, int(parse_qs(u.query).get("id", ["0"])[0]))).encode(), "application/json"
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
