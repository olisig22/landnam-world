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
