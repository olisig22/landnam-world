#!/bin/bash
# Keeps the Landnám world running on the server and follows the git repository.
# Called once a minute by ~/projects/landnam/tick.sh (installed by deploy/setup-server.sh).
#   - a push to main is live within about a minute (the world restarts between turns and carries on)
#   - changing deploy/WORLD_EPOCH starts a NEW world; the old database is kept in data/old/
#   - a file named STOP in the data folder keeps the world stopped; delete it to start again
main() {
P="${LANDNAM_HOME:-$HOME/projects/landnam}"; REPO="$P/repo"; DATA="$P/data"; LOG="$DATA/landnam.log"
PY="$P/venv/bin/python"; [ -x "$PY" ] || PY=python3
cd "$REPO" || exit 0
old=$(git rev-parse HEAD 2>/dev/null)
git pull -q --ff-only >>"$LOG" 2>&1
new=$(git rev-parse HEAD 2>/dev/null)
pid=$(cat "$DATA/world.pid" 2>/dev/null); running=0
[ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && running=1
stop() { [ $running = 1 ] && kill "$pid" 2>/dev/null && sleep 3; running=0; }
if [ -f "$DATA/STOP" ]; then stop; exit 0; fi
if [ "$old" != "$new" ]; then echo "$(date -u +%FT%TZ) code updated to ${new:0:7}" >>"$LOG"; stop; fi
epoch=$(cat "$REPO/deploy/WORLD_EPOCH" 2>/dev/null); have=$(cat "$DATA/epoch" 2>/dev/null)
if [ "$epoch" != "$have" ]; then
  stop; mkdir -p "$DATA/old"
  for f in "$DATA"/landnam.db*; do [ -e "$f" ] && mv "$f" "$DATA/old/$(basename "$f").epoch-${have:-0}"; done
  echo "$epoch" > "$DATA/epoch"; echo "$(date -u +%FT%TZ) new world, epoch $epoch" >>"$LOG"
fi
if [ $running = 0 ]; then
  set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a
  cd "$DATA" || exit 0
  nohup setsid "$PY" "$REPO/run.py" --config "${LANDNAM_CONFIG:-$REPO/deploy/config.prufa.toml}" \
    --db "$DATA/landnam.db" >>"$LOG" 2>&1 9>&- &
  echo $! > "$DATA/world.pid"
  echo "$(date -u +%FT%TZ) world started (pid $!)" >>"$LOG"
fi
}
# The whole script is read before any of it runs, so a pull that replaces this file cannot upset it.
# "9>&-" above: the world must not inherit the lock held by tick.sh, or no later update would ever run.
main; exit 0
