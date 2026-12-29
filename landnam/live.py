"""Read-only views of a world database, shared by the live server (serve.py) and the static export."""
import json
import os
import sqlite3
import time

BIOMES = ["water", "plains", "forest", "hills", "mountain", "ruins", "saltflat"]
KEEP = ("id", "name", "model", "kind", "tribe", "gen", "parents", "children", "traits", "creed", "goal", "x", "y",
        "energy", "hp", "age", "lifespan", "alive", "inv", "techs", "skills", "notes", "thoughts", "life", "last",
        "born", "died", "cause", "kills", "sick", "mind", "look")


def con(db):
    return sqlite3.connect(f"file:{db}?mode=ro", uri=True)

def state(dbpath):
    """Everything except tiles; cached. Queries are written to stay fast however long the world has run."""
    db = con(dbpath)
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
    out = {
        "name": meta.get("name", "Landnám"), "tick": tick, "version": meta.get("version", ""), "tell_traits": meta.get("tell_traits", "1") != "0",
        "mode": meta.get("mode", "world"), "year_length": int(meta.get("year_length", 120)),
        "winter_length": int(meta.get("winter_length", 30)), "prompt_hash": meta.get("prompt_hash", ""),
        "world_id": meta.get("world_id", ""), "code": meta.get("code", ""), "config_hash": meta.get("config_hash", ""),
        "heartbeat": int(meta.get("heartbeat", 0)), "status": meta.get("status", ""), "now": int(time.time()),
        "tick_seconds": float(meta.get("tick_seconds", 30)),
        "models": json.loads(meta.get("models", "{}")), "usage": json.loads(meta.get("usage", "{}")),
        "agents": agents, "acts": ws.get("acts", {}), "causes": ws.get("causes", {}), "opps": ws.get("opps", {}),
        "drought": ws.get("drought"), "hazards": {k: ws.get(k) for k in ("ash", "flood", "quake") if ws.get(k)}, "cap_hits": ws.get("cap_hits", 0), "tried": ws.get("tried", {}), "today": {"cost": float(meta.get("day_cost", 0) or 0), "calls": int(meta.get("day_calls", 0) or 0), "guard": (json.loads(meta.get("config", "{}")) if meta.get("config", "").startswith("{") else {}).get("guard", {})}, "discovery": discovery(db, json.loads(meta.get("models", "{}")), ws.get("made", {})), "words": ws.get("words", {}),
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


def discovery(db, models, made):
    """Measures of how each people goes about finding things out. Clumsy tries are left out of every rate,
    since they say nothing about the being's choices or the rules."""
    out = {}
    try:
        rows = db.execute("SELECT model,outcome,first_in_world,seen_before,knew,use FROM attempts").fetchall()
        learned = db.execute("SELECT agent,model,recipe,source,tick FROM learned").fetchall()
        did = {(r[0], r[1]) for r in db.execute("SELECT agent,result FROM attempts WHERE outcome='made'")}
    except sqlite3.OperationalError:
        return out
    for k in models:
        r = [x for x in rows if x[0] == k]
        real = [x for x in r if x[1] != "spoiled"]
        fresh = [x for x in real if not x[3] and not x[4]]         # a pairing this being had not seen the result of
        again = [x for x in real if x[3] in ("nothing", "unfit")]   # tried again though it had already seen it fail
        out[k] = {"tries": len(r), "spoiled": len(r) - len(real), "real": len(real),
                  "unfit": sum(1 for x in real if x[1] == "unfit"),
                  "found": sum(1 for x in real if x[2]), "useful": sum(1 for x in real if x[2] and x[5]),
                  "fresh": len(fresh), "again": len(again),
                  "taught": sum(1 for x in learned if x[1] == k and x[3] == "taught"),
                  # of the recipes a being was taught, how many it went on to make itself
                  "taught_made": sum(1 for x in learned if x[1] == k and x[3] == "taught"
                                     and (x[0], made.get(x[2], {}).get("name")) in did)}
    return out


def tiles(dbpath, since):
    """Only tiles changed after turn `since` (the page keeps the rest), so the payload stays small."""
    db = con(dbpath)
    rows = [[x, y, BIOMES.index(b), food, st or "", txt or "", stock if stock and stock != "{}" else ""]
            for x, y, b, food, st, txt, stock in
            db.execute("SELECT x,y,biome,food,structure,text,stock FROM tiles WHERE upd > ?", (since,))]
    db.close()
    return rows


def being(dbpath, i):
    db = con(dbpath)
    rows = db.execute("SELECT id,tick,kind,actor,x,y,text FROM events WHERE actor=? ORDER BY id DESC LIMIT 300",
                      (i,)).fetchall()
    db.close()
    return {"events": rows}


def export(dbpath, outdir, web_index, touched=()):
    """Write the live page as plain files (index.html, state.json, being/<id>.json) into a folder that a
    web server already serves. No second program and no proxy rule are needed then."""
    os.makedirs(os.path.join(outdir, "being"), exist_ok=True)

    def put(name, data):
        tmp = os.path.join(outdir, name + ".tmp")
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, os.path.join(outdir, name))  # readers never see a half-written file

    import hashlib
    with open(web_index, "rb") as f:
        page = f.read()
    build = hashlib.sha1(page).hexdigest()[:10]  # lets an open or cached page notice that a newer one exists
    st = state(dbpath)
    st["page"] = build
    st["tiles"] = tiles(dbpath, -1)
    from .pubfilter import scrub  # 29 Dec: what the page shows passes the publication filter; the record is untouched
    put("state.json", json.dumps(scrub(st), separators=(",", ":")).encode())
    for i in touched:
        put(os.path.join("being", f"{i}.json"), json.dumps(scrub(being(dbpath, i)), separators=(",", ":")).encode())
    put("index.html", page.replace(b"__BUILD__", build.encode()))
