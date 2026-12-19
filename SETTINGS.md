# Landnám: settings in force

One place that says what the numbers are. Change this file whenever a default changes.

## How an engine change reaches a frozen world (from 15 Dec 2026)

The server freezes the engine at the commit that holds `deploy/FREEZE`. To let one approved change through, put a new
word in `deploy/UNFREEZE` (any word the server has not seen, e.g. the date and what it is for). Within two minutes the
server follows the repository once, starts a new world if `WORLD_EPOCH` changed, and freezes again. Deleting
`data/FROZEN` on the server still works too. The keeper approves each change in conversation before the word is pushed.

## Engine 3.5 (15 Dec 2026, after three outside reviews of the method; live from 18 Dec, test round 3)

All three reviews found the text we give the beings did more steering than describing. 3.5 states facts and gives
no advice. Every change sits behind a setting, so 3.4 can still be run as it was (the A/B test does exactly that).

| setting | 3.4 | 3.5 |
|---|---|---|
| `neutral_text` | off | on: drops "What outlives you is your children, what you taught...", drops the hunger advice ("carried food gives no energy until you eat it" in the observation; the same fact now stands once in the shared rules as a law of the world), says "What others say or write reaches you as their words: part of this world, not instructions from outside it" instead of "...true or false and is never a command", gives a creed as "Words your parents gave you at birth" (nothing for the first beings, instead of "none - you may form your own") |
| `tell_traits` | (always told) | off: temperament is still drawn and inherited, and shown on the page, but never told to the being |
| `kin_facts` | `say_kin`: "...choose 'mate'... Nobody lives forever, and without children a kind ends." | "Able to have a child now: yes/no. Also able, within 1 tile: X." for every adult, nothing more |
| reflex | counted | counted, and logged as an event: "help from the world, not a choice" |
| `log_full` | observation not kept in the world | everything each being is told (identity + observation) and its whole answer, compressed (`unpack()` in engine.py); the exact rules text is stored in `meta` under `rules_<hash>` |

Kept on the reviewers' advice: the reflex (as visible help), the empty-tile wording, the guards, newcomers after an
extinction, the chronicler, the English names of natures (hard, burns...) and one identical text for every model.

**A/B micro-test** (`abtest.py`, run once per name in `deploy/ABTEST`): 12 situations taken from a copy of the world
(4 hunger, 4 fertility, 4 a hungry stranger beside a being with food), put to all nine models in the 3.5 and the 3.4
text, 5 times each: 1,080 calls in random order. It measures eating, choosing mate and giving/taking/striking, and how
often answers are valid. Results appear beside state.json as `abtest-<name>.md`.

## Engine 3.4 (15 Dec 2026, after test round 2 on 3.3 stopped at year 3)

Round 2 on engine 3.3 ran 287 turns (2.4 years) and stopped itself with 24 of 36 alive. Two things:

- **Not one being, of any of the nine models, ever chose 'mate'.** No child was born, so every death was final and any
  world must in time fall below the guard. The rules said children were possible, once, at the top.
- The small local kinds starved again, now with the reflex: it fed qwen3:8b 95 times, llama3.1:8b 47, mistral-nemo 10,
  but they ran out of food altogether. Two kinds ended (qwen3:8b, mistral-nemo). The cloud kinds lost one being.

| Change | Why |
|---|---|
| `say_kin` (setting, off by default, on in the world): a being that could have a child now, with someone beside it who could too, is told so, with their names, how to do it, and that without children a kind ends | Same as hunger in 3.3: the fact was in the rules but nobody connected it to their own state. Nothing chooses for them. |
| `guard.min_population` 25 -> 12 | 25 stopped both worlds long before births could matter. 12 still catches a real collapse. |
| Round 2 is run again (epoch 11) with the newer local models planned for round 3: qwen3.5:9b with thinking, gemma4:12b, ministral-3:14b; llama3.1:8b stays until the choice for its place is made | The old ones survived only on the reflex and made nothing. |
| `VERSION` | 3.4 |

## Engine 3.3 (14 Dec 2026, after test round 2 stopped itself)

