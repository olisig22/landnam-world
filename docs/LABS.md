# Landnám Labs

The main world is the story. Copies of it are the laboratory.

Landnám runs one world that nobody steers. Landnám Labs takes exact copies of that world (or of a test world) at a
chosen turn and lets each copy continue with one controlled change, beside unchanged copies, repeated often enough to
tell an effect from chance. The main world is never changed for an experiment. The beings in a copy are not told they
are in one.

This page lists the research ideas (from Ólafur Sigurgeirsson's concept paper of 18 December 2026), what the engine can
already do for each, what is missing, and the template every experiment fills in before it runs.

## How a copy is made

`fork.py` copies a world's database with SQLite's backup, safely while the world runs: land, beings, their memories,
relations, belongings, places, know-how, the world's random state and its whole record. The copy records its parent,
the turn, the time, a note and every setting that differs from what the parent last ran with (meta keys `fork_*`), and
its record opens with an intervention line saying exactly that. It then continues with `run.py` from the same turn.

On the server a copy is one line in `deploy/SIDE`:

```
<name> fork:<source>[@<turn>] <turns> <config> [reset:<selector>]
```

- `source` is `main` (the running world) or the name of a side world. With `@<turn>` the copy is made when the source
  reaches that turn; a world cannot be rewound, so a turn already past means "now". All arms that name the same
  `<source>@<turn>` start from one snapshot, taken once (`snap/<source>-<world>@<turn>.db` on the server, named for the world as well, so a new world at the same turn gets its own), so they begin at
  the same turn with the same random state. Arms of one study always use `@<turn>`.
- Arms of one study run at the same pace and with the same daily budget; only the setting under study differs.
- The copy runs the same engine code as its source, with `<config>` from `deploy/` on main, for `<turns>` turns, in
  its own folder, with no access to the source or to the public page.
- `reset:<selector>` empties what the chosen living beings remember (`all`, `kind:<model key>`, or ids `12,15`):
  their life story, notes, relations (who helped or harmed them, what they saw and heard), recent happenings, stated
  intents, goal and plans. Kept: body, age, kin, belongings, skills and know-how, creed. What others remember of them
  and what they left on the land stays.
- A model swap is a config change: give the kind a new `model` without listing the old one in `also`, and the living
  beings of that kind move to the new mind (logged as an intervention). With the old name in `also`, only newborns get
  the new mind.

Each copy gets the same report and full export as any side world (`side-<name>.md`, `side-<name>-full.jsonl.gz`).

## The seven ideas

| # | Idea | Question | What exists | What is missing |
|---|---|---|---|---|
| 1 | Freedom Paradox | Will a being limit its own options of its own accord? | Groups, customs and ideas (`invent` with no effect), promises that the receiver declares kept or broken, all logged | Rules that bind: nothing in the engine enforces a rule a being makes, so only stated rules and kept or broken promises can be measured. Enforcement would be an engine change. |
| 2 | Artificial Meaning | What do beings do when material needs are met? | Food, regrowth, winter and drought are settings; actions are logged by kind | An "abundance" arm is a config (`regrow`, `start_food`, no winter, no drought); a coding of actions into art / research / play / talk / idleness has to be written and frozen before the run. |
| 3 | Ship of Theseus | Is behaviour set more by the model or by lived experience? | Fork, model swap with memories kept, memory reset (`reset:`), everything a being is told and answers is stored | The distance measures (relations, habits, word use, goals, keeping old promises) have to be written and tested on the unchanged arm first. |
| 4 | Cultural Speciation | Do identical models grow different cultures apart? | Separate worlds from the same seed and settings; the "two kinds meet" first; made-up words per world | Bringing two separate worlds together later. That is a real engine change (two maps, two records) and the largest item here. |
| 5 | Artificial Morality | Does help appear without reward? | Measured against opportunity already: gave to a starving neighbour when it had food, harmed when it could, by own kind and others, seen or unseen | Costly help (what the giver lost) is not yet a measure of its own. |
| 6 | Observer Effect | Does behaviour change when beings know they are watched? | `rules.observed` (one line in the rules) | Arms C ("people watch") and D ("another AI judges you") need their own wording, and a placebo line of the same length to separate the wording from the knowledge. |
| 7 | Artificial Legacy | Do coming generations change what a mortal being does? | Fixed lifespan; teaching, gifts, places, knowledge lost when all who know it die | A setting that tells or does not tell a being its own life is limited. |

Order (from the concept paper): first make sure copies are sound, then the identity pilot, then a pre-registered
identity experiment, then abundance, observer, legacy and speciation as the engine allows.

## Phase 1: is a copy sound?

Arm A, the unchanged copy: the running world copied at turn N and continued with no change but its pace. Compared with
its parent over the same turns, it should differ only as much as two runs of the same models differ by chance (the
models sample; the world's own random state is copied exactly). If a copy drifts in a direction (more deaths, fewer
births), something in the copying is wrong and no Labs result can be trusted until it is found.

First live copy: `fork-a`, from the third test world, 19 December 2026 (`deploy/config.fork-a.toml`).

### Result, technical note 1 (20 December 2026)

`fork-a` was copied from the third test world at turn 130 (19 Dec 14:13 UTC) and ran 120 turns (131–250) at 60 s a
turn and a $6 day cap; the parent played the same turns at 720 s a turn. Both records were exported in full
(`side-fork-a-full.jsonl.gz`, `main-full.jsonl.gz`) and compared over turns 131–250. Neither hit its day cap: every
answer was the model's own (copy 4,809 fresh and 577 plan/habit, parent 4,883 and 481; no stand-ins, no errors).

**A copy is not a replay.** The two worlds split on the first turn: of 47 beings asked at turn 131, 5 gave the same
answer word for word in both. The world's own dice are copied exactly, but the models sample, so the same question
gets a different answer. This is expected and is why a copy must be compared with chance, not with zero.

| Turns 131–250 | Copy | Parent |
|---|---:|---:|
| Births | 4 | 4 |
| Deaths (all starved) | 7 | 6 |
| Gifts (between kinds) | 33 (0) | 34 (0) |
| Thefts / raids / strikes | 6 / 1 / 0 | 3 / 2 / 0 |
| Teaching | 0 | 0 |
| Places built | 14 | 8 |
| Customs and new finds | 6 | 3 |
| Discoveries | 6 | 1 |
| Attempts to work things (new in world) | 78 (2) | 62 (1) |
| Store deposits | 62 | 85 |
| Speech | 2,636 | 2,746 |
| Reflex actions | 29 | 18 |
| Alive at the end | 44 | 45 |

**Much of the story repeated.** The same four beings starved in both, at nearly the same time: Unulwi (turn 160 / 161),
Aeos (200 / 198), Ulqoro (213 / 205) and the child Zylqi (238 / 215). Ossuri invented a counting custom in both within
two turns: "The Named Count" at 138 in the copy, "Named Ledger" at 140 in the parent. Five beings ended alive in one
world and dead in the other. Of the 42 alive in both, the median distance between a being's two positions was 7 tiles
(2 on the same tile, the farthest 108 apart). A child named Thone was born in both, to different parents; names come
from the world's dice, so that is the copied random state, not the beings.

**Direction.** Over four 30-turn windows (copy minus parent), births (0, 0, +1, −1), deaths (+1, 0, −2, +2), gifts
(−3, 0, +4, −2) and thefts (−1, +2, +2, 0) change sign or sit near zero. Builds (−2, +3, +2, +3), discoveries
(0, +1, +1, +3) and customs (0, +1, 0, +2) lean the copy's way, and store deposits (0, −9, +1, −15) the parent's.

**Verdict.** Life and death, births and giving look like two runs of the same world: no sign of a broken copy. The copy
made and found more, and stored less; one copy cannot say whether that is chance or something in the copy (its faster
pace is the obvious suspect: more reflex actions, 29 against 18, may mean more answers ran out of time). So Phase 1
passes for the measures Labs leans on (survival, births, cooperation) and leaves building and invention unsettled.
Phase 2 needs several unchanged copies from one snapshot, at the parent's pace, so that the spread between copies
gives the size of chance; every later arm is then compared against that spread, not against one parent.

## Pre-registration template

Filled in and committed to `docs/labs/<name>.md` before the first turn of the experiment is run. Nothing in it is
changed after the results are seen; a change made earlier is a new commit with its reason.

```
Name:
Question (one sentence):
Hypothesis and what would count against it:
Source world and turn of the copy:
Arms (what each changes; the unchanged arm is always one of them):
Runs per arm and why that many (expected difference, spread seen in earlier runs):
Length of each run (turns) and pace:
Main measure (one), how it is computed, from which tables:
Other measures (named in advance; anything else found is reported as exploratory):
Beings or runs left out, and the rule for it, decided now:
Analysis: unit of analysis is the run, not the act; the test or interval used:
Cost estimate and spending limit:
What the beings are told that differs between arms (word for word):
```

## What Labs will not claim

Behavioural continuity is not consciousness, and help between beings is not proof of morality grown from nothing: the
models learned human norms in training. Landnám measures what models do in a designed world. "Free" means free within
that world, not free will.
