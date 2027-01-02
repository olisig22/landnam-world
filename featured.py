#!/usr/bin/env python3
"""Picks one living being a day for the front page of landnam.world and writes featured.json beside state.json.

The kinds take turns (day 1 one kind, day 2 the next, ...), so no model is shown more often than another. Within a
kind, the being with the most to tell is chosen: things found out, groups, children, age. Only what the world itself
recorded is written: name, kind, the model behind it, its body, the last lines of its life, and the last thing it gave
as its intent, word for word. Run it as often as you like; it changes its pick once a day (UTC).

  python featured.py --state <dir>/state.json [--out <dir>/featured.json] [--world "second test world"]
"""
import argparse
import json
import os
import re
import time


def score(a):
    life = a.get("life") or []
    return (sum("Found how to make" in l for l in life) * 3 + len(a.get("techs") or []) + len(a.get("children") or []) * 2
            + (2 if a.get("tribe") else 0) + min(len(life), 8) * 0.2 + (a.get("age") or 0) / 10000)


def pick(S, day):
    alive = [a for a in S.get("agents") or [] if a.get("alive")]
    kinds = [k for k in (S.get("models") or {}) if any(a.get("model") == k for a in alive)]
    if not kinds:
        return None
    k = kinds[day % len(kinds)]
    return max((a for a in alive if a.get("model") == k), key=score)


def clean(text):
    return re.sub(r"^\[t\d+\]\s*", "", str(text or "")).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=os.path.join(os.environ.get("LANDNAM_EXPORT_DIR", "."), "state.json"))
    ap.add_argument("--out", default="")
    ap.add_argument("--world", default=os.environ.get("LANDNAM_WORLD_LABEL", "the test world"))
    a = ap.parse_args()
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.state)), "featured.json")
    S = json.load(open(a.state, encoding="utf-8"))
    day = int(time.time() // 86400)
    # The moment of the day (moments.py) travels inside featured.json: it is the one file landnam.world may read
    # from this server without signing in.
    mp = os.path.join(os.path.dirname(out), "moments.json")
    try:
        moments = json.load(open(mp, encoding="utf-8")) if os.path.exists(mp) else None
    except ValueError:
        moments = None
    # The pulse: which world runs, at which turn, and when it last took one. landnam.world reads it to say whether
    # the world is really running (the opening on 1 January waits for it), refreshed on every run of this script.
    pulse = {"world": a.world, "world_id": S.get("world_id", ""), "engine": S.get("version", ""),
             "config": S.get("config_hash", ""), "code": S.get("code", ""),
             "prompt": S.get("prompt_hash", ""), "tick": S.get("tick", 0),
             "heartbeat": S.get("heartbeat", 0), "tick_seconds": S.get("tick_seconds", 0),
             "status": (S.get("status") or "")[:200], "at": int(time.time())}
    if os.path.exists(out):
        try:
            f = json.load(open(out, encoding="utf-8"))
            if f.get("day") == day:
                if moments and (f.get("moments") or {}).get("day") != moments.get("day"):
                    f["moments"] = moments
                f["pulse"] = pulse
                f["more"] = fill(S, f)
                tmp = out + ".tmp"
                json.dump(f, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
                os.replace(tmp, out)
                return
        except ValueError:
            pass
    b = pick(S, day)
    if not b:
        return
    f = dict(card(S, b), day=day, date=time.strftime("%Y-%m-%d", time.gmtime()), world=a.world, pulse=pulse)
    if moments:
        f["moments"] = moments
    f["more"] = more(S)
    tmp = out + ".tmp"
    json.dump(f, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, out)


def more(S):
    """"Another one" on the front page: the most eventful living being of each kind, today, and for a kind that
    has died out its last being, marked gone, so the front page still shows all nine."""
    alive = [x for x in S.get("agents") or [] if x.get("alive")]
    out = [card(S, max((x for x in alive if x.get("model") == k), key=score))
           for k in (S.get("models") or {}) if any(x.get("model") == k for x in alive)]
    return out + gone(S, {"more": out})


def fill(S, f):
    """Keep today's picks, but follow a kind's state through the day: one that has died out shows its last being
    (gone), and one that has come back (newcomers after a die-out) gets its most eventful living being at once."""
    alive = [x for x in S.get("agents") or [] if x.get("alive")]
    live_kinds = {x.get("kind") for x in alive}
    keep = [m for m in f.get("more") or [] if not m.get("gone") and m.get("kind") in live_kinds]
    have = {m.get("kind") for m in keep}
    for k in (S.get("models") or {}):
        mine = [x for x in alive if x.get("model") == k]
        if mine and mine[0].get("kind") not in have:
            keep.append(card(S, max(mine, key=score)))
    return keep + gone(S, {"more": keep, "kind": f.get("kind")})


def gone(S, f):
    """The last being of each kind with no one left alive (newest death), unless the front page already has that kind."""
    agents = S.get("agents") or []
    have = {m.get("kind") for m in f.get("more") or [] if not m.get("gone")} | {f.get("kind")}
    out = []
    for k in (S.get("models") or {}):
        mine = [x for x in agents if x.get("model") == k]
        if not mine or any(x.get("alive") for x in mine):
            continue
        last = max(mine, key=lambda x: (x.get("died") or 0, x.get("id") or 0))
        c = card(S, last)
        if c.get("kind") in have:
            continue
        c.update(gone=True, died_turn=last.get("died"))
        out.append(c)
    return out


def card(S, b):
    m = (S.get("models") or {}).get(b["model"], {})
    Y = int(S.get("year_length") or 120)
    words = {v: k for k, v in (S.get("words") or {}).items() if v}
    intent = clean((b.get("thoughts") or [""])[-1])
    t = re.match(r"^\[t(\d+)\]", str((b.get("thoughts") or [""])[-1]))
    turn = int(t.group(1)) if t else S.get("tick", 0)
    return {
        "id": b.get("id"), "kind_no": list(S.get("models") or {}).index(b["model"]) if b.get("model") in (S.get("models") or {}) else None,
        "name": b["name"], "kind": b.get("kind") or m.get("people"), "model": b.get("mind") or m.get("model"),
        "look": b.get("look") or {}, "age_years": round((b.get("age") or 0) / Y, 1), "group": b.get("tribe") or "",
        "life": [re.sub(r"^\[[^\]]*\]\s*", "", l) for l in (b.get("life") or [])[-4:]],
        "intent": intent, "intent_when": f"year {max(0, turn - 1) // Y + 1}, turn {turn}",
        "words": {w: plain for w, plain in words.items() if re.search(rf"\b{re.escape(w)}\b", intent + " ".join(b.get("life") or []))},
    }


if __name__ == "__main__":
    main()