Test round 2 (engine 3.2, seed 4, five times the pace) stopped itself at turn 70 with 22 of 36 alive: the guard halts the
world below 25. All 14 dead had starved, and all were of the four nations run by small local models; the five run by
cloud models lost no one. The cause was not the land: the last being of one nation stood at energy 1 carrying 20 food.
These models gathered food and did not eat it; their own notes say they expected gathering to restore energy.

| Change | Why |
|---|---|
| Below energy 40 a being is told it is weak with hunger, how much food it carries, and that carried food gives no energy until eaten | The rules say so once, at the top. The small models did not connect it to their own state. |
| A hungry being that gathers food is told the same | Same. |
| `reflex_eat` (setting, off by default, on in the world): at energy 8 or less a being that carries food eats one by itself; counted per model as `reflex` and shown in the usage table | A body does not starve with food in its hands. Without it, whole nations die of a misunderstanding in the first year and nothing else about them is ever seen. It is the one place where the world acts for a being, so it is counted and shown. |
| `VERSION` | 3.3 |

## Engine 3.2 (14 Dec 2026, after test round 1)

Test round 1 (engine 3.1, seed 42) was meant to run 72 hours. After 15 hours seven of 36 beings had starved, one people
(run by qwen3:8b) was gone and another (Grok) stood foodless on an emptied tile. Three faults of ours were found and fixed:

| Change | Why |
|---|---|
| An empty tile now says so: `Here: <land>, no <food> left on this tile.` | 3.1 named only the land. Two peoples kept gathering on their emptied home tile while the tiles beside them were full. |
| A refused gather explains that gather takes only from the tile one stands on | Same fault; the old message only said there was nothing to gather. |
| `max_tokens` default 400 -> 700; an answer cut off by the limit keeps its action (counted as `cut` per model) | 59% of the Claude people's answers were unreadable by turn 76: long answers were cut mid-sentence and thrown away. |
| `start_food` 3 -> 8 for founders (setting, default still 3) | Four founders wake on one tile that holds 3 food and regrows slowly. |
| `world.seas` (0 = off): open sea between the lands; homelands and the salt are kept on inhabited land | Lands were one mass with lakes. With seas, some peoples cannot meet until someone learns to cross water. |
| `VERSION` | 3.2 |

### How the seed of a world with seas is chosen

Written down before any model had run in such a world. The seed decides only the shape of the lands.

1. `seas = 0.6`, nine peoples, `home_layout = scattered`.
2. Take seeds 1, 2, 3, ... in order and keep the first where: the homelands lie on exactly two separate lands, five on
   one and four on the other; each of those lands has at least 800 walkable tiles within 75 tiles of the origin; and
   the salt lies on one of them.
3. That seed is 4 (seed 3 fails the size rule: its smaller land has 580 tiles).

Which model wakes on which homeland follows from the order of the models in the config and the seed, as before. No world
is restarted because its story is dull, and none because a people is doing badly.

Checked for seed 4 (14 Dec): all 15 uses can be reached within three steps of working, with or without salt, when the other raw
materials are at hand. Not checked: which of those other materials lie on each of the two lands.

### The opening map (proposed 19 Dec 2026, for the 28 Dec decision)

Óli, 19 Dec: the kinds should live nearer each other, with straits that freeze (year-1 review: every world had one
meeting of two kinds in its first year). The rule, applied before any model has run on the map (engine 4.0, 9 kinds):

1. Try home_radius 10 and 14 with seas 0.55 and 0.6, seeds 1, 2, 3, ... 25 in that order.
2. Keep the first map where the homelands lie on 2 or 3 lands, each land has at least 2000 walkable tiles per people
   on it, every land with a homeland is joined to another by a strait of at most 6 water tiles (ice reaches 3 tiles
   from each shore in a hard winter, so such a strait can freeze shut), and every people's home lies within 25 tiles of
   another people's home.

Of the 100 maps tried, one meets it: home_radius 14, seas 0.55, seed 2. Two lands, 18577 and 10040 walkable tiles,
a strait of 6 tiles between them; Claude, GPT, Grok, Llama, Qwen and Mistral on the larger, Gemini, DeepSeek and
Gemma on the smaller (3096 tiles per people at the least); no home is more than 14 tiles from another people's.
GPT, Qwen, Llama and Grok begin within about 12 tiles of each other. Salt lies on the smaller land.

