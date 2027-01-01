#!/usr/bin/env python3
"""Posts from the world to X. Standard library only.

What it posts: at most one post a day. A post planned for today in marketing/x-queue.json goes first (notes on how
the world is being built, written ahead and kept in git so anyone can read them). Otherwise, about one thing that the world itself recorded as a first, a kind dying
out, or the keeper stepping in. The words come from the world's own record; nothing is invented, no being is
said to think or feel, and no kind is ranked. If nothing new of that sort has happened, nothing is posted.

  python xpost.py preview --state <dir>/state.json        what would go out next (posts nothing)
  python xpost.py run     --state <dir>/state.json --log data/xposts.json
  python xpost.py whoami  --log data/xposts.json          checks the keys: which account they post as
  python xpost.py mediatest --log data/xposts.json        uploads marketing/img/test.png, posts nothing, and writes
                                                          the result (ok, or the error and the token's scope) to
                                                          x-mediatest.txt beside the log

Images (17 Dec 2026): a queue item may carry "image": a path under marketing/img/. It is uploaded first
(POST /2/media/upload, needs the token scope media.write) and attached. If the upload fails, the post goes out
as text only and the log says why. Every post made from here is also written to x-posted.json beside the log
(id, date, text, image), so the landing page's "Latest on X" can be kept up to date.

Replies (16 Dec 2026): drafted replies to other people's posts are kept in marketing/x-replies.json (written in
working sessions, never by the world; a draft Óli approved in the chat instead is posted there and marked
"done", which closes it in Draupnir too). Each run puts the open ones in data/proposals.json, where Draupnir shows
them to Óli with Approve / Reject / Reply (Samþykkja / Hafna / Svara). His answers come back in data/inbox.jsonl (written by Draupnir), and
only a reply he approved is posted: as drafted, or in his own words if he answered with text. Nothing else in
the inbox is acted on here. At most REPLY_DAY replies go out in a day, and none after 48 hours.

Safety:
  - `run` posts only when X_LIVE=1 is set; otherwise it writes what it would have posted to the log ("dry").
  - A file named X_STOP beside the log stops everything.
  - Keys are read from the environment. Apps made on X from 1 Dec 2026 on use OAuth 2.0: X_CLIENT_ID and X_CLIENT_SECRET
    (the app, under Keys & Tokens) and X_REFRESH_TOKEN (the account: Keys & Tokens > Access Token > Generate, made
    while logged in as the account that is to post). X replaces the refresh token every time it is used, so the
    current pair is kept in x_tokens.json beside the log (readable by its owner only); the one in the environment
    is only where it starts. Older apps may still use OAuth 1.0a: X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET.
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


# ---------------------------------------------------------------- OAuth 2.0 (apps made from 1 Dec 2026 on)
TOKENS = "x_tokens.json"


def _bearer(store_dir):
    """A valid user access token, refreshed when needed. The new refresh token is saved before anything else."""
    cid, csec, seed = (os.environ.get(n, "") for n in ("X_CLIENT_ID", "X_CLIENT_SECRET", "X_REFRESH_TOKEN"))
    if not (cid and seed):
        raise RuntimeError("X_CLIENT_ID and X_REFRESH_TOKEN are not set")
    path = os.path.join(store_dir, TOKENS)
    try:
        st = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("seed") != hashlib.sha256(seed.encode()).hexdigest():  # a new token was put in .env: start from it
        st = {"seed": hashlib.sha256(seed.encode()).hexdigest(), "refresh": seed}
    if st.get("access") and st.get("until", 0) > time.time() + 120:
        return st["access"]
    basic = "Basic " + base64.b64encode(f"{cid}:{csec}".encode()).decode() if csec else ""
    form = {"grant_type": "refresh_token", "refresh_token": st["refresh"], "client_id": cid}
    r = json.loads(_call("POST", API + "/2/oauth2/token", basic, form=form))
    st.update(access=r["access_token"], refresh=r.get("refresh_token", st["refresh"]),
              until=time.time() + int(r.get("expires_in", 7200)), scope=r.get("scope", ""))
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(st, f)
    os.replace(tmp, path)
    return st["access"]


def _scope(store_dir):
    return str(_jload(os.path.join(store_dir, TOKENS), {}).get("scope") or "(not stated)")


IMG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "marketing", "img")


def upload(path, store_dir="."):
    """Uploads one image (simple upload, base64 in JSON) and returns its media id. OAuth 2.0 keys only."""
    real = os.path.realpath(path)
    if not real.startswith(os.path.realpath(IMG_DIR) + os.sep) or not re.search(r"\.(png|jpe?g|webp)$", real, re.I):
        raise RuntimeError(f"not an image under marketing/img/: {path}")
    data = open(real, "rb").read()
    if len(data) > 5_000_000:
        raise RuntimeError("image larger than 5 MB")
    body = {"media": base64.b64encode(data).decode(), "media_category": "tweet_image"}
    r = json.loads(_call("POST", API + "/2/media/upload", "Bearer " + _bearer(store_dir), body=body))
    mid = str((r.get("data") or {}).get("id") or "")
    if not re.fullmatch(r"\d{1,25}", mid):
        raise RuntimeError("upload gave no media id: " + json.dumps(r)[:200])
    return mid


def mediatest(store_dir):
    """Uploads marketing/img/test.png and posts nothing. The result goes to x-mediatest.txt (no keys in it)."""
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        mid = upload(os.path.join(IMG_DIR, "test.png"), store_dir)
        res = f"{when} ok: image uploaded (media id {mid}); nothing was posted. Token scope: {_scope(store_dir)}"
    except Exception as ex:
        res = f"{when} failed: {str(ex)[:300]} Token scope: {_scope(store_dir)}"
        if not any(s in ("media", "media.write") for s in _scope(store_dir).split()):
            res += " (media.write is missing: the token must be made again with it)"
    with open(os.path.join(store_dir, "x-mediatest.txt"), "w", encoding="utf-8") as f:
        f.write(res + "\n")
    print(res)


def remember(store_dir, pid, text, image=""):
    """Keeps what went out, newest first, for the landing page (x-posted.json beside the log)."""
    path = os.path.join(store_dir, "x-posted.json")
    got = _jload(path, [])
    got = got if isinstance(got, list) else []
    got.insert(0, {"id": str(pid), "date": time.strftime("%Y-%m-%d", time.gmtime()), "text": text,
                   "image": os.path.basename(image) if image else ""})
    _jsave(path, got[:50])
    share(pid, text, image)


def share(pid, text, image=""):
    """Hands the post to landnam.world for its "Latest on X" (the server itself sits behind Cloudflare Access).
    image: a path to the picture that went with it, or nothing. Never raises."""
    secret = os.environ.get("NOTIFY_SECRET", "")
    if not secret:
        return
    try:
        body = {"id": str(pid), "date": time.strftime("%Y-%m-%d", time.gmtime()), "text": text}
        if image and os.path.isfile(image) and os.path.getsize(image) < 3_000_000:
            body["img"] = base64.b64encode(open(image, "rb").read()).decode()
            body["type"] = "image/png" if image.lower().endswith(".png") else "image/jpeg"
        req = urllib.request.Request(os.environ.get("XRECENT_URL", "https://landnam.world/api/xrecent"),
                                     data=json.dumps(body).encode(), method="POST",
                                     headers={"x-notify": secret, "content-type": "application/json", "user-agent": "landnam-xpost"})
        urllib.request.urlopen(req, timeout=60).read()
    except Exception as ex:  # noqa: BLE001
        print(time.strftime("%FT%TZ", time.gmtime()), "xrecent not shared:", ex, file=sys.stderr)


def post(text, store_dir=".", reply_to=None, media_ids=None):
    url = API + "/2/tweets"
    body = {"text": text}
    if media_ids:
        body["media"] = {"media_ids": [str(m) for m in media_ids]}
    if reply_to:
        body["reply"] = {"in_reply_to_tweet_id": str(reply_to)}
    if os.environ.get("X_CLIENT_ID"):
        return json.loads(_call("POST", url, "Bearer " + _bearer(store_dir), body=body))["data"]["id"]
    k, s, t, ts = (os.environ.get(n, "") for n in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET"))
    if not all((k, s, t, ts)):
        raise RuntimeError("X keys are not all set")
    return json.loads(_call("POST", url, _header("POST", url, k, s, t, ts), body=body))["data"]["id"]


def whoami(store_dir="."):
    """Which account the keys post as, and what they may do. Posts nothing."""
    tok = _bearer(store_dir)
    req = urllib.request.Request(API + "/2/users/me", headers={"Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            me = json.loads(r.read().decode())["data"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"X API {e.code}: {e.read().decode(errors='replace')[:300]}") from None
    st = json.load(open(os.path.join(store_dir, TOKENS), encoding="utf-8"))
    print(f"The keys post as @{me.get('username')}. Allowed: {st.get('scope') or '(not stated)'}")
    if "tweet.write" not in st.get("scope", "tweet.write"):
        print("This token may not post (no tweet.write). Generate it again with write access.")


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


# ---------------------------------------------------------------- replies approved in Draupnir
REPLY_DAY, REPLY_TTL = 10, 48 * 3600


def _jload(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _jsave(path, obj):
    tmp = path + ".tmp"
    json.dump(obj, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def replies(data_dir, drafts_path, log, live):
    """Offer the drafts in Draupnir and post the ones Óli approved. Returns log entries for what was done."""
    drafts = {d["id"]: d for d in _jload(drafts_path, []) if isinstance(d, dict) and re.fullmatch(r"[A-Za-z0-9._-]{1,36}", str(d.get("id", "")))
              and re.fullmatch(r"\d{5,25}", str(d.get("to", ""))) and 0 < len(str(d.get("draft", ""))) <= LIMIT}
    ppath = os.path.join(data_dir, "proposals.json")
    props = _jload(ppath, {"proposals": []})
    plist = props.get("proposals") if isinstance(props, dict) else props
    plist = plist if isinstance(plist, list) else []
    by_id = {p.get("id"): p for p in plist if isinstance(p, dict)}
    now, changed, out = time.time(), False, []
    for d in drafts.values():
        pid = "xr-" + d["id"]
        made = d.get("created") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        old = now - time.mktime(time.strptime(made[:19], "%Y-%m-%dT%H:%M:%S")) + time.timezone > REPLY_TTL
        if pid not in by_id:
            if old:
                continue
            p = {"id": pid, "kind": "x", "status": "open", "since": made[:10],
                 "title": f"X-svar til @{str(d.get('to_user', '?'))[:30]}: {str(d.get('to_text', ''))[:90]}",
                 "why": f"The post: {str(d.get('to_text', ''))[:400]}\nhttps://x.com/i/status/{d['to']}",
                 "draft": d["draft"]}
            plist.append(p)
            by_id[pid] = p
            changed = True
        elif by_id[pid].get("status") == "open" and (old or d.get("done")):
            by_id[pid]["status"] = "answered" if d.get("done") else "expired"  # done: approved in chat and posted by hand
            changed = True
    done = {e.get("uid") for e in log if e.get("uid")}
    sent_today = sum(1 for e in log if e.get("reply_to") and e.get("posted") and time.time() - e.get("at", 0) < 86400)
    for line in open(os.path.join(data_dir, "inbox.jsonl"), encoding="utf-8") if os.path.exists(os.path.join(data_dir, "inbox.jsonl")) else []:
        try:
            a = json.loads(line)
        except ValueError:
            continue
        pid = str(a.get("id", ""))
        if a.get("kind") != "x" or not pid.startswith("xr-") or a.get("uid") in done or pid not in by_id:
            continue
        p, d = by_id[pid], drafts.get(pid[3:])
        if p.get("status") != "open" or not d:
            continue
        entry = {"at": int(time.time()), "uid": a.get("uid"), "reply_to": d["to"], "draft": d["id"]}
        if a.get("answer") == "reject":
            p["status"], entry["rejected"] = "answered", True
        else:
            text = (a.get("text") or "").strip() if a.get("answer") == "reply" else d["draft"]
            if not text or len(text) > LIMIT:
                p["status"], entry["skipped"] = "answered", "no text, or longer than a post"
            elif sent_today >= REPLY_DAY:
                continue  # stays open; goes out tomorrow if it has not expired by then
            elif not live:
                p["status"], entry["dry"], entry["text"] = "answered", True, text
            else:
                try:
                    entry["posted"] = post(text, data_dir, reply_to=d["to"])
                except Exception as ex:  # leave it open and try again at the next run
                    print(time.strftime("%FT%TZ", time.gmtime()), "reply failed:", ex, file=sys.stderr)
                    continue
                p["status"], entry["text"] = "answered", text
                sent_today += 1
        changed = True
        out.append(entry)
    if changed:
        _jsave(ppath, props if isinstance(props, dict) else {"proposals": plist})
    return out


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
    year = max(0, e[1] - 1) // Y + 1  # turns 1-120 are year 1, as in the engine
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


def due(now, hour):
    """True once today's posting time has passed: the given UTC hour plus 0-119 minutes, a different offset each
    day (fixed per date, so every supervisor run agrees). Posting at 17:00 sharp every day looks like a bot (28 Dec 2026)."""
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    offset = int(hashlib.sha256(day.encode()).hexdigest(), 16) % 120
    t = time.gmtime(now)
    return t.tm_hour * 60 + t.tm_min >= hour * 60 + offset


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


def summary(a, log, store):
    """A week in the world (Fridays), the kind in the spotlight (Tuesdays) and a month in the world (the 1st), each
    once, with a picture drawn from the world (see xsummary.py). Never crashes the daily post."""
    try:
        import xsummary
        from mailart import header
        what, key = xsummary.due(log)
        if not what:
            return
        text, looks = xsummary.make(what, a.db, log)
        entry = {"at": int(time.time()), "summary": key, "world": a.world, "text": text}
        if not text or BANNED.search(text):
            entry["skipped"] = True
        elif os.environ.get("X_LIVE") == "1":
            mids = []
            try:
                pic = os.path.join(store, f"x-{key}.png")
                open(pic, "wb").write(header(looks))
                mids = [upload(pic, store)]
                entry["image"] = os.path.basename(pic)
            except Exception as ex:  # the words still go out
                entry["image_failed"] = str(ex)[:200]
            entry["posted"] = post(text, store, media_ids=mids)
            try:
                remember(store, entry["posted"], text, os.path.join(store, entry["image"]) if entry.get("image") else "")
            except Exception:  # noqa: BLE001
                pass
        else:
            entry["dry"] = True
        log.append(entry)
        tmp = a.log + ".tmp"
        json.dump(log, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, a.log)
        print(time.strftime("%FT%TZ", time.gmtime()), "summary", key, "posted" if entry.get("posted") else "dry" if entry.get("dry") else "skipped")
    except Exception as ex:  # tell the log, try again at the next run
        print(time.strftime("%FT%TZ", time.gmtime()), "summary failed:", ex, file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["preview", "run", "auth", "whoami", "mediatest"])
    ap.add_argument("--state", default=os.path.join(os.environ.get("LANDNAM_EXPORT_DIR", "."), "state.json"))
    ap.add_argument("--log", default="xposts.json")
    ap.add_argument("--phase", default=os.environ.get("X_PHASE", "test"), choices=["test", "live"])
    ap.add_argument("--link-base", default=os.environ.get("X_LINK_BASE", ""))
    ap.add_argument("--link-days", default=os.environ.get("X_LINK_DAYS", "Tue,Fri"))
    ap.add_argument("--hour", type=int, default=int(os.environ.get("X_HOUR_UTC", "17")), help="post at or after this hour (UTC)")
    ap.add_argument("--min-hours", type=float, default=20)
    ap.add_argument("--queue", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "marketing", "x-queue.json"))
    ap.add_argument("--db", default="", help="the world database, for the weekly/monthly summaries and the kind in the spotlight")
    ap.add_argument("--world", default="", help="which world this is (the epoch), so a new world's events are new")
    a = ap.parse_args()
    store = os.path.dirname(os.path.abspath(a.log))
    if a.cmd == "auth":
        return auth()
    if a.cmd == "whoami":
        return whoami(store)
    if a.cmd == "mediatest":
        return mediatest(store)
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
    rq = os.path.join(os.path.dirname(os.path.abspath(__file__)), "marketing", "x-replies.json")
    done = replies(store, rq, log, os.environ.get("X_LIVE") == "1")
    if done:
        log += done
        tmp = a.log + ".tmp"
        json.dump(log, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, a.log)
        for e in done:
            print(time.strftime("%FT%TZ", time.gmtime()), "reply", "posted" if e.get("posted") else "dry" if e.get("dry") else "rejected" if e.get("rejected") else "skipped", e.get("reply_to"))
    if a.db and os.path.exists(a.db):
        summary(a, log, store)
    if not due(time.time(), a.hour):
        return
    last = max((p["at"] for p in log if p.get("posted") or p.get("dry")), default=0)
    item = queued(log, a.queue) if time.time() - last >= a.min_hours * 3600 else None
    if item and item.get("manual"):  # posted by hand in the browser (e.g. with a video, which the API keys cannot upload)
        log.append({"at": int(time.time()), "queue": item["id"], "text": item["text"], "posted": "by hand"})
        tmp = a.log + ".tmp"
        json.dump(log, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, a.log)
        return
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
        img, mids = (item or {}).get("image") or "", []
        if img:
            try:
                mids = [upload(os.path.join(os.path.dirname(os.path.abspath(__file__)), img), store)]
                entry["image"] = img
            except Exception as ex:  # the words still go out; the log says why the picture did not
                entry["image_failed"] = str(ex)[:200]
                print(time.strftime("%FT%TZ", time.gmtime()), "image upload failed, posting text only:", ex, file=sys.stderr)
        try:
            entry["posted"] = post(text, store, media_ids=mids)
        except Exception as ex:  # tell the log, try again at the next run, never crash the caller
            print(time.strftime("%FT%TZ", time.gmtime()), "xpost failed:", ex, file=sys.stderr)
            return
        try:
            remember(store, entry["posted"], text, os.path.join(os.path.dirname(os.path.abspath(__file__)), entry["image"]) if entry.get("image") else "")
        except Exception as ex:
            print(time.strftime("%FT%TZ", time.gmtime()), "x-posted.json not written:", ex, file=sys.stderr)
    else:
        entry["dry"] = True
    log.append(entry)
    tmp = a.log + ".tmp"
    json.dump(log, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, a.log)
    print(time.strftime("%FT%TZ", time.gmtime()), "posted" if entry.get("posted") else "dry" if entry.get("dry") else "skipped", text)


if __name__ == "__main__":
    main()
