#!/bin/bash
# Keeps the Landnám world running on the server and follows the git repository.
# Called once a minute by ~/projects/landnam/tick.sh (installed by deploy/setup-server.sh).
#   - a push to main is live within about a minute (the world restarts between turns and carries on)
#   - changing deploy/WORLD_EPOCH starts a NEW world; the old database is kept in data/old/
#   - a file named STOP in the data folder keeps the world stopped; delete it to start again
#   - if the repository holds deploy/FREEZE, the server freezes at that commit: after that only web/ follows the
#     repository, until data/FROZEN is deleted on the server (and deploy/FREEZE removed from the repository)
#   - or until deploy/UNFREEZE in the repository holds a word the server has not seen before: then it lets the engine
#     follow the repository once (a new world if WORLD_EPOCH changed) and, with deploy/FREEZE still there, freezes
#     again at the new commit. This is how the keeper approves an engine change without a server console.
main() {
P="${LANDNAM_HOME:-$HOME/projects/landnam}"; REPO="$P/repo"; DATA="$P/data"; LOG="$DATA/landnam.log"
PY="$P/venv/bin/python"; [ -x "$PY" ] || PY=python3
cd "$REPO" || exit 0
old=$(git rev-parse HEAD 2>/dev/null)
if [ -f "$DATA/FROZEN" ]; then
  # Frozen: the engine, its rules and its settings stay exactly as they were. Only the page (web/) is refreshed,
  # so the site can be worked on without touching the world (and xpost.py, which only tells of the world on X). Delete data/FROZEN to follow the repository again.
  # One path at a time: a path missing from the repository (marketing/ is left out of the public copy) must not stop
  # the others from being refreshed, as one shared checkout would.
  if git fetch -q origin main >>"$LOG" 2>&1; then
    for f in web xpost.py featured.py history.py moments.py discord.py sideexport.py notify.py weekly.py mailart.py xsummary.py offsite.py drill.py marketing deploy/supervisor.sh deploy/LABS_DISCORD.json deploy/WORLD_LABEL deploy/X_MEDIATEST; do
      git cat-file -e "origin/main:$f" 2>/dev/null && { git checkout -q origin/main -- "$f" >>"$LOG" 2>&1 || echo "$(date -u +%FT%TZ) refresh failed: $f" >>"$LOG"; }
    done
  fi
  want=$(git show origin/main:deploy/UNFREEZE 2>/dev/null | head -1 | tr -cd 'A-Za-z0-9._-')
  if [ -n "$want" ] && [ "$want" != "$(cat "$DATA/unfreeze_seen" 2>/dev/null)" ]; then
    echo "$want" > "$DATA/unfreeze_seen"; rm -f "$DATA/FROZEN" "$DATA/HALTED"
    echo "$(date -u +%FT%TZ) unfrozen by deploy/UNFREEZE ($want)" >>"$LOG"
    git reset -q --hard origin/main >>"$LOG" 2>&1
    [ -f "$REPO/deploy/FREEZE" ] && git rev-parse HEAD > "$DATA/FROZEN" && echo "$(date -u +%FT%TZ) frozen at $(git rev-parse --short HEAD)" >>"$LOG"
  fi
else
  git fetch -q origin main >>"$LOG" 2>&1 && git reset -q --hard origin/main >>"$LOG" 2>&1
  if [ -f "$REPO/deploy/FREEZE" ]; then
    git rev-parse HEAD > "$DATA/FROZEN"; echo "$(date -u +%FT%TZ) frozen at $(git rev-parse --short HEAD)" >>"$LOG"
  fi
fi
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
  # 30 Dec (outside review B5): a new world starts with a clean public folder. Everything the old world exported
  # (state, beings, moments, the featured story, history, full export) moves to old/epoch-N, so nothing of a test world
  # can be shown as the new one. The X posting log and the music stay.
  EXP=$( (set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; echo "$LANDNAM_EXPORT_DIR") )
  if [ -n "$EXP" ] && [ -d "$EXP" ]; then
    mkdir -p "$EXP/old/epoch-${have:-0}"
    for f in state.json being moments.json featured.json history.json history main-full.jsonl.gz main-export.txt notify-check.txt weekly-preview.html weekly; do
      [ -e "$EXP/$f" ] && mv "$EXP/$f" "$EXP/old/epoch-${have:-0}/"
    done
    echo "$(date -u +%FT%TZ) public folder cleared for the new world (old files in old/epoch-${have:-0})" >>"$LOG"
  fi
  echo "$epoch" > "$DATA/epoch"; echo "$(date -u +%FT%TZ) new world, epoch $epoch" >>"$LOG"
fi
if [ $running = 0 ]; then
  set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  cd "$DATA" || exit 0
  # 30 Dec (launch rehearsal): the world's config is named in deploy/WORLD_CONFIG and read here, at start time, from the
  # commit just checked out. A default written in this script would be the one this (already running) copy of the
  # script was parsed with, so a launch commit that changed it would start the new world on the old config.
  wc=$(head -1 "$REPO/deploy/WORLD_CONFIG" 2>/dev/null | tr -cd 'A-Za-z0-9._/-'); wc="${wc:-deploy/config.prufa.toml}"
  echo "$(date -u +%FT%TZ) world config: ${LANDNAM_CONFIG:-$REPO/$wc}" >>"$LOG"
  nohup setsid "$PY" "$REPO/run.py" --config "${LANDNAM_CONFIG:-$REPO/$wc}" \
    --db "$DATA/landnam.db" >>"$LOG" 2>&1 9>&- &
  echo $! > "$DATA/world.pid"
  echo "$(date -u +%FT%TZ) world started (pid $!)" >>"$LOG"
fi
# A one-off test, such as the A/B micro-test of 15 Dec 2026 (abtest.py): when deploy/ABTEST on main names a run not seen
# before, it runs from its own copy of main against a copy of the world's database, so the world itself is never touched.
# Its progress and, at the end, its summary are copied beside state.json as abtest-<name>.txt / .md.
# 1 Jan 2027: the public folder (dataservice.is/landnam/) is for the world page and landnam.world only; working files
# (full exports with unfiltered model text, drills, side worlds, checks) live in landnam-ops beside it, which stays
# behind Cloudflare Access. Anything of that sort still in the public folder is moved there.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$LANDNAM_EXPORT_DIR" ] && [ -d "$LANDNAM_EXPORT_DIR" ] && [ -d "$OPS" ] || exit 0
  for f in "$LANDNAM_EXPORT_DIR"/main-full.jsonl.gz "$LANDNAM_EXPORT_DIR"/main-export.txt "$LANDNAM_EXPORT_DIR"/side-* \
           "$LANDNAM_EXPORT_DIR"/drill-*.txt "$LANDNAM_EXPORT_DIR"/abtest-* "$LANDNAM_EXPORT_DIR"/notify-*.txt \
           "$LANDNAM_EXPORT_DIR"/offsite-last.txt "$LANDNAM_EXPORT_DIR"/discord-last.txt "$LANDNAM_EXPORT_DIR"/x-mediatest.txt \
           "$LANDNAM_EXPORT_DIR"/x-posted.json "$LANDNAM_EXPORT_DIR"/weekly-migrate.txt "$LANDNAM_EXPORT_DIR"/weekly-test.txt \
           "$LANDNAM_EXPORT_DIR"/weekly-last.txt "$LANDNAM_EXPORT_DIR"/*.log; do
    [ -f "$f" ] && mv -f "$f" "$OPS/"
  done
  [ -d "$LANDNAM_EXPORT_DIR/old" ] && { mkdir -p "$OPS/old"; cp -a "$LANDNAM_EXPORT_DIR/old/." "$OPS/old/" && rm -rf "$LANDNAM_EXPORT_DIR/old"; } ) || true
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  ab=$(git -C "$REPO" show origin/main:deploy/ABTEST 2>/dev/null | head -1 | tr -cd 'A-Za-z0-9._-')
  if [ -n "$ab" ] && [ ! -e "$P/abtest/$ab" ]; then
    mkdir -p "$P/abtest/$ab/src" && git -C "$REPO" archive origin/main | tar -x -C "$P/abtest/$ab/src"
    # the whole background group must let go of tick.sh's lock (fd 9), or no later minute would run (15 Dec 2026)
    ( cd "$P/abtest/$ab" && exec nohup setsid "$PY" src/abtest.py --db "$DATA/landnam.db" \
      --config src/deploy/config.lota3.toml --out . >>run.log 2>&1 ) 9>&- &
    echo "$(date -u +%FT%TZ) A/B test $ab started" >>"$LOG"
  fi
  if [ -n "$LANDNAM_EXPORT_DIR" ]; then
    for d in "$P"/abtest/*/; do [ -d "$d" ] || continue; n=$(basename "$d")
      echo "$(date -u +%FT%TZ) $( [ -f "$d/calls.jsonl" ] && wc -l <"$d/calls.jsonl" || echo 0) calls done; $(tail -1 "$d/run.log" 2>/dev/null | cut -c1-200)" >"$OPS/abtest-$n.txt"
      [ -f "$d/summary.md" ] && cp "$d/summary.md" "$OPS/abtest-$n.md"
    done
  fi ) || true
