#!/usr/bin/env python3
"""A copy of the world away from its server (19 Dec 2026).

Everything the world keeps (yearly backups, the archive of model answers) lives on the server's own disk. If the
server is lost, all of it goes together. Once a day this script sends a copy to Cloudflare R2, an S3-compatible store:

  backups/<file>.db.gz      the newest yearly backup of each database, compressed (kept 30 days in R2)
  archive/<file>.jsonl.gz   every archive file of model answers, once each (kept for good)

  python3 offsite.py push                     # what the supervisor runs once a day
  python3 offsite.py list [prefix]            # what is in the bucket
  python3 offsite.py get <key> <file>         # fetch one file, for a restore

Settings come from the environment (data/.env on the server), never from the repository:
  R2_ENDPOINT     https://<account id>.r2.cloudflarestorage.com
  R2_BUCKET       e.g. landnam-backups
  R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY   an R2 API token limited to that bucket

No outside packages: the requests are signed here (AWS Signature Version 4, which R2 accepts). The status line it
writes never holds a key or the endpoint.
"""
import datetime
import glob
import gzip
import hashlib
import hmac
import json
import os
import shutil
import sys
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

KEEP_DAYS = 30
DATA = os.environ.get("LANDNAM_DATA") or os.path.dirname(os.path.abspath(__file__))


