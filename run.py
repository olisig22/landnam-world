#!/usr/bin/env python3
"""Run the world. It is built to run indefinitely and to pick up exactly where it stopped.

  python3 run.py --mock --ticks 300        # free test run with rule-based stand-in minds
  python3 run.py                           # real run, forever, using config.toml
  python3 run.py --ticks 100               # real run, 100 turns then stop

While running it: waits (instead of harming the world) when a model cannot be reached, pauses until
midnight UTC when the daily budget is used up, and keeps rolling yearly backups in ./backups.
"""
import argparse
import datetime
import glob
import json
import os
import sqlite3
import sys
import time
import traceback
try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11: pip install tomli
    import tomli as tomllib

from landnam import live
from landnam.engine import Engine, Outage

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="config.toml")
ap.add_argument("--db", default="landnam.db")
ap.add_argument("--ticks", type=int, default=0, help="stop after this many turns (0 = run forever)")
ap.add_argument("--mock", action="store_true", help="replace every model with the free stand-in")
args = ap.parse_args()

with open(args.config, "rb") as f:
    cfg = tomllib.load(f)
sim = cfg.get("sim", {})
# 30 Dec: LANDNAM_STANDIN_MINDS=1 (launch rehearsals only) uses the free stand-in minds but keeps pace and start time
standin = args.mock or bool(os.environ.get("LANDNAM_STANDIN_MINDS"))
eng = Engine(cfg, args.db, force_mock=standin)
if os.environ.get("LANDNAM_TEST_BREAK") and args.mock:   # tests only: break one turn half way (turn:action)
    _bt, _ba = (int(x) for x in os.environ["LANDNAM_TEST_BREAK"].split(":"))
    _apply, _n = Engine.apply, {"k": 0, "done": False}

    def _broken(self, being, dec):
        if self.tick == _bt and not _n["done"]:
            _n["k"] += 1
            if _n["k"] == _ba:
                _n["done"] = True
                raise RuntimeError(f"broken on purpose at turn {_bt}, action {_ba}")
        return _apply(self, being, dec)
    Engine.apply = _broken
pause = 0 if args.mock else float(sim.get("tick_seconds", 30))
max_calls = int(sim.get("max_calls", 0))
day_calls_cap = 0 if args.mock else int(sim.get("max_calls_per_day", 0))
day_tokens_cap = 0 if args.mock else int(sim.get("max_tokens_per_day", 0))
backup_years = int(sim.get("backup_every_years", 1))
backup_keep = int(sim.get("backup_keep", 3))
pause_file = sim.get("pause_file", "")
# Guards: conditions under which the world stops by itself and says why, instead of quietly going wrong.
guard = cfg.get("guard", {})
min_pop = 0 if args.mock else int(guard.get("min_population", 0))
max_cost_day = 0 if args.mock else float(guard.get("max_cost_per_day", 0))
halt_file = guard.get("halt_file", "HALTED")  # written when a guard trips; the keeper deletes it to carry on
export_dir = os.environ.get("LANDNAM_EXPORT_DIR") or sim.get("export_dir", "")
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "index.html")
seen = set()


def today():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def usage_now():
    return (sum(m.calls for m in eng.clients.values()),
            sum(m.tokens_in + m.tokens_out for m in eng.clients.values()))


def cost_now():
    return sum(m.cost() for m in eng.clients.values())


def meta(k, default=""):
    r = eng.db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else default


def set_meta(**kw):
    for k, v in kw.items():
        eng.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))
    eng.db.commit()


def backup():
    os.makedirs("backups", exist_ok=True)
    base = os.path.splitext(os.path.basename(args.db))[0]
    dst = os.path.join("backups", f"{base}_ar_{eng.year() - 1:04d}.db")
    out = sqlite3.connect(dst)
    eng.db.backup(out)
    out.close()
    for old in sorted(glob.glob(os.path.join("backups", f"{base}_ar_*.db")))[:-backup_keep]:
        os.remove(old)
    print(f"backup: {dst}", flush=True)


def publish():
    """Write the live page as plain files, if an export folder is set. Never lets a web problem stop the world."""
    if not export_dir:
        return
    try:
        live.export(args.db, export_dir, WEB, seen)
    except Exception:
        traceback.print_exc()


publish()  # the page exists from the first second, also while the world waits for a model
day, day_calls, day_tokens = meta("day"), int(meta("day_calls", 0) or 0), int(meta("day_tokens", 0) or 0)
day_cost = float(meta("day_cost", 0) or 0)
if day != today():
    day, day_calls, day_tokens, day_cost = today(), 0, 0, 0.0
done, wait, crashes, outage_since = 0, 60, 0, 0
recent_costs = json.loads(meta("recent_costs", "[]") or "[]")  # 30 Dec: kept across restarts
turn_cost = max(recent_costs, default=0.0)
print(f"Landnám {eng.cfg.get('world', {}).get('name', '')}: turn {eng.tick}, year {eng.year()}, "
      f"{len(eng.alive())} alive. Mode {eng.mode}.", flush=True)
