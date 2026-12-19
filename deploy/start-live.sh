#!/bin/sh
# Starts Landnám Live (only reads the database). Listens on localhost only; nginx faces the outside.
cd "$(dirname "$0")/.." || exit 1
exec python3 serve.py --db landnam.db --host 127.0.0.1 --port "${LANDNAM_PORT:-8080}"