def _sign(key, msg):
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def request(method, key="", query=None, body=b"", now=None, env=os.environ):
    """One signed request to the bucket. Returns (status, body bytes)."""
    endpoint, bucket = env["R2_ENDPOINT"].rstrip("/"), env["R2_BUCKET"]
    host = urllib.parse.urlparse(endpoint).netloc
    path = "/" + bucket + ("/" + urllib.parse.quote(key, safe="/~") if key else "")
    q = "&".join(f"{urllib.parse.quote(k, safe='~')}={urllib.parse.quote(str(v), safe='~')}"
                 for k, v in sorted((query or {}).items()))
    now = now or datetime.datetime.now(datetime.timezone.utc)
    amz, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    ph = hashlib.sha256(body).hexdigest()
    headers = {"host": host, "x-amz-content-sha256": ph, "x-amz-date": amz}
    signed = ";".join(sorted(headers))
    canon = "\n".join([method, path, q, "".join(f"{k}:{headers[k]}\n" for k in sorted(headers)), signed, ph])
    scope = f"{day}/auto/s3/aws4_request"
    sts = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canon.encode()).hexdigest()])
    k = _sign(_sign(_sign(_sign(("AWS4" + env["R2_SECRET_ACCESS_KEY"]).encode(), day), "auto"), "s3"), "aws4_request")
    sig = hmac.new(k, sts.encode(), hashlib.sha256).hexdigest()
    headers["authorization"] = (f"AWS4-HMAC-SHA256 Credential={env['R2_ACCESS_KEY_ID']}/{scope}, "
                                f"SignedHeaders={signed}, Signature={sig}")
    req = urllib.request.Request(endpoint + path + ("?" + q if q else ""), data=body if method == "PUT" else None,
                                 method=method, headers={k: v for k, v in headers.items() if k != "host"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def listing(prefix=""):
    out, token = [], None
    while True:
        q = {"list-type": "2", "prefix": prefix}
        if token:
            q["continuation-token"] = token
        st, body = request("GET", query=q)
        if st != 200:
            raise RuntimeError(f"list failed ({st})")
        root = ET.fromstring(body)
        ns = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
        for c in root.findall(f"{ns}Contents"):
            out.append((c.find(f"{ns}Key").text, c.find(f"{ns}LastModified").text, int(c.find(f"{ns}Size").text)))
        if root.findtext(f"{ns}IsTruncated") != "true":
            return out
        token = root.findtext(f"{ns}NextContinuationToken")


def put_file(key, path, gz=False):
    if gz:
        with tempfile.NamedTemporaryFile(suffix=".gz", delete=False) as t:
            with open(path, "rb") as f, gzip.open(t.name, "wb", compresslevel=6) as g:
                shutil.copyfileobj(f, g)
            path_to_send = t.name
    else:
        path_to_send = path
    try:
        body = open(path_to_send, "rb").read()
        st, _ = request("PUT", key, body=body)
        if st != 200:
            raise RuntimeError(f"upload of {key} failed ({st})")
        return len(body)
    finally:
        if gz:
            os.remove(path_to_send)


def push():
    sent, size = [], 0
    have = {k for k, _, _ in listing("archive/")}
    newest = {}
    for path in glob.glob(os.path.join(DATA, "backups", "*_ar_*.db")):
        base = os.path.basename(path).rsplit("_ar_", 1)[0]
        if base not in newest or os.path.getmtime(path) > os.path.getmtime(newest[base]):
            newest[base] = path
    day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    for base, path in sorted(newest.items()):
        key = f"backups/{day}/{os.path.basename(path)}.gz"
        size += put_file(key, path, gz=True)
        sent.append(key)
    for path in sorted(glob.glob(os.path.join(DATA, "archive", "decisions-*.jsonl.gz"))):
        key = "archive/" + os.path.basename(path)
        if key not in have:
            size += put_file(key, path)
            sent.append(key)
    # a restore drill on every push: the last backup sent comes back from the bucket, unzips, and opens as a
    # database that passes SQLite's own integrity check
    verified = None
    backups = [k for k in sent if k.startswith("backups/")]
    if backups:
        import sqlite3
        st, body = request("GET", backups[-1])
        if st != 200:
            raise RuntimeError(f"restore check: could not fetch {backups[-1]} ({st})")
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as t:
            t.write(gzip.decompress(body))
        try:
            c = sqlite3.connect(t.name)
            ok = c.execute("PRAGMA integrity_check").fetchone()[0]
            tick = c.execute("SELECT v FROM meta WHERE k='tick'").fetchone()
            c.close()
        finally:
            os.remove(t.name)
        if ok != "ok":
            raise RuntimeError(f"restore check: {backups[-1]} failed the integrity check")
        verified = f"{os.path.basename(backups[-1])} restored and checked, turn {tick[0] if tick else '?'}"
    # yearly backups older than KEEP_DAYS leave the bucket; the archive is kept for good
    cut = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    gone = 0
    for key, _, _ in listing("backups/"):
        if key.split("/")[1] < cut:
            if request("DELETE", key)[0] in (200, 204):
                gone += 1
    return sent, size, gone, verified


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "push"
    need = ["R2_ENDPOINT", "R2_BUCKET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"]
    status = os.path.join(DATA, "offsite-last.txt")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    if any(not os.environ.get(k) for k in need):
        msg = f"{stamp} offsite: not set up (missing {', '.join(k for k in need if not os.environ.get(k))})"
        print(msg)
        if cmd == "push":
            open(status, "w").write(msg + "\n")
        return
    if cmd == "push":
        try:
            sent, size, gone, verified = push()
            msg = f"{stamp} offsite: ok, {len(sent)} files ({size / 1e6:.1f} MB) sent, {gone} old backups removed"
            if verified:
                msg += f"; restore check passed ({verified})"
        except Exception as e:   # the message names no key and no address
            msg = f"{stamp} offsite: FAILED ({type(e).__name__}: {str(e)[:120]})"
        print(msg)
        open(status, "w").write(msg + "\n")
    elif cmd == "list":
        for k, t, s in listing(sys.argv[2] if len(sys.argv) > 2 else ""):
            print(f"{t}  {s:>12,}  {k}")
    elif cmd == "get":
        st, body = request("GET", sys.argv[2])
        if st != 200:
            sys.exit(f"get failed ({st})")
        open(sys.argv[3], "wb").write(body)
        print(f"{sys.argv[2]} -> {sys.argv[3]} ({len(body):,} bytes)")


if __name__ == "__main__":
    main()
