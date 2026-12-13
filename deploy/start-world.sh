#!/bin/sh
# Ræsir heiminn. Notað sem daemon-skipun í Ploi:  sh /home/ploi/<síða>/deploy/start-world.sh
cd "$(dirname "$0")/.." || exit 1
set -a; [ -f .env ] && . ./.env; set +a
exec python3 run.py --config config.toml --db landnam.db
