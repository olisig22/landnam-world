#!/usr/bin/env python3
"""Posts from the world to X. Standard library only.

What it posts: at most one post a day. A post planned for today in marketing/x-queue.json goes first (notes on how
the world is being built, written ahead and kept in git so anyone can read them). Otherwise, about one thing that the world itself recorded as a first, a kind dying
out, or the keeper stepping in. The words come from the world's own record; nothing is invented, no being is
said to think or feel, and no kind is ranked. If nothing new of that sort has happened, nothing is posted.

  python xpost.py preview --state <dir>/state.json        what would go out next (posts nothing)
  python xpost.py run     --state <dir>/state.json --log data/xposts.json
  python xpost.py auth                                    once, on your own computer: lets the app post as an account

Safety:
  - `run` posts only when X_LIVE=1 is set; otherwise it writes what it would have posted to the log ("dry").
  - A file named X_STOP beside the log stops everything.
  - Keys are read from the environment: X_API_KEY, X_API_SECRET (the app), X_ACCESS_TOKEN, X_ACCESS_SECRET (the account).
"""
import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("X_API_BASE", "https://api.x.com")  # overridden only in tests
LIMIT = 280
BANNED = re.compile(r"\b(best|smartest|smarter|dumbest|conscious|sentient|feels?|felt|wins?|winner|loser|beats?)\b", re.I)


# ---------------------------------------------------------------- OAuth 1.0a
def _q(s):
    return urllib.parse.quote(str(s), safe="~")


def _header(method, url, key, secret, token="", token_secret="", extra=None):
    oauth = {"oauth_consumer_key": key, "oauth_nonce": secrets.token_hex(16), "oauth_signature_method": "HMAC-SHA1",
             "oauth_timestamp": str(int(time.time())), "oauth_version": "1.0"}
    if token:
        oauth["oauth_token"] = token
    params = {**oauth, **(extra or {})}
    base = "&".join([method.upper(), _q(url), _q("&".join(f"{_q(k)}={_q(v)}" for k, v in sorted(params.items())))])
    sig = hmac.new(f"{_q(secret)}&{_q(token_secret)}".encode(), base.encode(), hashlib.sha1).digest()
    oauth["oauth_signature"] = base64.b64encode(sig).decode()
    return "OAuth " + ", ".join(f'{_q(k)}="{_q(v)}"' for k, v in sorted(oauth.items()))