# A side world: a short test of another engine version beside the running world (first used 16 Dec 2026 for 4.0).
# deploy/SIDE on main holds "<name> <branch> <turns>". A name not seen before starts it once, from its own copy of that
# branch, with its own database and folder, and with no export folder, so it can never write over the running world or
# its page. Its own config (deploy/config.side.toml on that branch) sets its models and its spending limit.
# A report on it is copied beside state.json as side-<name>.md every minute while it exists.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  # One side world per line of deploy/SIDE: "<name> <branch> <turns> [config file under deploy/, default config.side.toml]".
  # Landnám Labs (19 Dec 2026): "<name> fork:<source>[@<turn>] <turns> <config> [reset:<selector>]" copies a running
  # world (source "main" = the public/test world, or the name of a side world) with fork.py, once the source has reached
  # <turn> (at once without @), and continues the copy under <config> (from deploy/ on main). The copy runs the same
  # engine code as its source, records its parent, turn and changed settings, and never touches the source.
  # deploy/SIDE_STOP (30 Dec 2026): side worlds named there (one per line) are stopped and stay stopped.
  git -C "$REPO" show origin/main:deploy/SIDE_STOP 2>/dev/null | head -8 | tr -cd 'A-Za-z0-9._\n-' | while read -r xn; do
    [ -n "$xn" ] && [ -d "$P/side/$xn" ] && [ ! -e "$P/side/$xn/STOPPED" ] || continue
    for pid in $(pgrep -f "src/run.py" 2>/dev/null); do
      [ "$(readlink "/proc/$pid/cwd" 2>/dev/null)" = "$P/side/$xn" ] && kill "$pid" 2>/dev/null
    done
    date -u +%FT%TZ > "$P/side/$xn/STOPPED"; echo "$(date -u +%FT%TZ) side world $xn stopped by deploy/SIDE_STOP" >>"$LOG"
  done
  git -C "$REPO" show origin/main:deploy/SIDE 2>/dev/null | head -8 | tr -cd 'A-Za-z0-9._ \n:@,-' | while read -r sn sb st sc sr; do
    case "$sn" in ''|*[!A-Za-z0-9._-]*) continue;; esac
    case "$st" in ''|*[!0-9]*) st=300;; esac
    case "$sb" in fork:*)
      [ -e "$P/side/$sn" ] && continue
      case "$sc" in config.*.toml) ;; *) echo "$(date -u +%FT%TZ) fork $sn: no config named" >>"$LOG"; continue;; esac
      fs=${sb#fork:}; fn=${fs%%@*}; fat=0; case "$fs" in *@*) fat=${fs#*@};; esac
      case "$fat" in ''|*[!0-9]*) fat=0;; esac
      if [ "$fn" = main ]; then fdb="$DATA/landnam.db"; fcode="$REPO"; fpar=$(cat "$REPO/deploy/WORLD_LABEL" 2>/dev/null || echo "the world")
      else case "$fn" in *[!A-Za-z0-9._-]*) continue;; esac; fdb="$P/side/$fn/side.db"; fcode="$P/side/$fn/src"; fpar="side world $fn"; fi
      [ -f "$fdb" ] || continue
      ft=$("$PY" -c "import sqlite3,sys;print(sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True).execute(\"SELECT v FROM meta WHERE k='tick'\").fetchone()[0])" "$fdb" 2>/dev/null || echo 0)
      [ "${ft:-0}" -ge "$fat" ] 2>/dev/null || continue          # wait until the source reaches the turn asked for
      # Every arm that names the same <source>@<turn> starts from one frozen snapshot, taken once, so arms made a
      # minute apart cannot start from different turns (review 19 Dec, C2).
      if [ "$fat" -gt 0 ]; then
        # named for the world too (a hash of its first events), so a new world reaching the same turn gets its own
        wid=$("$PY" -c "import sqlite3,sys,hashlib;c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True);print(hashlib.md5(repr(c.execute('SELECT tick,kind,text FROM events ORDER BY rowid LIMIT 5').fetchall()).encode()).hexdigest()[:8])" "$fdb" 2>/dev/null)
        [ -n "$wid" ] || continue
        snap="$P/snap/$fn-$wid@$fat.db"
        if [ ! -f "$snap" ]; then
          mkdir -p "$P/snap"
          "$PY" -c "import sqlite3,sys;s=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True);d=sqlite3.connect(sys.argv[2]);s.backup(d);d.close()" "$fdb" "$snap.part" \
            && mv "$snap.part" "$snap" && echo "$(date -u +%FT%TZ) snapshot $fn@$fat taken" >>"$LOG" || { rm -f "$snap.part"; continue; }
        fi
        fdb="$snap"
        ft=$("$PY" -c "import sqlite3,sys;print(sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True).execute(\"SELECT v FROM meta WHERE k='tick'\").fetchone()[0])" "$fdb" 2>/dev/null || echo 0)
      fi
      git -C "$REPO" show "origin/main:deploy/$sc" >/dev/null 2>&1 || { echo "$(date -u +%FT%TZ) fork $sn: deploy/$sc not on main" >>"$LOG"; continue; }
      mkdir -p "$P/side/$sn/src"
      tar -C "$fcode" --exclude=.git --exclude='*.db' --exclude='*.db-wal' --exclude='*.db-shm' -cf - . | tar -x -C "$P/side/$sn/src"
      mkdir -p "$P/side/$sn/src/deploy"; git -C "$REPO" show "origin/main:deploy/$sc" >"$P/side/$sn/src/deploy/$sc"
      git -C "$REPO" show origin/main:fork.py >"$P/side/$sn/fork.py"
      [ -f "$P/side/$sn/src/sidereport.py" ] || git -C "$REPO" show origin/v4:sidereport.py >"$P/side/$sn/src/sidereport.py" 2>/dev/null
      rs=""; case "$sr" in reset:*) rs=${sr#reset:};; esac
      if ( cd "$P/side/$sn" && "$PY" fork.py "$fdb" side.db --parent "$fpar" --config "src/deploy/$sc" --note "Landnam Labs: $sn" \
             ${rs:+--reset-memory "$rs"} ) >>"$P/side/$sn/run.log" 2>&1; then
        ( cd "$P/side/$sn" && LANDNAM_EXPORT_DIR= exec nohup setsid "$PY" src/run.py \
          --config "src/deploy/$sc" --db side.db --ticks "$st" >>run.log 2>&1 ) 9>&- </dev/null &
        echo "$(date -u +%FT%TZ) fork $sn of $fn at turn $ft started for $st turns ($sc${rs:+, memory reset $rs})" >>"$LOG"
      else echo "$(date -u +%FT%TZ) fork $sn of $fn failed, see side/$sn/run.log" >>"$LOG"; fi
      continue;;
    esac
    case "$sc" in config.*.toml) ;; *) sc=config.side.toml;; esac
    if [ -n "$sn" ] && [ -n "$sb" ] && [ ! -e "$P/side/$sn" ]; then
      if git -C "$REPO" fetch -q origin "$sb" >>"$LOG" 2>&1; then
        mkdir -p "$P/side/$sn/src" && git -C "$REPO" archive FETCH_HEAD | tar -x -C "$P/side/$sn/src"
        [ -f "$P/side/$sn/src/deploy/$sc" ] || sc=config.side.toml
        ( cd "$P/side/$sn" && LANDNAM_EXPORT_DIR= exec nohup setsid "$PY" src/run.py --config "src/deploy/$sc" \
          --db side.db --ticks "$st" >>run.log 2>&1 ) 9>&- </dev/null &
        echo "$(date -u +%FT%TZ) side world $sn started from $sb for $st turns ($sc)" >>"$LOG"
      fi
    fi
  done
  if [ -n "$LANDNAM_EXPORT_DIR" ]; then
    for d in "$P"/side/*/; do [ -f "$d/side.db" ] || continue; n=$(basename "$d")
      { "$PY" "$d/src/sidereport.py" --db "$d/side.db" 2>&1; echo; echo '## Log (last lines)'; echo; tail -5 "$d/run.log" 2>/dev/null | cut -c1-300 | sed 's/^/    /'; } \
        >"$OPS/side-$n.md.tmp" && mv "$OPS/side-$n.md.tmp" "$OPS/side-$n.md"
      # Everything it recorded, for outside review (17 Dec 2026): written again at most every 30 minutes while it runs.
      x="$OPS/side-$n-full.jsonl.gz"
      # Also once more after it stops (18 Dec 2026): a world that ended within 30 min of its last export kept a stale one.
      # The database writes into side.db-wal first (WAL mode), so the newer of the two says when it last changed.
      dm=$(stat -c %Y "$d/side.db" "$d/side.db-wal" 2>/dev/null | sort -n | tail -1); xm=$(stat -c %Y "$x" 2>/dev/null || echo 0)
      if [ -f "$REPO/sideexport.py" ] && { [ $((dm - xm)) -gt 1800 ] || { [ "$dm" -gt "$xm" ] && [ $(( $(date +%s) - dm )) -gt 300 ]; }; }; then
        # 18 Dec: an export that fails leaves its last lines in side-<name>-export.txt (beside state.json) for review
        if nice "$PY" "$REPO/sideexport.py" --db "$d/side.db" --out "$x.tmp" >"$d/export.log" 2>&1; then mv "$x.tmp" "$x"
        else { date -u +%FT%TZ; tail -15 "$d/export.log"; } >"$OPS/side-$n-export.txt"; fi
      fi
    done
  fi ) || true
# The main world's whole record on request (20 Dec 2026, Labs phase 1: comparing a copy with its parent).
# deploy/DRILL in the repository (30 Dec 2026, outside review B6): a word the server has not seen before runs a restore
# drill once: the newest offsite backup of the world is fetched, checked and carried two turns forward with free stand-in
# minds in an isolated folder (drill.py). The report goes beside state.json as drill-<word>.txt. Nothing else is touched.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$LANDNAM_EXPORT_DIR" ] && [ -f "$REPO/drill.py" ] || exit 0
  line=$(git show origin/main:deploy/DRILL 2>/dev/null | head -1 | tr -cd 'A-Za-z0-9._ -')
  want=$(echo "$line" | awk '{print $1}'); side=$(echo "$line" | awk '{print $2}')   # optional: a side world's name
  [ -n "$want" ] && [ "$want" != "$(cat "$DATA/drill_seen" 2>/dev/null)" ] || exit 0
  echo "$want" > "$DATA/drill_seen"; echo "$(date -u +%FT%TZ) restore drill $want started ${side:+(side world $side)}" >>"$LOG"
  if [ -n "$side" ] && [ -f "$P/side/$side/side.db" ]; then
    ( cd "$DATA" && LANDNAM_DATA="$DATA" nohup nice "$PY" "$REPO/drill.py" --name "$want" --repo "$P/side/$side/src" \
        --source "$P/side/$side/side.db" --out "$OPS/drill-$want.txt" >>"$DATA/drill.log" 2>&1 9>&- & )
  else
    ( cd "$DATA" && LANDNAM_DATA="$DATA" nohup nice "$PY" "$REPO/drill.py" --name "$want" --repo "$REPO" \
        --live "$DATA/landnam.db" --out "$OPS/drill-$want.txt" >>"$DATA/drill.log" 2>&1 9>&- & )
  fi ) || true
# deploy/EXPORT_MAIN in the repository: line 1 a word the server has not seen before, line 2 (optional) the turn the
# world must have reached first. Writes main-full.jsonl.gz beside state.json (behind Cloudflare Access). Reads only.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$LANDNAM_EXPORT_DIR" ] && [ -f "$DATA/landnam.db" ] && [ -f "$REPO/sideexport.py" ] || exit 0
  req=$(git show origin/main:deploy/EXPORT_MAIN 2>/dev/null); want=$(echo "$req" | sed -n 1p | tr -cd 'A-Za-z0-9._-')
  [ -n "$want" ] && [ "$want" != "$(cat "$DATA/export_main_seen" 2>/dev/null)" ] || exit 0
  need=$(echo "$req" | sed -n 2p | tr -cd '0-9'); now=$("$PY" -c "import sqlite3,sys; print(sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True).execute(\"select v from meta where k='tick'\").fetchone()[0])" "$DATA/landnam.db" 2>/dev/null)
  [ -z "$need" ] || [ "${now:-0}" -ge "$need" ] || exit 0
  x="$OPS/main-full.jsonl.gz"
  if nice "$PY" "$REPO/sideexport.py" --db "$DATA/landnam.db" --out "$x.tmp" >"$DATA/export-main.log" 2>&1; then
    mv "$x.tmp" "$x"; echo "$want" >"$DATA/export_main_seen"; echo "$(date -u +%FT%TZ) main world exported at turn $now ($want)" >>"$LOG"
  else { date -u +%FT%TZ; tail -15 "$DATA/export-main.log"; } >"$OPS/main-export.txt"; echo "$want" >"$DATA/export_main_seen"; fi ) || true
# Follow a being (19 Dec 2026): once a day after 18:00 UTC, the day's news about followed beings goes to landnam.world,
# which mails each follower one letter. Needs NOTIFY_SECRET in .env (the same value as the Worker secret).
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -f "$DATA/landnam.db" ] && [ -f "$REPO/notify.py" ] || exit 0
  # once an hour: does the Worker accept the server's secret? (notify-check.txt beside state.json; no secret in it)
  if [ -n "$LANDNAM_EXPORT_DIR" ] && [ "$(cat "$DATA/notify_check_hour" 2>/dev/null)" != "$(date -u +%F%H)" ]; then
    date -u +%F%H > "$DATA/notify_check_hour"
    "$PY" "$REPO/notify.py" --check --db "$DATA/landnam.db" --world "$(cat "$REPO/deploy/WORLD_LABEL" 2>/dev/null || echo world)" \
      >"$OPS/notify-check.txt" 2>&1
  fi
  [ -n "$NOTIFY_SECRET" ] || exit 0
  today=$(date -u +%F); [ "$(date -u +%H)" -ge 18 ] || exit 0
  [ "$(cat "$DATA/notify_day" 2>/dev/null)" = "$today" ] && exit 0
  echo "$today" > "$DATA/notify_day"
  "$PY" "$REPO/notify.py" --db "$DATA/landnam.db" --world "$(cat "$REPO/deploy/WORLD_LABEL" 2>/dev/null || echo world)" >>"$LOG" 2>&1 ) || true
# The weekly letter (1 Jan 2027): on Fridays after 17:00 UTC, the last seven world years go to everyone on the mailing
# list as one letter (weekly.py -> landnam.world/api/weekly -> a Resend broadcast). At most one try an hour, and never
# twice in a week once it went. A preview of the coming letter is written beside state.json once a day (weekly-preview.html).
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -f "$DATA/landnam.db" ] && [ -f "$REPO/weekly.py" ] || exit 0
  pk="$(date -u +%F) $(cat "$REPO/weekly.py" "$REPO/mailart.py" 2>/dev/null | cksum | cut -d' ' -f1)"   # daily, and whenever the letter's code changes
  if [ -n "$LANDNAM_EXPORT_DIR" ] && [ "$(cat "$DATA/weekly_preview_day" 2>/dev/null)" != "$pk" ]; then
    echo "$pk" > "$DATA/weekly_preview_day"
    nice "$PY" "$REPO/weekly.py" --db "$DATA/landnam.db" --dry --img-dir "$LANDNAM_EXPORT_DIR/weekly" >/dev/null 2>"$DATA/weekly-preview.err" \
      && cp "$DATA/weekly-preview.html" "$LANDNAM_EXPORT_DIR/weekly-preview.html"
  fi
  [ -n "$NOTIFY_SECRET" ] || exit 0
  # a test letter to one address: marketing/weekly-test.txt holds "word address" (marketing/ stays out of the public
  # copy); a new word sends one preview of this week's letter to that address only
  if [ -f "$REPO/marketing/weekly-test.txt" ] && [ -f "$REPO/mailart.py" ]; then
    wt=$(head -1 "$REPO/marketing/weekly-test.txt")
    if [ -n "$wt" ] && [ "$wt" != "$(cat "$DATA/weekly_test_seen" 2>/dev/null)" ]; then
      echo "$wt" > "$DATA/weekly_test_seen"
      "$PY" "$REPO/weekly.py" --db "$DATA/landnam.db" --img-dir "${LANDNAM_EXPORT_DIR:-$DATA}/weekly" --test "$(echo "$wt" | awk '{print $2}')" \
        2>&1 | sed 's/[^ ]*@[^ ]*/(address)/g' > "$DATA/weekly-test.txt"
      [ -n "$LANDNAM_EXPORT_DIR" ] && cp "$DATA/weekly-test.txt" "$OPS/"
    fi
  fi
  # hourly: how many are on the mailing list (numbers only), for the keeper, in landnam-ops/subscribers.txt
  if [ "$(cat "$DATA/weekly_count_try" 2>/dev/null)" != "$(date -u +%F%H) $(cksum < "$REPO/weekly.py" | cut -d' ' -f1)" ]; then
    echo "$(date -u +%F%H) $(cksum < "$REPO/weekly.py" | cut -d' ' -f1)" > "$DATA/weekly_count_try"
    "$PY" "$REPO/weekly.py" --db "$DATA/landnam.db" --count >"$OPS/subscribers.txt" 2>&1
  fi
  # once: sign-ups from before the letter's segment existed join it (counts only in weekly-migrate.txt, no addresses)
  if ! grep -q '"migrated"' "$DATA/weekly-state.json" 2>/dev/null && [ "$(cat "$DATA/weekly_migrate_try" 2>/dev/null)" != "$(date -u +%F%H)" ]; then
    date -u +%F%H > "$DATA/weekly_migrate_try"
    "$PY" "$REPO/weekly.py" --db "$DATA/landnam.db" --migrate-only >"$DATA/weekly-migrate.txt" 2>&1
    [ -n "$LANDNAM_EXPORT_DIR" ] && cp "$DATA/weekly-migrate.txt" "$OPS/"
  fi
  [ "$(date -u +%u)" = 5 ] && [ "$(date -u +%H)" -ge 17 ] || exit 0
  week=$(date -u +%G-W%V)
  grep -q "\"last\": \"$week\"" "$DATA/weekly-state.json" 2>/dev/null && exit 0
  [ "$(cat "$DATA/weekly_try" 2>/dev/null)" = "$(date -u +%F%H)" ] && exit 0
  date -u +%F%H > "$DATA/weekly_try"
  "$PY" "$REPO/weekly.py" --db "$DATA/landnam.db" --img-dir "${LANDNAM_EXPORT_DIR:-$DATA}/weekly" >>"$LOG" 2>&1
  [ -n "$LANDNAM_EXPORT_DIR" ] && [ -f "$DATA/weekly-last.txt" ] && cp "$DATA/weekly-last.txt" "$OPS/" ) || true
