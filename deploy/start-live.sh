#!/bin/sh
# Ræsir Landnám Live (les bara úr gagnagrunninum). Hlustar aðeins á localhost; nginx sér um umheiminn.
cd "$(dirname "$0")/.." || exit 1
exec python3 serve.py --db landnam.db --host 127.0.0.1 --port "${LANDNAM_PORT:-8080}"
