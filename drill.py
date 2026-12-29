#!/usr/bin/env python3
"""Restore drill (30 Dec 2026, outside review B6): prove that the world can be brought back from its offsite copy.

Fetches the newest offsite backup of the running world from R2 (offsite.py), restores it into an isolated folder,
checks it, and carries it two turns forward with the free stand-in minds and the engine code the world runs on.
Nothing touches the running world, its database or its public folder except the one report file.

  python3 drill.py --name <word> --repo <engine code> --out <report.txt> [--live <data>/landnam.db]

Checks, each reported as ok or FAILED:
  1. the newest backup of the live world is found offsite and downloads
  2. it unpacks and SQLite's integrity check passes
  3. it is the same world as the live one (same first events, same world id when the world has one)
  4. its tables load in the engine: beings, tiles, techs, random state
  5. it advances two turns from where it stopped (stand-in minds, no model calls, no cost)
"""
import argparse
import gzip
import os
import shutil
import sqlite3
import subprocess
import sys
import time

ap = argparse.ArgumentParser()
ap.add_argument("--name", required=True)
ap.add_argument("--repo", required=True, help="the engine code the world runs on")
ap.add_argument("--live", default=os.path.join(os.environ.get("LANDNAM_DATA", "."), "landnam.db"))
ap.add_argument("--config", default="", help="the world's config (default: the one stored in the backup)")
ap.add_argument("--out", required=True)
ap.add_argument("--source", default="", help="drill a side world instead: snapshot this database, send it offsite "
                                             "under drills/, then restore it from there (30 Dec: the 4.0 candidate)")
a = ap.parse_args()

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import offsite  # noqa: E402

work = os.path.join(os.path.dirname(os.path.abspath(a.live)), "drill", a.name)
shutil.rmtree(work, ignore_errors=True)
os.makedirs(work)
lines, ok = [f"Restore drill '{a.name}', {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}", ""], True


def check(label, good, detail=""):
    global ok
    ok = ok and good
    lines.append(f"{'ok    ' if good else 'FAILED'} {label}" + (f": {detail}" if detail else ""))
    return good


def finish():
    lines.append("")
    lines.append("RESULT: " + ("PASSED" if ok else "FAILED"))
    tmp = a.out + ".tmp"
    open(tmp, "w").write("\n".join(lines) + "\n")
    os.replace(tmp, a.out)
    sys.exit(0 if ok else 1)


if a.source:
    import tempfile
    snap = os.path.join(work, "snapshot.db")
    s_ = sqlite3.connect(f"file:{a.source}?mode=ro", uri=True)
    d_ = sqlite3.connect(snap)
    s_.backup(d_)
    d_.close()
    s_.close()
    a.live = a.source
    key = f"drills/{a.name}/{os.path.splitext(os.path.basename(a.source))[0]}.db.gz"
    try:
        n = offsite.put_file(key, snap, gz=True)
        check("snapshot sent offsite", True, f"{key}, {n:,} bytes")
    except Exception as e:  # noqa: BLE001
        check("snapshot sent offsite", False, str(e)[:200])
        finish()
    os.remove(snap)
base = os.path.splitext(os.path.basename(a.live))[0]
try:
    keys = ([key] if a.source else
            sorted((k for k, _, _ in offsite.listing("backups/") if os.path.basename(k).startswith(base + "-turn")),
                   key=lambda k: (k.split("/")[1], k)))
except Exception as e:  # noqa: BLE001
    keys = []
    check("list offsite backups", False, str(e)[:200])
    finish()
if not check("newest offsite backup found", bool(keys), keys[-1] if keys else "none"):
    finish()
key = keys[-1]
st, body = offsite.request("GET", key)
if not check("download", st == 200, f"{len(body):,} bytes"):
    finish()
db = os.path.join(work, "restored.db")
try:
    open(db, "wb").write(gzip.decompress(body))
    c = sqlite3.connect(db)
    res = c.execute("PRAGMA integrity_check").fetchone()[0]
    check("unpacks; integrity check", res == "ok", res)
except Exception as e:  # noqa: BLE001
    check("unpacks; integrity check", False, str(e)[:200])
    finish()
tick = int(c.execute("SELECT v FROM meta WHERE k='tick'").fetchone()[0])
lines.append(f"       backup is at turn {tick}")
if os.path.exists(a.live):
    live = sqlite3.connect(f"file:{a.live}?mode=ro", uri=True)
    q = "SELECT tick,kind,text FROM events ORDER BY rowid LIMIT 5"
    check("same world as the live one (first events)", c.execute(q).fetchall() == live.execute(q).fetchall())
    try:
        w1 = c.execute("SELECT v FROM manifest WHERE k='world_id'").fetchone()
        w2 = live.execute("SELECT v FROM manifest WHERE k='world_id'").fetchone()
        if w1 or w2:
            check("same world id", w1 == w2, f"{w1 and w1[0]} / {w2 and w2[0]}")
    except sqlite3.Error:
        lines.append("       (no world id: a world from before 30 Dec)")
    lt = int(live.execute("SELECT v FROM meta WHERE k='tick'").fetchone()[0])
    lines.append(f"       live world is at turn {lt} ({lt - tick} turns after the backup)")
    live.close()
n = dict(c.execute("SELECT 'beings', COUNT(*) FROM agents WHERE alive=1 UNION ALL SELECT 'tiles', COUNT(*) FROM tiles "
                   "UNION ALL SELECT 'decisions', COUNT(*) FROM decisions"))
has_rng = c.execute("SELECT COUNT(*) FROM meta WHERE k='rng'").fetchone()[0] == 1
check("record present", n.get("beings", 0) > 0 and n.get("tiles", 0) > 0 and has_rng,
      f"{n.get('beings')} alive, {n.get('tiles')} tiles, {n.get('decisions')} decisions, random state {'kept' if has_rng else 'MISSING'}")
cfg = a.config
if not cfg:
    import json
    cfg = os.path.join(work, "config.toml")
    stored = json.loads(c.execute("SELECT v FROM meta WHERE k='config'").fetchone()[0])

    def toml(d, pre=""):
        out, sub = [], []
        for k, v in d.items():
            if isinstance(v, dict):
                sub.append((k, v))
            else:
                out.append(f"{k} = {json.dumps(v)}")
        text = (f"[{pre}]\n" if pre and out else "") + "\n".join(out) + ("\n" if out else "")
        for k, v in sub:
            text += "\n" + toml(v, f"{pre}.{k}" if pre else k)
        return text
    open(cfg, "w").write(toml(stored))
c.close()
copy = os.path.join(work, "advance.db")
shutil.copy(db, copy)
env = dict(os.environ, LANDNAM_EXPORT_DIR="")
r = subprocess.run([sys.executable, os.path.join(a.repo, "run.py"), "--mock", "--ticks", "2", "--config", cfg,
                    "--db", copy], cwd=work, env=env, capture_output=True, text=True, timeout=900)
after = int(sqlite3.connect(copy).execute("SELECT v FROM meta WHERE k='tick'").fetchone()[0]) if os.path.exists(copy) else -1
check("advances two turns from where it stopped", r.returncode == 0 and after == tick + 2,
      f"turn {tick} -> {after}" + ("" if r.returncode == 0 else f"; {(r.stderr or r.stdout)[-300:]}"))
shutil.rmtree(work, ignore_errors=True)  # the drill keeps nothing but its report
finish()