# The page's music (web/music) beside index.html; the engine itself copies only index.html.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$LANDNAM_EXPORT_DIR" ] && [ -d "$REPO/web/music" ] && mkdir -p "$LANDNAM_EXPORT_DIR/music" \
    && cp -u "$REPO"/web/music/*.mp3 "$LANDNAM_EXPORT_DIR/music/" ) || true
# What the front page calls the running world ("second test world", "third test world", "the world"); edit deploy/WORLD_LABEL.
LANDNAM_WORLD_LABEL=$(cat "$REPO/deploy/WORLD_LABEL" 2>/dev/null || echo "the test world"); export LANDNAM_WORLD_LABEL
# Moment of the day (19 Dec 2026): three moments from the world's last day for readers to vote on (moments.json beside
# state.json, carried inside featured.json by featured.py below; once a day, after 00:05 UTC so a whole world year has passed). Reads the database only.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$LANDNAM_EXPORT_DIR" ] && [ -f "$DATA/landnam.db" ] && [ -f "$REPO/moments.py" ] || exit 0
  [ "$(date -u +%H%M)" -ge 0005 ] && "$PY" "$REPO/moments.py" --db "$DATA/landnam.db" \
    --state "$LANDNAM_EXPORT_DIR/state.json" >>"$LOG" 2>&1 ) || true
# One being a day for the front page of landnam.world (featured.json beside state.json).
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$LANDNAM_EXPORT_DIR" ] && "$PY" "$REPO/featured.py" --state "$LANDNAM_EXPORT_DIR/state.json" >>"$LOG" 2>&1 ) || true
# A copy away from this server (19 Dec 2026): once a day after 01:30 UTC the newest yearly backups and any new archive
# files go to Cloudflare R2 (offsite.py). Needs R2_* in .env; the status line (data/offsite-last.txt) names no key.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$R2_BUCKET" ] && [ -f "$REPO/offsite.py" ] || exit 0
  # the status line (no key, no address in it) also beside state.json, readable from the web behind Access
  [ -n "$LANDNAM_EXPORT_DIR" ] && [ -f "$DATA/offsite-last.txt" ] && cp "$DATA/offsite-last.txt" "$OPS/offsite-last.txt" 2>/dev/null
  now=$(git show origin/main:deploy/OFFSITE_NOW 2>/dev/null | head -1 | tr -cd 'A-Za-z0-9._-')   # one extra run on request
  if [ -n "$now" ] && [ "$now" != "$(cat "$DATA/offsite-now-seen" 2>/dev/null)" ]; then
    echo "$now" >"$DATA/offsite-now-seen"; LANDNAM_DATA="$DATA" "$PY" "$REPO/offsite.py" push >>"$LOG" 2>&1; exit 0; fi
  [ "$(date -u +%H%M)" -ge 0130 ] && [ "$(cat "$DATA/offsite-day" 2>/dev/null)" != "$(date -u +%F)" ] || exit 0
  [ "$(date -u +%M)" = 35 ] || [ ! -f "$DATA/offsite-last.txt" ] || exit 0       # a failed day is tried again hourly
  LANDNAM_DATA="$DATA" "$PY" "$REPO/offsite.py" push >>"$LOG" 2>&1
  grep -q "offsite: ok" "$DATA/offsite-last.txt" 2>/dev/null && date -u +%F > "$DATA/offsite-day" ) || true
# Discord (19 Dec 2026): new firsts and the moment of the day go to #moments through a webhook, word for word from the
# record. Needs DISCORD_WEBHOOK in .env; without it nothing is sent.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$DISCORD_WEBHOOK" ] && [ -f "$DATA/landnam.db" ] && [ -f "$REPO/discord.py" ] || exit 0
  DISCORD_STATUS="${OPS:-$DATA}/discord-last.txt" LABS_DISCORD_ITEM="$REPO/deploy/LABS_DISCORD.json" \
    LABS_DISCORD_STATE="$DATA/discord-labs-state.json" \
    "$PY" "$REPO/discord.py" --db "$DATA/landnam.db" --moments "${LANDNAM_EXPORT_DIR:-$DATA}/moments.json" >>"$LOG" 2>&1 ) || true
# How the known world grew, for the map on landnam.world (history.json beside state.json; at most every 30 minutes).
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$LANDNAM_EXPORT_DIR" ] && [ -f "$DATA/landnam.db" ] && "$PY" "$REPO/history.py" --db "$DATA/landnam.db" \
    --state "$LANDNAM_EXPORT_DIR/state.json" >>"$LOG" 2>&1 ) || true
# Tell of the world on X: at most one post a day, taken from the world's own record. Without the X keys in .env it
# does nothing; without X_LIVE=1 it only writes what it would have posted to data/xposts.json. data/X_STOP stops it.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$X_API_KEY$X_CLIENT_ID" ] && cd "$DATA" && "$PY" "$REPO/xpost.py" run --state "${LANDNAM_EXPORT_DIR:-$DATA}/state.json" \
    --log "$DATA/xposts.json" --world "$(cat "$DATA/epoch" 2>/dev/null)" --db "$DATA/landnam.db" >>"$LOG" 2>&1 ) || true
# Image upload check (17 Dec 2026): when deploy/X_MEDIATEST changes, upload marketing/img/test.png once and post
# nothing. The result (no keys in it) and the list of posts made from here go beside state.json for review.
( set -a; [ -f "$DATA/.env" ] && . "$DATA/.env"; set +a; OPS="$(dirname "${LANDNAM_EXPORT_DIR:-$DATA/x}")/landnam-ops"; mkdir -p "$OPS" 2>/dev/null
  [ -n "$X_CLIENT_ID" ] || exit 0
  want=$(md5sum "$REPO/deploy/X_MEDIATEST" 2>/dev/null | cut -c1-32)
  if [ -n "$want" ] && [ "$want" != "$(cat "$DATA/x_mediatest_seen" 2>/dev/null)" ]; then
    echo "$want" > "$DATA/x_mediatest_seen"
    cd "$DATA" && "$PY" "$REPO/xpost.py" mediatest --log "$DATA/xposts.json" >>"$LOG" 2>&1
  fi
  if [ -n "$LANDNAM_EXPORT_DIR" ]; then
    for f in x-mediatest.txt x-posted.json notify-last.txt; do [ -f "$DATA/$f" ] && cp -u "$DATA/$f" "$OPS/$f"; done
  fi ) || true
}
# The whole script is read before any of it runs, so a pull that replaces this file cannot upset it.
# "9>&-" above: the world must not inherit the lock held by tick.sh, or no later update would ever run.
main; exit 0
