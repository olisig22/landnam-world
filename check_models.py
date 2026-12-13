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

from landnam.llm import Model

ap = argparse.ArgumentParser()
ap.add_argument("--config", default="config.toml")
ap.add_argument("--list", action="store_true")
args = ap.parse_args()
cfg = tomllib.load(open(args.config, "rb"))
for key, mc in cfg["models"].items():
    m = Model(key, mc)
    print(f"\n== {key}  ({m.provider}, model '{m.model}')")
    if mc.get("api_key_env") and not m.api_key:
        print(f"   VANTAR: umhverfisbreytan {mc['api_key_env']} er ekki stillt")
        continue
    if args.list:
        try:
            if m.provider == "anthropic":
                url, h = "https://api.anthropic.com/v1/models", {"x-api-key": m.api_key, "anthropic-version": "2023-06-01"}
            else:
                url, h = m.base_url + "/models", ({"authorization": "Bearer " + m.api_key} if m.api_key else {})
            d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30).read())
            ids = [x.get("id") for x in d.get("data", d.get("models", []))]
            print("   í boði:", ", ".join(str(i) for i in ids[:60]))
        except Exception as e:
            print("   gat ekki sótt lista:", e)
    try:
        out = m.chat("You answer with one JSON object only.", 'Reply exactly: {"action":"rest"}')
        print(f"   Í LAGI  svar: {out.strip()[:80]!r}  tokens inn/út: {m.tokens_in}/{m.tokens_out}")
        # second call with a long shared prefix: does this provider serve it from its prompt cache?
        from landnam.engine import Engine
        rules = Engine.system_prompt(type("E", (), {"Y": lambda s: 120, "s": lambda s, k, d: d, "r": lambda s, k, d: d})())
        m.chat(rules, 'You are Test. Reply exactly: {"action":"rest"}')
        before = m.tokens_cached
        m.chat(rules, 'You are Test Two. Reply exactly: {"action":"rest"}')
        print(f"   skyndiminni: {m.tokens_cached - before} tokens lesin úr skyndiminni í öðru kalli"
              + ("" if m.tokens_cached - before else "  (ekkert: of stutt fyrir þessa þjónustu, eða ekki stutt)"))
    except Exception as e:
        print("   VILLA:", str(e)[:300])
