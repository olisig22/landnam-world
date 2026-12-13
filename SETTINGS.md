# Landnám: settings in force

One place that says what the numbers are. Change this file whenever a default changes.

## Engine 3.1 (13 Dec 2026)

| Setting | Value | Since |
|---|---|---|
| One world year | 120 turns (one real day at 720 s per turn) | 2.5 |
| Cold season | last 30 turns of the year | 2.0 |
| Lifespan | 3,600 turns = 30 years, +/- 20% per being | 2.5 (was about 2 years in 2.1) |
| Can have children | from 5 to 20 years old (600 to 2,400 turns) | 2.5 (was from 20 turns in 2.1) |
| Between children | 2 years (240 turns) | 2.5 |
| Founders | start as adults | 2.5 |
| Abilities | only from things beings have made (`rules.discovery`) | 3.0 |
| Words | made-up words for raw things, kinds of land and the liquid; "cold season", "warm season" | 3.0 |
| Writing | needs a made thing to write with | 3.0 |
| Likeness label ("much like yours") | off; beings get the plain description only (`rules.likeness_label`) | 3.1 (was on) |
| List of what things can be good for | kept in the rules | 3.0 |
| Clumsiness | 45% of tries spoiled, minus 12 points per skill level (max 3), plus 10 for things 3+ steps from the land | 3.0 |
| Chance a fitting pairing gives something | 55% / 42% / 36% for 1 / 2 / 3+ steps from the land (fixed per world) | 3.0 |
| Greatness of a place | 1, 2, 3 at 8, 24, 56 points | 3.0 |
| Drought, sickness | 25%, 20% a year | 2.0 |
| Quake, flood, ashfall | 4%, 6%, 4% a year in a world; off in the lab unless set | 3.1 (were 8%, 12%, 8%) |

## The closed test world (`deploy/config.prufa.toml`)

Nine peoples, 4 founders each, at most 45 beings, at most 7,000 model calls a day. Five in the cloud
(claude-haiku-5-5, gpt-5.6-luna, gemini-3.1-flash-lite, deepseek-flash with thinking off,
grok-4.20-0309-non-reasoning) and four open models on the GPU machine through Ollama, a token gate and a tunnel
(llama3.1:8b, qwen3:8b and gemma4:e4b with thinking off, mistral-nemo). While HBStatz Vision holds the card the
whole world waits. Kept for later: `config.fimm.toml` (the five cloud peoples only) and `config.spegill.toml`
(five peoples on one model).

## Guards and watch-keeping (13 Dec 2026, after the review of the status paper)

- The world stops itself if fewer than 25 beings are alive (`[guard] min_population`); it writes `data/HALTED`
  with the reason and waits until the keeper deletes that file.
- It pauses for the rest of the day (UTC) once model calls have cost 10 dollars (`max_cost_per_day`), worked out
  from the tokens each provider reported and the list prices in the config.
- While a model does not answer, or the shared graphics card is busy, the whole world waits and the page says
  since when. No being loses a turn.
- The page shows, per model: empty answers, unreadable answers, tokens out per call, the largest prompt against
  what the model can take in (warning above 85%), and cost.
- A backup of the database is kept at the end of every world year (the last three).
- **Frozen.** `deploy/FREEZE` is in the repository, so the server stays at that commit: engine, rules and
  settings do not change. Only `web/` follows the repository. To follow it again: remove `deploy/FREEZE` from
  the repository, then delete `data/FROZEN` on the server.
- **Design rule.** The main world is a story: random homelands, unequal luck, nine unlike models. It is not used
  to compare models. Comparison belongs to the lab: even ring, places and bodies rotated, same seeds.

## What is measured for discovery (3.1)

Every try is one row in the `attempts` table: who, which two things, which way, and whether it was spoiled by
clumsiness, could not work at all (the way does not suit those things), gave nothing, or made something. Every
recipe a being comes to know is one row in `learned` (found itself, or taught and by whom). Rates leave clumsy
tries out. Two rule-based yardsticks exist for the lab: `tinker` (tries pairings blindly) and `tinker_new`
(never repeats a pairing).
