#!/usr/bin/env python3
"""Check every model in config.toml: list what the provider offers and send one tiny test message.

  python3 check_models.py            # test all
  python3 check_models.py --list     # also print the model ids each provider reports
"""
import argparse
import json
import os
try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11: pip install tomli
    import tomli as tomllib
import urllib.request

from landnam.llm import Model, parse_json

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="config.toml")
ap.add_argument("--list", action="store_true")
args = ap.parse_args()
cfg = tomllib.load(open(args.config, "rb"))
import tempfile
from landnam.engine import Engine
E = Engine(cfg, os.path.join(tempfile.mkdtemp(), "check.db"), force_mock=True)  # a throwaway world, only for its texts
A = next(iter(E.agents.values()))
OBS = E.observe(A)[0]
for key, mc in cfg["models"].items():
    m = Model(key, mc)
    print(f"\n== {key}  ({m.provider}, model '{m.model}')")
    if mc.get("api_key_env") and not m.api_key:
        print(f"   MISSING: the environment variable {mc['api_key_env']} is not set")
        continue
    if args.list:
        try:
            if m.provider == "anthropic":
                url, h = "https://api.anthropic.com/v1/models", {"x-api-key": m.api_key, "anthropic-version": "2023-06-01"}
            else:
                url, h = m.base_url + "/models", ({"authorization": "Bearer " + m.api_key} if m.api_key else {})
            d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=dict(h, **{"user-agent": "landnam/3 (+https://landnam.world)"})), timeout=30).read())
            ids = [x.get("id") for x in d.get("data", d.get("models", []))]
            print("   offered:", ", ".join(str(i) for i in ids[:60]))
        except Exception as e:
            print("   could not fetch the list:", e)
    try:
        out = m.chat("You answer with one JSON object only.", 'Reply exactly: {"action":"rest"}')
        print(f"   OK  answer: {out.strip()[:80]!r}  tokens in/out: {m.tokens_in}/{m.tokens_out}")
        # A real turn: the world's own rules and what a newly woken being sees. Does the model answer with one
        # usable action, and what does a turn cost in tokens (hidden reasoning shows up as tokens out)?
        i0, o0, c0 = m.tokens_in, m.tokens_out, m.tokens_cached
        raw = m.chat(E._rules, E.out(E.identity(A) + "\n\n" + OBS))
        d = parse_json(raw)
        print(f"   real turn: {'action ' + repr(d.get('action')) if isinstance(d, dict) and d.get('action') else 'UNREADABLE ANSWER'}"
              f"  tokens in/out: {m.tokens_in - i0}/{m.tokens_out - o0}  answer: {raw.strip()[:160]!r}")
        i1, o1, c1 = m.tokens_in, m.tokens_out, m.tokens_cached
        m.chat(E._rules, E.out(E.identity(A) + "\n\n" + OBS))
        print(f"   second turn:  tokens in/out: {m.tokens_in - i1}/{m.tokens_out - o1}, of which cached: {m.tokens_cached - c1}")
    except Exception as e:
        print("   ERROR:", str(e)[:300])