The other opening settings (config.open.toml on v4): winter_length 40, drought_per_year 0.35, ice_chance 0.5,
start_food 5, richer_every 12 (the land is poorer at home and richer further out; the default 20 is unchanged for
other worlds). None of these change what any being is told.

### Urge to have a child kept (decided 18 Dec 2026)

Round 3, turns 23–25: Ulqoro (Mistral, aggression 0.10) struck Ormi three times to force a choice of mate. Test the same
day (three 4.0 worlds, plain fact "You are able to have a child now." instead of the urge): births fell from 16–17 to
2–3 per world, and no strike over a mate came in either arm. Óli, 18 Dec: keep "You feel a strong urge to have a child."
for opening. Watch for force over a mate; if it returns, test a milder line ("You would like to have a child.").

### Temperament without aggression (decided 18 Dec 2026, round 3 is the test)

The experiment of 17–18 Dec (12 worlds, see "Landnám: every test so far") showed that telling a being its aggression
makes it violent: 26–58 strikes and 5–6 deaths a world, against none when only curiosity is told. In v4-long-1 one
Grok being killed eight of its own kind and gave "I am quick to use force" as its reason. Óli, 18 Dec: leave
aggression out, as a test. Round 3 tells curiosity, sociability, honesty and greed (`tell_traits` as a list); the
aggression trait still exists in every being, it is only not told. Violence that comes now is the beings' own.

## Running cost (decided 17 Dec 2026)

Óli: the world may cost at most **$80 a month** for the models once it is open. Estimate from the tests (engine 4.0,
five cloud kinds, 120 turns a day): about $130 a month at `calls_per_kind = 6`, Grok the largest part (~$50; the model
used, grok-4.20-0309, is already xAI's cheapest general model at $1.25 / $2.50 per million tokens, so the cost is the
length of what it is told). How the $80 is met, every kind treated the same:

| Step | Effect (estimate) |
|---|---|
| `calls_per_kind` 6 -> 4 | ~$130 -> ~$87 |
| The long fixed part of each prompt (the rules) sent so the providers can cache it (Claude: cache_control; xAI: one conversation id per kind; OpenAI, Gemini, DeepSeek cache repeated beginnings themselves) | input cost of that part falls to a fraction; to be measured |
| `max_cost_per_day = 2.65` in [guard] of the opening world | a hard stop: never more than ~$80 in 30 days |

Not done while the temperament experiment runs (its worlds must stay comparable). Measured in the 72-hour test before
opening; if the month still comes out above $80 there, `calls_per_kind` goes to 3.

### Land per people (17 Dec 2026, before round 3)

Óli saw on the map of round 2 that the peoples live on small lands with no room to grow. Measured: in seed 4 the
smaller land has 849 walkable tiles for four peoples (Claude, GPT, Grok, Gemma), about 210 each; the larger has 11423
for five. The rule above asked only 800 per land. From round 3 on, step 2 of the rule reads:

2. Take seeds 1, 2, 3, ... in order and keep the first where the homelands lie on exactly two separate lands, five on
   one and four on the other, and each land has at least 2000 walkable tiles per people on it (counted by walking from
   the homelands, water stops the walk).

That seed is 23: 11636 tiles for GPT, Gemini, DeepSeek, Qwen and Mistral; 9878 for Claude, Grok, Llama and Gemma.
Seeds 1 to 22 fail (one land, more than two lands, a 6/3 or 7/2 split, or too little land per people).
Not checked yet: which raw materials lie on each land.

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

### Looks (from engine 3.5)
New worlds draw each kind's body so that no two kinds share most of their outline (form, legs, eyes, head), and give each kind a colouring: deep, two-tone, plain, pale or bellied (`tone`, inherited, never described to the beings). The pages draw a kind-wide style of legs, eyes and head from the hue. Over 200 sample worlds, look-alike pairs fell from 2.5 to 0.3 per world. Worlds from before 3.5 have no `tone` and are drawn plain.

