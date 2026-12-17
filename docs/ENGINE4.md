# Engine 4.0: a world without a ceiling

Status: in progress on branch `v4`. 3.5 on `main` is untouched and is the fallback for 1 January.
Gate: 28 December. 4.0 opens the world only if it passes; otherwise the world opens on 3.5.

## Principles (Óli, 16 Dec)

1. No rules about what gets invented. The engine has no notion of a boat, a medicine or a bomb. It computes
   consequences from natures, ways of working and assembly. What comes of it may help or harm.
2. Beings can change the land around them by what they do and what they put together. The tile remembers.
3. No caps. Every magnitude can keep growing; growth costs more and more, it never stops.
4. Not Earth-like on purpose. Nothing is named for the beings.

## Done

- `landnam/craft4.py`: nine natures (adds volatile, potent, bright), powers as magnitudes instead of a list of
  uses, `assemble` (2-5 parts, nestable), `loose` (what a thing does to a place). Sampled over 40 worlds.

- Engine (`physics = 4` under `[rules]`): powers drive every effect, actions `assemble` and `release`, land memory
  (richer, poorer, fouled, burnt, broken open, laid, filled in), several tiles per turn with glide, anything can be
  eaten. Mock run of 1,500 turns passes; 3.5 runs give the same end state on this branch.

## To do, in order

1. (done) Engine switch `physics: 4` in config: use Craft4, `bonus()` reads powers (floor of magnitude), text shown
   to beings uses `describe()`.
2. (done) Actions `assemble` and `release` (with optional direction for water). Rules text for both, neutral.
3. (done) Tile memory: fertile, tainted_until, opened, paved, fill points; persisted; shown in what a being sees.
4. (done) Movement: glide gives extra ground per turn; float crosses water; bear scales carrying.
5. (done) Places built from made things: a place's powers come from what was added (workshop, path, crossing).
6. (done) Population: remove max_population; fixed calls per kind per turn, the rest follow their own plans.
7. (done) Long pressures: slow climate drift, depletion of often-gathered tiles.
8. (first pass done: 5,000 mock turns, about the same births and deaths as 3.5; enrich, sight, warmth and
   reach of voice made unbounded with diminishing steps) Mock runs of 5,000 turns; exploit hunt (free food or energy loops, runaway growth, cost growth).
9. Fast test world on a second instance, 30-50 world years, 20-27 December.

## Settings added

- `[rules] physics = 4` turns all of this on. Without it the engine is 3.5.
- `[sim] calls_per_kind = N`: how many beings of each kind are asked afresh per turn (0 = everyone). The rest carry
  on by habit (eat if hungry, else continue what they were doing). This, not a population cap, bounds cost.
  `max_population` is ignored under physics 4.

## Known gaps before the gate

- Mock minds never reach high populations, so the attention budget is only lightly exercised. The fast test world
  must show cost staying flat as numbers grow.
- Balance of burst, foul and mend near home is untested with real models.
- Passengers are in (16 Dec): follow {who} goes along when the other moves, as many as its float, glide or bear allows.

## Exploit hunt, first pass (16 Dec, 6,000 mock turns = 50 world years)

No energy or health above the limits, no carrying above capacity, population between 18 and 41 with no cap,
richer ground bounded (largest change +0.26), powers grow slowly (largest 2.0 at tier 4). New made things kept
appearing through all 50 years. Mock minds never fill water or lay paths, so those two are untested at scale.

## Own review of smoke-5, -6 and -7 (17 Dec)

Read through the full records (about 12,000 answers per run; package built with `tools/reviewpack.py`). Fixed on v4:

- **'say' given as the action** (Gemini 51 times in smoke-6, GPT 17, Grok 14): the words were lost and the turn counted
  invalid. Now read as speech plus rest, counted `said_as_action`. Also: a whole action put inside "action", 'go' for
  move, 'drop' for put.
- **"Raid" said too much.** Taking from a place someone else raised was logged as a raid and made every witness think
  worse of the taker, even when the builder had asked for it. Under 4.0 the world no longer judges it: it is logged as
  taking (with who raised the place) and the beings who saw it judge it themselves.
- **No pregnancy.** New setting `gestation` (turns; 0 = born at once, as before). The child comes at the living parent;
  if both parents die first it is never born. Óli 17 Dec: 20 turns in 4.0 (`deploy/config.side.toml`, and the 4.0 world when it is set up).
- Not changed, noted: speech is about 17 lines a turn and much of it narrates the speaker's own action ("I gather ...,
  I speak truly"); about 1-4% exact repeats. Grok never makes a plan. No one has assembled yet.

## Temperament experiment (agreed with Óli 17 Dec, after three outside reviews)

Four arms x three seeds x 400 turns, five cloud models, everything else as `config.side.toml` (gestation 20, all fixes):
`none` (no temperament told), `cur` (only curiosity told), `agg` (only aggression told), `all` (all five).
`tell_traits` may now be a list of trait names; a being whose listed trait is middling is told nothing.
Configs: `deploy/config.exp-<arm>-s<seed>.toml`, seeds 11, 23, 37. Started through deploy/SIDE on main, one seed
(four worlds) at a time. Measures fixed beforehand: work attempts and new made things per kind, deliberate strikes
(by how many different beings), deaths by cause, share of valid actions by origin. The world is the unit: 3 per arm.

## Ice (Óli 17 Dec)

In a hard winter (chance `ice_chance` 0.33 a winter, more when the long weather has turned lean) the water within
`ice_reach` (3) tiles of any shore freezes and can be walked on. Beings see "ice (frozen water; it will not last past
winter)" where it is; they are told nothing beforehand. When the winter ends anyone still on the water struggles ashore,
worn out. First walk onto the ice is a recorded first. Measured: on the test seeds the home islands lie 23 (seed 37) and
58 (seed 23) water tiles apart, so shore ice alone does not join them; the opening map needs narrower straits for it to
matter (a choice of map, open).

