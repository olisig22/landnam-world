# Opening the public world (written 30 Dec 2026, after the outside review)

Everything here is done through the repository; the server follows it within a minute (deploy/supervisor.sh).
Nothing opens on a clock: the entrance on landnam.world shows only when site/opening.json names the running world's
own id, engine and rules, and that world has finished a turn.

## Go / no-go (before 23:00 UTC, 31 Dec)

- rc2 (release candidate, deploy/SIDE) reviewed in full: all nine kinds act; no unexplained stand-ins; decisions carry
  origin, outcome, rules hash, tokens and cost; births with one dead parent happen; no inherited or adopted recipes.
- Restore drill passed on the newest offsite backup (deploy/DRILL; drill-<word>.txt beside state.json).
- Óli's decisions (29 Dec): extinction is final (`reawaken_after_years = 0`; new kinds only when new models come out);
  model text on the public page passes the publication filter (landnam/pubfilter.py); the $250 ad is held; Óli
  launches personally on Hacker News and LinkedIn on 1 January.
- No go: site/opening.json `state = "delayed"` with a one-line note. The test world keeps running; nothing else changes.

## Steps (from about 23:50 UTC, 31 Dec)

1. Merge v4 into main (engine 4.0 on main). Tests pass: `python3 tests/test_engine.py config.toml deploy/config.side.toml`
   and `node tests/worker.test.mjs`.
2. In deploy/supervisor.sh the default config becomes `deploy/config.open.toml` (it is `config.prufa.toml` today).
3. deploy/WORLD_LABEL = `the world`. deploy/WORLD_EPOCH: next number (today 14). A new epoch moves the old database to
   data/old/ and clears the public folder (state, beings, moments, featured story, history, full export go to
   old/epoch-N), so nothing of the test world can be shown as the new one.
4. deploy/UNFREEZE: a new word. deploy/FREEZE stays, so the server freezes again at this commit: the engine of the public
   world is then fixed until the keeper unfreezes it.
5. Push at about 23:58 UTC. The world starts on the next supervisor minute; its first turn comes 12 minutes later.
6. After the first turn: read `world_id`, `version` and `prompt_hash` from dataservice.is/landnam/state.json. Put them
   in site/opening.json as `world_id`, `engine`, `prompt`, with `state = "open"` and `url = "/live/"`. Push.
7. Check landnam.world/api/status says `live: true` and the entrance shows. Check the first turn's decisions have
   origins and rules hash (side report tools work on the main database too: `sidereport.py --db data/landnam.db`).
8. Run a restore drill on the new world after its first offsite copy (deploy/DRILL, a new word), on 2 January.

## If something goes wrong

- The world does not start: data/landnam.log on the server (supervisor lines), status line in state.json.
- Wrong world shown: opening.json back to `pending`; the Worker then shows the countdown text, never a test world.
- A model is down: the world waits 10 minutes, then that kind acts by stand-in, shown in the status line.
