#!/usr/bin/env python3
"""Copy a world at its current turn so the copy can continue under different settings.

  python3 fork.py landnam.db heimur_b.db
  python3 run.py --db heimur_b.db --config config_b.toml     # e.g. harsher winter, same history up to now
"""
import sqlite3
import sys

src, dst = sys.argv[1], sys.argv[2]
a, b = sqlite3.connect(src), sqlite3.connect(dst)
a.backup(b)
tick = b.execute("SELECT v FROM meta WHERE k='tick'").fetchone()
print(f"Copied {src} -> {dst} at turn {tick[0] if tick else '?'}")
