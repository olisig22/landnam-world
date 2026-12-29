#!/usr/bin/env python3
"""The config hash a world will report (state.json config_hash), computed from a config file the same way the engine
does, so the keeper can check the server really runs the intended settings (30 Dec 2026, deploy/LAUNCH.md).

  python3 tools/confighash.py deploy/config.open.toml
"""
import hashlib
import json
import sys
try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

cfg = tomllib.load(open(sys.argv[1], "rb"))
print(hashlib.sha1(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()[:12])
