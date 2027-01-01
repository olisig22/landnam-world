# Opening the public world (written 30 Dec 2026, after the outside review)

Everything here is done through the repository; the server follows it within a minute (deploy/supervisor.sh).
Nothing opens on a clock: the entrance on landnam.world shows only when site/opening.json names the running world's
own id, engine and rules, and that world has finished a turn.

## Go / no-go (before 23:00 UTC, 31 Dec)

- Dress rehearsal `dress` (the exact opening config at public pace, all nine kinds) checked against its manifest.
- Restore drill of a 4.0 candidate through the offsite store passed (DRILL `drill-rc2-a rc2`).
- rc2 (release candidate, deploy/SIDE) reviewed in full: all nine kinds act; no unexplained stand-ins; decisions carry
  origin, outcome, rules hash, tokens and cost; births with one dead parent happen; no inherited or adopted recipes.
- Restore drill passed on the newest offsite backup (deploy/DRILL; drill-<word>.txt beside state.json).
- Óli's decisions (29 Dec): extinction is final (`reawaken_after_years = 0`; new kinds only when new models come out);
  model text on the public page passes the publication filter (landnam/pubfilter.py); the $250 ad is held; Óli
  launches personally on Hacker News and LinkedIn on 1 January.
- No go: site/opening.json `state = "delayed"` with a one-line note. The test world keeps running; nothing else changes.

## Steps (31 Dec, from 22:30 UTC; revised after the second outside check)

The opening config has `start_at = "2027-01-01T00:00:00Z"`: a world started early is created (its id, rules and
settings are fixed then) and waits, saying "The world starts at 00:00 UTC on 01 January 2027." Its first turn is taken at
midnight. So the switch is done calmly before midnight and checked before anything opens.

1. Merge v4 into main. Tests pass: `python3 tests/test_engine.py config.toml deploy/config.side.toml` and
   `node tests/worker.test.mjs`.
2. deploy/WORLD_CONFIG = `deploy/config.open.toml` (read by the supervisor when it starts the world, from the commit
   it has just checked out). Check the config hash afterwards (step 6): a `LANDNAM_CONFIG` in the server's .env would
   override it, and the hash shows it.
3. deploy/WORLD_LABEL = `the world`. deploy/WORLD_EPOCH: next number (14 today). The new epoch moves the old database to
   data/old/ and clears the public folder to old/epoch-N.
4. deploy/UNFREEZE: a new word. deploy/FREEZE stays: the server refreezes at this commit.
5. Push by 23:00 UTC. Within a minute the new world exists and waits for midnight.
6. From dataservice.is/landnam/state.json take `world_id`, `version`, `prompt_hash`, `config_hash`. Check
   `config_hash` equals `python3 tools/confighash.py deploy/config.open.toml` and `version` is 4.0. Check `tick` is 0
   and the status says it starts at 00:00 UTC.
7. Put the four values in site/opening.json as `world_id`, `engine`, `prompt`, `config`, with `state = "open"` and
   `url = "https://dataservice.is/landnam/"` (the live view; landnam.world has no /live/ page). Push before 23:45. Until the world has finished its first turn the page says it is being
   confirmed; it opens by itself right after the first turn. A test world, a copy (forks get a new id), a restore of
   another world or a world with other settings cannot match all four.
8. After 00:00: landnam.world/api/status says `live: true`. The first turn's decisions have origins, parse status and
   the rules hash (`sidereport.py --db data/landnam.db` on the server, or the next side report).
9. Restore drill of the new world on 2 January after its first offsite copy (deploy/DRILL, a new word).

## Rehearsed

`bash tools/rehearse_launch.sh .` runs these steps with the real supervisor on a throw-away copy, with stand-in minds:
13 of 13 checks passed on 30 Dec 09:27 UTC (after it found, and we fixed, that a default written in the supervisor
script would have started the new world on the old config).

## If something goes wrong

- The world does not start: data/landnam.log on the server (supervisor lines), status line in state.json.
- Wrong world shown: opening.json back to `pending`; the Worker then shows the countdown text, never a test world.
- A model is down: the world waits 10 minutes, then that kind acts by stand-in, shown in the status line.
