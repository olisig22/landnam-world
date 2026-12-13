#!/usr/bin/env python3
"""GPU gate: a small guard in front of Ollama on the GPU machine. Runs ON THE GPU MACHINE, not the server.

Why: Ollama has no password, and the GPU is shared (HBStatz Vision first, then mining, then Landnám).
  - Only requests carrying the right token get through.
  - While any lock file exists (e.g. the one HBStatz Vision creates when it needs the GPU), the gate
    answers "busy". Landnám then simply waits: the world stands still and no being loses a turn.

  set GATE_TOKEN=<long random string>            (the same value goes in .env on the server as LANDNAM_GATE_TOKEN)
  python gpu_gate.py --port 11500 --lock "C:\\crypto-agent\\state\\hbstatz-vision.lock"

Then point the local models in config.toml at  http://<this machine>:11500/v1
"""
import argparse
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=11500)
ap.add_argument("--host", default="0.0.0.0")
ap.add_argument("--ollama", default=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
ap.add_argument("--lock", action="append", default=[], help="path of a lock file; may be given several times")
args = ap.parse_args()
TOKEN = os.environ.get("GATE_TOKEN", "")
if not TOKEN:
    raise SystemExit("Set GATE_TOKEN first (a long random string).")


def busy():
    return [p for p in args.lock if os.path.exists(p)]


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
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = handle_any


print(f"GPU gate on :{args.port} -> {args.ollama}; lock files: {args.lock or 'none'}")
ThreadingHTTPServer((args.host, args.port), H).serve_forever()