def _call(method, url, auth, body=None, form=None):
    headers, data = {"Authorization": auth}, None
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    elif form is not None:
        data, headers["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"X API {e.code}: {e.read().decode(errors='replace')[:300]}") from None


def post(text):
    k, s, t, ts = (os.environ.get(n, "") for n in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET"))
    if not all((k, s, t, ts)):
        raise RuntimeError("X keys are not all set")
    url = API + "/2/tweets"
    return json.loads(_call("POST", url, _header("POST", url, k, s, t, ts), body={"text": text}))["data"]["id"]


def auth():
    """PIN flow: the account that is logged in when the address is opened becomes the one the app may post as."""
    print("This gives the app leave to post as ONE X account: the one you are logged in to in your browser.\n"
          "Log in to that account first (for Landnám: @landnamworld).\n")
    key = getpass.getpass("App API key (hidden): ").strip()
    secret = getpass.getpass("App API secret (hidden): ").strip()
    url = API + "/oauth/request_token"
    r = dict(urllib.parse.parse_qsl(_call("POST", url, _header("POST", url, key, secret, extra={"oauth_callback": "oob"}),
                                          form={"oauth_callback": "oob"})))
    print("\nOpen this address, approve, and copy the number it shows:\n\n  "
          f"{API}/oauth/authorize?oauth_token={r['oauth_token']}\n")
    pin = input("Number (PIN): ").strip()
    url = API + "/oauth/access_token"
    a = dict(urllib.parse.parse_qsl(_call("POST", url, _header("POST", url, key, secret, r["oauth_token"], r["oauth_token_secret"],
                                                               extra={"oauth_verifier": pin}), form={"oauth_verifier": pin})))
    print(f"\nApproved for @{a.get('screen_name', '?')}. Put these two lines in the .env on the server "
          "(never in git, never in a chat):\n")
    print(f"X_ACCESS_TOKEN={a['oauth_token']}\nX_ACCESS_SECRET={a['oauth_token_secret']}\n")


# ---------------------------------------------------------------- what to say
WORTH = ("milestone", "extinct", "intervention")


def candidates(S):
    seen, out = set(), []
    for e in list(S.get("milestones") or []) + list(S.get("news") or []):
        if e[2] in WORTH and e[0] not in seen:
            seen.add(e[0])
            out.append(e)
    return sorted(out, key=lambda e: e[1])


def gloss(text, words):
    """The world's own words for food, wood and so on mean nothing to a reader: say once what each one is."""
    plain = {"food": "food", "wood": "wood", "stone": "stone", "ore": "ore", "salt": "salt", "water": "water", "plains": "open land",
             "forest": "overgrown land", "hills": "rough land", "mountain": "high land", "saltflat": "salt land"}
    for k, alias in (words or {}).items():
        if alias and k in plain:
            text = re.sub(rf"\b{re.escape(alias)}\b(?! \()", f"{alias} ({plain[k]})", text, count=1)
    return text


def compose(S, e, phase="test", link=""):
    Y = int(S.get("year_length") or 120)
    year = e[1] // Y + 1
    body = re.sub(r"^(FIRST|INTERVENTION): ", "", str(e[6])).strip()
    body = re.sub(r"\b(two|between|of two) (nations|peoples)\b", r"\1 kinds", body)
    body = re.sub(r"more than one (nation|people)\b", "more than one kind", body)
    body = gloss(body, S.get("words"))
    lead = {"milestone": "A first", "extinct": "A kind is gone", "intervention": "The keeper stepped in"}[e[2]]
    head = ("From the closed test world" if phase == "test" else "Landnám") + f", year {year}. {lead}: "
    by = next((a for a in S.get("agents") or [] if a.get("id") == e[3]), None)
    m = (S.get("models") or {}).get((by or {}).get("model"), {})
    tail = f" {by['name']} is of the {m.get('people')}, a kind run by {(by.get('mind') or m.get('model'))}." if by and m.get("people") else ""
    room = LIMIT - (24 if link else 0)
    text = head + body
    if len(text + tail) <= room:
        text += tail
    if len(text) > room:
        text = text[:room - 1].rsplit(" ", 1)[0] + "…"
    if BANNED.search(text):
        return None
    return text + (" " + link if link else "")


def queued(log, path):
    """The planned post for today (UTC), if there is one and it has not gone out."""
    try:
        q = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    sent = {p.get("queue") for p in log}
    today = time.strftime("%Y-%m-%d", time.gmtime())
    for item in q:
        if item.get("date") == today and item.get("id") not in sent and len(item.get("text", "")) <= LIMIT:
            return item
    return None


def pick(S, log, phase, link_base, link_days, min_hours, world=""):
    done = {p["event"] for p in log if p.get("world") == world}
    last = max((p["at"] for p in log if p.get("posted") or p.get("dry")), default=0)
    if time.time() - last < min_hours * 3600:
        return None, "the last post is too recent"
    fresh = [e for e in candidates(S) if e[0] not in done]
    if not fresh:
        return None, "nothing new worth telling"
    order = {"extinct": 0, "intervention": 1, "milestone": 2}
    e = sorted(fresh, key=lambda e: (order[e[2]], -e[1]))[0]
    link = f"{link_base}#event/{e[0]}" if link_base and time.strftime("%a") in link_days else ""
    text = compose(S, e, phase, link)
    if not text:
        return e, "the record's wording is not fit to post; skipped"
    return e, text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["preview", "run", "auth"])
    ap.add_argument("--state", default=os.path.join(os.environ.get("LANDNAM_EXPORT_DIR", "."), "state.json"))
    ap.add_argument("--log", default="xposts.json")
    ap.add_argument("--phase", default=os.environ.get("X_PHASE", "test"), choices=["test", "live"])
    ap.add_argument("--link-base", default=os.environ.get("X_LINK_BASE", ""))
    ap.add_argument("--link-days", default=os.environ.get("X_LINK_DAYS", "Tue,Fri"))
    ap.add_argument("--hour", type=int, default=int(os.environ.get("X_HOUR_UTC", "17")), help="post at or after this hour (UTC)")
    ap.add_argument("--min-hours", type=float, default=20)
    ap.add_argument("--queue", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "marketing", "x-queue.json"))
    ap.add_argument("--world", default="", help="which world this is (the epoch), so a new world's events are new")
    a = ap.parse_args()
    if a.cmd == "auth":
        return auth()
    S = json.load(open(a.state, encoding="utf-8"))
    log = json.load(open(a.log, encoding="utf-8")) if os.path.exists(a.log) else []
    if a.cmd == "preview":
        item = queued(log, a.queue)
        if item:
            print(f"[planned, {len(item['text'])} characters]\n{item['text']}")
            return
        e, text = pick(S, log, a.phase, a.link_base, a.link_days.split(","), 0, a.world)
        print(f"[{len(text)} characters]\n{text}" if e and text and not text.startswith("the ") else f"Nothing to post: {text}")
        return
    if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(a.log)), "X_STOP")):
        return
    if time.gmtime().tm_hour < a.hour:
        return
    last = max((p["at"] for p in log if p.get("posted") or p.get("dry")), default=0)
    item = queued(log, a.queue) if time.time() - last >= a.min_hours * 3600 else None
    if item:
        e, text, entry = None, item["text"], {"at": int(time.time()), "queue": item["id"], "text": item["text"]}
    else:
        e, text = pick(S, log, a.phase, a.link_base, a.link_days.split(","), a.min_hours, a.world)
        if not e:
            return
        entry = {"at": int(time.time()), "world": a.world, "event": e[0], "text": text}
    if text.startswith("the record's wording"):
        entry["skipped"] = True
    elif os.environ.get("X_LIVE") == "1":
        try:
            entry["posted"] = post(text)
        except Exception as ex:  # tell the log, try again at the next run, never crash the caller
            print(time.strftime("%FT%TZ", time.gmtime()), "xpost failed:", ex, file=sys.stderr)
            return
    else:
        entry["dry"] = True
    log.append(entry)
    tmp = a.log + ".tmp"
    json.dump(log, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, a.log)
    print(time.strftime("%FT%TZ", time.gmtime()), "posted" if entry.get("posted") else "dry" if entry.get("dry") else "skipped", text)


if __name__ == "__main__":
    main()
