#!/usr/bin/env python3
"""GPU gate: a small guard in front of Ollama on the GPU machine. Runs ON THE GPU MACHINE, not the server.

Why: Ollama has no password, and the GPU is shared (HBStatz Vision first, then mining, then Landnám).
  - Only requests carrying the right token get through.
  - While any lock file exists (e.g. the one HBStatz Vision creates when it needs the GPU), the gate
    answers "busy". Landnám then simply waits: the world stands still and no being loses a turn.
  - The moment a lock file appears, and whenever no request has come for --idle seconds, the gate tells
    Ollama to drop its loaded models, so the memory is free for whoever needs it. (Before 14 Dec 2026 the
    gate only refused new requests and the models stayed in memory, holding 15 GB the other job needed.)

  set GATE_TOKEN=<long random string>            (the same value goes in .env on the server as LANDNAM_GATE_TOKEN)
  python gpu_gate.py --port 11500 --lock "C:\\crypto-agent\\state\\hbstatz-vision.lock"

Then point the local models in config.toml at  http://<this machine>:11500/v1
"""
import argparse
import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=11500)
ap.add_argument("--host", default="0.0.0.0")
ap.add_argument("--ollama", default=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
ap.add_argument("--idle", type=float, default=45, help="drop loaded models after this many seconds without a request")
ap.add_argument("--lock", action="append", default=[], help="path of a lock file; may be given several times")
args = ap.parse_args()
TOKEN = os.environ.get("GATE_TOKEN", "")
if not TOKEN:
    raise SystemExit("Set GATE_TOKEN first (a long random string).")


def busy():
    return [p for p in args.lock if os.path.exists(p)]


last_request, loaded_maybe = time.time(), True


def unload(why):
    """Ask Ollama to drop every model it holds in memory. Returns the names dropped."""
    base, out = args.ollama.rstrip("/"), []
    try:
        with urllib.request.urlopen(base + "/api/ps", timeout=10) as r:
            names = [m.get("name") or m.get("model") for m in json.load(r).get("models", [])]
        for n in filter(None, names):
            req = urllib.request.Request(base + "/api/generate", data=json.dumps({"model": n, "keep_alive": 0}).encode(),
                                         headers={"content-type": "application/json"})
            urllib.request.urlopen(req, timeout=60).read()
            out.append(n)
        if out:
            print(time.strftime("%H:%M:%S"), f"dropped {', '.join(out)} ({why})", flush=True)
    except Exception as e:
        print(time.strftime("%H:%M:%S"), f"could not drop models ({why}): {e}", flush=True)
    return out


def watch():
    global loaded_maybe
    was_busy = False
    while True:
        time.sleep(2)
        b = bool(busy())
        if b and (not was_busy or loaded_maybe):
            unload("another job took the lock"); loaded_maybe = False
        elif not b and loaded_maybe and time.time() - last_request > args.idle:
            unload(f"idle {int(args.idle)} s"); loaded_maybe = False
        was_busy = b


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def handle_any(self):
        if self.path == "/health":
            return self.reply(200, {"busy": bool(busy())})
        if self.headers.get("authorization", "") != "Bearer " + TOKEN:
            return self.reply(401, {"error": "unauthorized"})
        if busy():
            return self.reply(503, {"error": "gpu busy: reserved by another job"})
        global last_request, loaded_maybe
        last_request, loaded_maybe = time.time(), True
        body = self.rfile.read(int(self.headers.get("content-length", 0) or 0)) or None
        req = urllib.request.Request(args.ollama.rstrip("/") + self.path, data=body, method=self.command,
                                     headers={"content-type": self.headers.get("content-type", "application/json")})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                data, code, ctype = r.read(), r.status, r.headers.get("content-type", "application/json")
        except urllib.error.HTTPError as e:
            data, code, ctype = e.read(), e.code, "application/json"
        except Exception as e:
            return self.reply(502, {"error": f"ollama unreachable: {e}"})
        last_request = time.time()
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = handle_any


threading.Thread(target=watch, daemon=True).start()
print(f"GPU gate on :{args.port} -> {args.ollama}; lock files: {args.lock or 'none'}")
ThreadingHTTPServer((args.host, args.port), H).serve_forever()