try:
    while not args.ticks or done < args.ticks:
        if day != today():
            day, day_calls, day_tokens, day_cost = today(), 0, 0, 0.0
        start_at = str(sim.get("start_at", "") or "")
        if start_at and eng.tick == 0 and not args.mock:  # stand-in test runs do not wait
            # 30 Dec (verification): a new world takes its first turn at its set time, not when the server starts it
            t0 = datetime.datetime.fromisoformat(start_at.replace("Z", "+00:00")).timestamp()
            if time.time() < t0:
                eng.set_status("The world starts at " + time.strftime("%H:%M UTC on %d %B %Y", time.gmtime(t0)) + ".")
                publish()
                time.sleep(max(1, min(30, t0 - time.time())))
                continue
        if os.path.exists(halt_file):
            eng.set_status("The world has stopped itself and waits for its keeper: " + open(halt_file).read().strip()[:200])
            publish()
            time.sleep(60)
            continue
        # 30 Dec (outside review): the cap is kept, not just checked: a turn starts only if one more turn like the
        # dearest of the last ones still fits under it.
        if max_cost_day and day_cost + turn_cost >= max_cost_day:
            eng.set_status(f"Today's spending limit for model calls (${max_cost_day:.0f}) is reached. "
                           "The world carries on at midnight (UTC).")
            publish()
            time.sleep(60)
            continue
        if (day_calls_cap and day_calls >= day_calls_cap) or (day_tokens_cap and day_tokens >= day_tokens_cap):
            eng.set_status("The daily budget of model calls is used up. The world carries on at midnight (UTC).")
            publish()
            time.sleep(60)
            continue
        if pause_file and os.path.exists(pause_file):
            eng.set_status("The world is paused by its keeper.")
            time.sleep(15)
            continue
        t0, (c0, k0), d0 = time.time(), usage_now(), cost_now()

        def account():
            """Count what this attempt cost against today's limits, whether the turn finished or not."""
            global day_calls, day_tokens, day_cost, turn_cost
            c1, k1 = usage_now()
            spent = cost_now() - d0
            day_calls, day_tokens, day_cost = day_calls + c1 - c0, day_tokens + k1 - k0, day_cost + spent
            recent_costs.append(round(spent, 6))
            del recent_costs[:-20]
            turn_cost = max(recent_costs)
            set_meta(recent_costs=json.dumps(recent_costs))
            set_meta(day=day, day_calls=day_calls, day_tokens=day_tokens, day_cost=round(day_cost, 4))
        try:
            eng.step()
            seen = {r[0] for r in eng.db.execute("SELECT DISTINCT actor FROM events WHERE tick=?", (eng.tick,)) if r[0]}
            wait, crashes, outage_since = 60, 0, 0
        except Outage as e:
            print(f"outage: {e}; waiting {wait}s", flush=True)
            outage_since = outage_since or time.time()
            mins = int((time.time() - outage_since) / 60)
            since = datetime.datetime.fromtimestamp(outage_since, datetime.timezone.utc).strftime("%H:%M UTC")
            if "gpu busy" in str(e):  # the shared graphics card is doing other work; nobody loses a turn
                eng.set_status(f"The world rests: the graphics card it shares is busy with other work. Resting since {since} ({mins} min).")
            else:
                eng.set_status(f"The world is waiting: a model is not answering ({e}). Waiting since {since} ({mins} min); trying again shortly.")
            account()
            publish()
            time.sleep(wait)
            wait = min(300, wait * 2)  # 17 Dec: at most 5 min between tries, so a topped-up account is picked up soon
            continue
        except Exception:
            crashes += 1
            traceback.print_exc()
            # A turn that broke half way must not stay half done in memory: drop everything not yet saved and
            # load the world again from its last whole turn, then try that turn afresh.
            try:
                eng.db.rollback()
                account()
            except Exception:
                traceback.print_exc()
            eng.db.close()
            eng = Engine(cfg, args.db, force_mock=standin)
            print(f"reloaded from the last whole turn ({eng.tick})", flush=True)
            if crashes >= 20:
                eng.set_status("The engine stopped after a repeated error.")
                sys.exit(1)
            eng.set_status("An engine error; trying again.")
            publish()
            time.sleep(0 if args.mock else 30)
            continue
        publish()
        account()
        c1 = usage_now()[0]
        done += 1
        alive = eng.alive()
        if done % (100 if args.mock else 1) == 0:
            pop = {}
            for a in alive:
                pop[a.model] = pop.get(a.model, 0) + 1
            print(f"year {eng.year():3d} turn {eng.tick:6d}  alive {len(alive):3d}  {pop}  land {len(eng.tiles)}  "
                  f"techs {len(eng.techs)}  gen {max([a.gen for a in alive], default=0)}  calls today {day_calls}",
                  flush=True)
        if min_pop and len(alive) < min_pop:
            with open(halt_file, "w") as f:
                f.write(f"fewer than {min_pop} beings are alive ({len(alive)}) at turn {eng.tick}, year {eng.year()}.")
            print(f"guard: population {len(alive)} below {min_pop}; halting", flush=True)
        if backup_years and not args.mock and eng.tick % (eng.Y() * backup_years) == 0:
            backup()
        if max_calls and c1 >= max_calls:
            print(f"Stopping: reached max_calls ({max_calls}).")
            break
        time.sleep(max(0.0, pause - (time.time() - t0)))
except KeyboardInterrupt:
    print("Stopped.")
