#!/usr/bin/env python3
"""Everything a side world recorded, as one gzipped JSON-lines file, for outside review (17 Dec 2026).

  python3 sideexport.py --db side.db --out side-<name>-full.jsonl.gz

One JSON object per line, each with a "type":
  meta      the world's settings, version, usage and counters (one line)
  agent     every being that ever lived, with its full record
  event     everything the world logged (births, deaths, firsts, speech, gifts, fights...)
  act       every act between beings (who did what to whom)
  attempt   every try at working things together, and what came of it
  tech      every made thing, idea and custom
  promise   every promise and how it ended
  decision  every turn a being was asked: the whole text it was shown ("obs") and its whole answer ("raw")
  saga      the chronicler's yearly summaries
Long texts are stored compressed in the database; here they are written out in full.
"""
import argparse
import base64
import gzip
import json
import sqlite3
import zlib


def unpack(text):
    return zlib.decompress(base64.b64decode(text[2:])).decode() if text and text.startswith("z:") else (text or "")


def maybe_json(v):
    try:
        return json.loads(v)
    except Exception:
        return v


ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True)
ap.add_argument("--out", required=True)
args = ap.parse_args()
db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
db.row_factory = sqlite3.Row
tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def rows(sql):
    try:
        return db.execute(sql)
    except sqlite3.Error:
        return []


with gzip.open(args.out, "wt", encoding="utf-8") as f:
    w = lambda o: f.write(json.dumps(o, ensure_ascii=False) + "\n")  # noqa: E731
    meta = {k: maybe_json(v) for k, v in rows("SELECT k, v FROM meta")}
    meta.pop("system_prompt", None)

    def scrub(o):  # no secret can ride along: values under any key naming a key, token or secret are dropped
        if isinstance(o, dict):
            # 30 Dec (review B2): only real secrets go; settings such as max_tokens, api_key_env stay
            return {k: ("(removed)" if (any(x in k.lower() for x in ("api_key", "secret", "password", "webhook"))
                                        or k.lower() in ("key", "token", "auth", "authorization"))
                        and not k.endswith("_env")
                        else scrub(v)) for k, v in o.items()}
        return [scrub(v) for v in o] if isinstance(o, list) else o
    meta = scrub(meta)
    w({"type": "meta", **meta})
    for r in rows("SELECT id, alive, data FROM agents ORDER BY id"):
        w({"type": "agent", "id": r["id"], "alive": r["alive"], **maybe_json(r["data"])})
    for t, kind in (("events", "event"), ("acts", "act"), ("attempts", "attempt")):
        if t in tables:
            for r in rows(f"SELECT * FROM {t} ORDER BY id"):
                w({"type": kind, **{k: maybe_json(r[k]) if k == "data" else r[k] for k in r.keys()}})
    for t, kind in (("techs", "tech"), ("promises", "promise")):
        if t in tables:
            for r in rows(f"SELECT id, data FROM {t} ORDER BY id"):
                w({"type": kind, "id": r["id"], **maybe_json(r["data"])})
    for t, kind in (("manifest", "manifest"),):
        if t in tables:
            w({"type": kind, **{r[0]: r[1] for r in rows("SELECT k, v FROM manifest")}})
    if "settings_log" in tables:
        for r in rows("SELECT * FROM settings_log ORDER BY rowid"):
            w({"type": "settings", **{k: scrub(maybe_json(r[k])) if k == "config" else r[k] for k in r.keys()}})
    if "learned" in tables:
        for r in rows("SELECT * FROM learned ORDER BY rowid"):
            w({"type": "learned", **{k: r[k] for k in r.keys()}})
    if "decisions" in tables:
        extra = [x[1] for x in db.execute("PRAGMA table_info(decisions)")  # every provenance column there is
                 if x[1] not in ("tick", "agent", "model", "planned", "raw", "obs")]
        for r in rows("SELECT tick, agent, model, planned, raw, obs" + "".join(", " + c for c in extra)
                      + " FROM decisions ORDER BY rowid"):
            w({"type": "decision", "tick": r["tick"], "agent": r["agent"], "mind": r["model"], "planned": r["planned"],
               **{c: r[c] for c in extra}, "obs": unpack(r["obs"]), "raw": unpack(r["raw"])})
    if "saga" in tables:
        for r in rows("SELECT tick, text FROM saga ORDER BY tick"):
            w({"type": "saga", "tick": r["tick"], "text": r["text"]})
