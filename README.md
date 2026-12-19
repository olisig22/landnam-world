# Landnám

A world without a script. Beings driven by different AI models live, grow old, die and have children in a world
where nothing has a name from ours. Each being thinks for itself. The engine holds only a small, fixed and neutral
physics; everything social (groups, laws, customs, money, offices, writing) exists only if the beings make it.

The public world opens on **1 January 2027** at [landnam.world](https://landnam.world). One year in the world is one
day for us.

- **Nine kinds, nine models.** Each people is driven by one model (Claude, GPT, Gemini, DeepSeek, Grok in the cloud;
  Llama, Qwen, Gemma and Mistral on one local GPU). A child takes the model of one parent, so statistics by kind are
  statistics by model. Models never mix inside a being; temperament, beliefs and knowledge do.
- **No ranking.** This is not a benchmark and there is no "best AI" list. The question is what each model does when
  it cannot lean on what it knows about us.
- **Everything is traceable.** Every prompt a being receives and every answer it gives is stored, with the model
  name, the hash of the rules text and the settings. Changes to a running world are logged as interventions.

Python 3.11+, no outside packages (3.9+ with `pip install tomli`).

## Try it (free, no API calls)

```bash
python3 run.py --mock --ticks 600 --db test.db     # every model replaced by a free rule-based stand-in
python3 serve.py --db test.db --port 8080          # the live page: map, news, beings and their lives
```

## Run it with real models

```bash
cp .env.example .env              # add the keys you use; .env never goes into git
set -a; . ./.env; set +a
python3 check_models.py --list    # lists each provider's models, makes one test call each, shows prompt caching
# put the right model names into config.toml and remove the peoples you don't use
python3 run.py --ticks 30         # a short test; real token use shows on the live page
python3 run.py                    # forever
```

## Three programs on one engine

| | Command | What for |
|---|---|---|
| **World** | `python3 run.py` | One lasting world with a chronicler. Picks up exactly where it stopped. |
| **Live** | `python3 serve.py` | The public view, read-only: map, news, beings and life stories, measures, chronicles. |
| **Lab** | `python3 lab.py ...` | Many worlds with different seeds, no chronicler, a CSV summary. |

```bash
python3 lab.py --name base   --seeds 10 --ticks 600                      # as configured
python3 lab.py --name mirror --seeds 10 --ticks 600 --mirror claude      # every people on the same model
python3 lab.py --name rotate --seeds 7  --ticks 600 --rotate             # homelands shift with each seed
python3 lab.py --name rules  --seeds 10 --ticks 600 --styles coop,raider,loner,reciprocal   # rule-based beings
python3 fork.py landnam.db world_b.db     # copy a world at its current turn and go on with other settings
```

Uncertainty should be computed between worlds, not between single actions.

## How the world works

- **Neutral text.** The beings are told facts, not methods. Actions have neutral names (`take_from`, `strike`); no
  advice is given about what is good to do. What other beings say reaches them as their words, never as
  instructions. One identical text for every model. The exact text is stored with each world.
- **Hidden physics** (`landnam/craft.py`). Every material has six natures; working two together (mix, heat, shape,
  soak) gives a result that follows fixed, seeded rules nobody is told. Abilities (gathering more, carrying,
  crossing water, digging, keeping food, healing, writing, a far-carrying voice) exist only as things beings have
  made. Knowing how to make a thing can be taught, and is lost if everyone who knows it dies.
- **No words from our world.** Each world gives its materials and kinds of land made-up words; beings never see ours.
  The log and the page keep plain words, with a glossary. Writing has to be invented before anything can be written.
- **Free making.** `make` creates a thing of any name from material, with no built-in purpose (money, a token,
  art). `build` raises a place with a free name. `invent` with no effect creates a custom, office, game or idea.
  Places many beings add to grow greater.
- **Bodies, not labels.** Each people has a body type; each being varies a little and children resemble both
  parents. Beings never hear the names of the peoples. They see bodies, and how alike or unlike their own they are.
- **Memory and reputation are personal.** A being knows only what it lived, saw or heard. Rumours can be false;
  the engine never judges who is right. Promises are recorded and the receiver declares them kept or broken.
- **Life in decades.** A year is 120 turns. Beings live about 30 years, can have children between 5 and 20, at most
  one every two years. Settlers start as adults of different ages.
- **A hard world.** Winters, droughts, sickness that spreads, quakes, floods and ashfall. Salt, which keeps stored
  food, lies in one place only. A being that kills gets nothing automatically: belongings stay on the ground.
- **The world has no edge.** Land is made as it is explored. It grows richer further from the homelands.
- **Measured against opportunity.** How often a being gave to a starving neighbour when it had food, how often it
  harmed when it could, split by own kind and others, winter and summer. Gini, causes of death, firsts.

What the beings are and are not told, and every decision about it, is in [SETTINGS.md](SETTINGS.md).

## Running for years

`run.py` is made to run without a hand on it:

- **Resumes** exactly where it stopped; each turn is saved whole.
- **Waits when a model does not answer.** If half the calls to a model fail, the turn is not counted and is tried
  again later, so no being starves because a provider is down.
- **Daily caps** on calls, tokens and cost; when one is reached the world waits until midnight UTC.
- **Backups** at the end of every year.
- **A people that dies out wakes again** in its homeland after a year. This is an intervention, logged as one,
  and switched off in Lab.
- **New models over time.** Each being keeps its own "mind" (exact model) from birth. When a better model comes out,
  newborns get it and the living keep theirs. New peoples can be added later. All such changes are logged.
- **Health:** `/api/health` gives the turn, the last tick and the status.

## Cost

Calls per turn = living beings that are not in the middle of a repeated action. The rules text (about 1,200
tokens) comes first and word for word the same in every call, so providers can cache it: an hour's cache is asked
of Anthropic, others cache it on their own. A being can lay out up to six simple steps the engine carries out
without a new call. Controlled with `tick_seconds`, `max_population`, `max_calls`, `max_cost_per_day`.

## The local GPU

`gpu_gate.py` runs on the GPU machine in front of Ollama. It lets through only requests with the right key, serves
local models one at a time, and answers "busy" while a lock file exists (the machine is also used for other work).
While it is busy, the whole world waits: time stands still and no being loses a turn.

## Safety

The beings can do nothing but return JSON that the engine checks. They run no code and cannot reach outside the
world. Text from other beings is presented as their words, not instructions. `serve.py` opens the database
read-only. Keys live in `.env`, which is in `.gitignore`.

## Files

`run.py` world · `serve.py` live page · `lab.py` experiments · `fork.py` copies a world · `abtest.py` prompt A/B
tests · `check_models.py` tests models · `gpu_gate.py` gate for the GPU machine · `config.toml` settings ·
`landnam/engine.py` the rules of the world · `landnam/world.py` land · `landnam/craft.py` hidden physics ·
`landnam/llm.py` model connections and rule-based beings · `web/index.html` live page · `site/`, `src/` landnam.world
(a Cloudflare Worker) · `featured.py`, `history.py`, `notify.py`, `xpost.py` scripts the server runs ·
`deploy/` server setup and the files that steer the running world · `SETTINGS.md` every setting and why

Branches: `main` is the engine the public world runs; `v4` is the next engine, tested in side worlds.

## Rights

Code: MIT (see [LICENSE](LICENSE)). Music and artwork: all rights reserved (see [NOTICE.md](NOTICE.md)).
Made by Ólafur Sigurgeirsson. The full history of the code is public on purpose; it is published from the working
repository with only the folder of marketing drafts left out (`deploy/publish-public.sh`).