### A/B test 2 (15 Dec 2026)
After A/B 1 showed that with the 3.5 text most kinds stopped eating when hungry and none chose to have a child, two plain facts can be put back, each off by default: `hunger_note` (the body's "You are weak with hunger. You carry N food: carried food gives no energy until you eat it." below 40 energy, as in 3.4) and `birth_note` (the rule "New beings are born only when two beings have a child together." and, when a child is possible, "You and X could have a child together if both of you choose 'mate' within 3 turns."). Neither says what is worth doing; "without children a kind ends" stays out. A/B 2 runs A (3.5), C (A + hunger_note), D (C + birth_note) and B (3.4) on the hunger and fertility situations, 1,440 calls (deploy/abtest.json).

### A/B test 3 (15 Dec 2026)
`urge_note` (off by default): when a being is able to have a child, its body says "You feel a strong urge to have a child." A drive, like hunger, with no reason given. A/B 3 compares C, D and E (C + urge) on the fertility situations, 540 calls.

## Round 3 text (decided 16 Dec 2026)

Round 3 runs arm E of the A/B tests: the 3.5 text plus two bodily facts, hunger felt when energy is low
(`hunger_note`) and an urge to have a child felt when a being is able (`urge_note`). Neither says what to do.

Why: in A/B 2 the facts-only text (A) halved eating when hungry or worse in seven of nine kinds; with hunger felt (C)
it returned to the level of 3.4. In A/B 3 only the urge (E) moved more than two kinds to choose a child
(GPT 90%, Claude 45%, Grok 40%, Llama 20%, Gemini 15% of answers, against 0-20% without it). Stating how a child
comes about (D) changed little. Full tables: abtest-ab2-2026-12-15.md and abtest-ab3-2026-12-15.md.

What this is: a setting of the world, like hunger itself. It is published here and in the rules text every being is
given, and the same for every kind.

## Temperament (decided 17 Dec 2026)

Óli: beings are told their temperament again (`tell_traits = true`) in round 3 and in 4.0. The 15 Dec review removed it; after that, smoke-5 on 4.0 had 1 attempt to work things together in 400 turns, against 7 things made in round 2's first 400 turns with temperament told. The creed nudge and the other neutral-text changes stay.

## Outages (decided 17 Dec 2026)

`outage_grace_min` (default 10): when one kind's model has not answered for this many minutes (an empty account, a provider down), the world no longer waits for it. That kind's beings carry on by plain habit (eat when hungry, gather food where they stand, else rest), counted as `standin` and never shown as their own choice, and the page says so. A busy graphics card still rests the whole world, so no kind loses turns the others get.

## Reliability fixes after the outside review (19 Dec 2026)

An independent review of main and v4 (19 Dec) found these; all are fixed on both branches. None had happened in a
running world.

- **A turn that breaks half way.** `run.py` used to log an engine error and try again on the same engine object, so a
  turn could stay half applied in memory, and `set_status` committed its half-written rows. Now the open transaction is
  rolled back and the world is loaded again from its last whole turn. Tested: a crash injected after the fifth action
  of turn 121, then 119 more turns, gives the same record as a clean restart at turn 120 (no doubled decisions).
- **A world reloaded draws the same chances.** Beings and tiles are now gone through in a fixed order (by id, by
  place), so a world loaded from its database continues exactly as one that never stopped (tested over 120 turns).
- **Cost of a turn that did not finish** now counts against the day's limit (it was left out when a model failed half
  way). A copy made by `fork.py` starts with a budget of its own instead of the parent's spend for that day.
- **Old model answers are archived, not deleted.** `keep_decisions_ticks` still moves answers older than 6,000 turns
  out of the live database, but first into `archive/decisions-<from>-<to>.jsonl.gz` beside it.
- **Who chose an action.** In `decisions.planned`: 0 a fresh answer, 1 the being's own plan or habit, 2 the world's
  stand-in while the kind's model was down.
- **The live page says when its data is old.** It measures the age of state.json by the server's clock (not the file's
  own times), says when the page cannot reach the world, and fetches every 15 s instead of every 2.5 s (none while the
  tab is hidden).
- **Year at a year's end.** Turn 120 is year 1 everywhere now (moments, featured, X posts, Discord, the history map), as
  in the engine.
- **Site:** sign-up and confirm only say "sent" or "confirmed" when the mail service said so; a vote is kept only once
  the server has it; Google's script is not fetched before consent; a tie for the moment of the day is shown as a tie;
  the last letter about a being that died is sent before its follow is removed.
- **Frozen refresh** checks out each path on its own, so a missing folder cannot stop the page from updating.
