#!/bin/bash
# Launch rehearsal (30 Dec 2026, second outside check, condition 3). Runs the real supervisor against a throw-away copy
# of the repository, with free stand-in minds, and walks through deploy/LAUNCH.md: a frozen test world runs; the launch
# commit (v4 merged, opening config, new epoch, unfreeze) is pushed; the new world must appear, clear the public folder,
# report its id/rules/config, wait for its start time, then take its first turn. The Worker's opening check is run on
# what it reports, and on what must never open (the old world, a wrong config, a missing id).
#   bash tools/rehearse_launch.sh /path/to/landnam-repo
set -u
SRC=$(cd "${1:-.}" && pwd); R=/tmp/landnam-rehearsal; rm -rf "$R"; mkdir -p "$R/data" "$R/export"
pass=0; fail=0
ok() { if eval "$2"; then echo "ok     $1"; pass=$((pass+1)); else echo "FAILED $1"; fail=$((fail+1)); fi; }
git clone -q --bare "$SRC" "$R/origin.git"
git clone -q "$R/origin.git" "$R/work"; cd "$R/work"
git config user.email r@example.invalid; git config user.name rehearsal
git checkout -q main
: > deploy/SIDE; : > deploy/SIDE_STOP; rm -f deploy/DRILL deploy/ABTEST deploy/EXPORT_MAIN
git commit -qam "rehearsal: no side worlds" && git push -q origin main
git clone -q "$R/origin.git" "$R/repo"
printf 'LANDNAM_EXPORT_DIR=%s\nLANDNAM_STANDIN_MINDS=1\n' "$R/export" > "$R/data/.env"
export LANDNAM_HOME="$R"
sup() { bash "$R/repo/deploy/supervisor.sh" 9>/dev/null; }
js() { python3 -c "import json,sys; d=json.load(open('$R/export/state.json')); print(d.get('$1',''))" 2>/dev/null; }

echo "== the test world before the launch"
sup; sleep 25
ok "test world running and exporting" '[ -f "$R/export/state.json" ] && [ "$(js tick)" -ge 1 ]'
mkdir -p "$R/export/being" && echo '{}' > "$R/export/moments.json"
OLD_ID=$(js world_id); OLD_CFG=$(js config_hash)
ok "frozen at its commit" '[ -f "$R/data/FROZEN" ] || [ ! -f "$R/repo/deploy/FREEZE" ]'

echo "== the launch commit"
git fetch -q origin && git merge -q origin/v4 -m "rehearsal: engine 4.0 to main" || { git merge --abort; echo "FAILED merge"; exit 1; }
START=$(date -u -d "+150 seconds" +%Y-%m-%dT%H:%M:%SZ)
sed -i "s|^start_at = .*|start_at = \"$START\"   # rehearsal|" deploy/config.open.toml
sed -i 's|deploy/config.prufa.toml}|deploy/config.open.toml}|' deploy/supervisor.sh
echo "the world" > deploy/WORLD_LABEL
echo $(( $(cat deploy/WORLD_EPOCH) + 1 )) > deploy/WORLD_EPOCH
echo "rehearsal-$(date +%s)" > deploy/UNFREEZE
: > deploy/SIDE
git commit -qam "rehearsal: launch" && git push -q origin main
WANT_CFG=$(python3 tools/confighash.py deploy/config.open.toml)
sup; sleep 3; sup; sleep 20
ok "old database moved aside" 'ls "$R/data/old/" | grep -q landnam.db'
ok "public folder cleared (old files in old/epoch-N)" 'ls "$R/export/old/"*/ | grep -q moments.json && [ ! -e "$R/export/moments.json" ]'
ok "new world reports itself" '[ -n "$(js world_id)" ] && [ "$(js world_id)" != "$OLD_ID" ]'
ok "engine 4.0" '[ "$(js version)" = "4.0" ]'
ok "config hash is the opening config ($WANT_CFG)" '[ "$(js config_hash)" = "$WANT_CFG" ]'
ok "waits for its start time at turn 0" '[ "$(js tick)" = "0" ] && js status | grep -q "starts at"'
ok "frozen again at the launch commit" '[ "$(cat "$R/data/FROZEN" 2>/dev/null)" = "$(git -C "$R/repo" rev-parse HEAD)" ]'
NEW_ID=$(js world_id); ENG=$(js version); RUL=$(js prompt_hash); CFG=$(js config_hash)

echo "== the values for site/opening.json (the Worker's opening rule is tested in tests/worker.test.mjs)"
echo "       world_id=$NEW_ID engine=$ENG prompt=$RUL config=$CFG (old world: $OLD_ID / $OLD_CFG)"
ok "the old world can never match the new opening" '[ "$OLD_ID" != "$NEW_ID" ] && [ "$OLD_CFG" != "$CFG" ]'

echo "== waiting for the start time ($START)"
while [ "$(date -u +%s)" -lt "$(date -u -d "$START" +%s)" ]; do sleep 10; sup >/dev/null 2>&1; done
sleep 60; sup
ok "first turn taken after the start time" '[ "$(js tick)" -ge 1 ]'
ok "same world after its first turn" '[ "$(js world_id)" = "$NEW_ID" ]'
D=$(python3 -c "import sqlite3; print('|'.join(str(x) for x in sqlite3.connect('$R/data/landnam.db').execute(\"SELECT COUNT(*), SUM(origin IS NULL), SUM(rules IS NULL AND origin IN ('fresh','unreadable')) FROM decisions\").fetchone()))" 2>/dev/null)
ok "first turn's decisions carry origin and rules ($D)" '[ -n "$D" ] && [ "$(echo "$D" | cut -d"|" -f2)" = "0" ] && [ "$(echo "$D" | cut -d"|" -f3)" = "0" ]'
pkill -f "$R/repo/run.py" 2>/dev/null
echo; echo "RESULT: $pass passed, $fail failed"; [ $fail = 0 ]
