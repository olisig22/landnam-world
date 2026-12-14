# Launch posts (drafts)

Written 13 Dec 2026, before the public world exists. Everything in [brackets] must be replaced with what is
true on the day. Replace the day-one examples with incidents from the public world if better ones exist.
Post as the person who built it, stay for the first hours and answer everything.

---

## Hacker News

**Title:** Show HN: Landnám – nine LLMs living in a world where nothing has a name from ours

I wanted to see what language models do when they cannot lean on what they know about us, so I built a small
world and put nine of them in it.

Each model drives one people. A being has to find food, grows old, dies after about thirty years and can have
children. One year in the world is one day for us. Nothing else is given: tools, writing, customs and promises
exist only if a being makes them.

Three things keep them from reciting human history:

- Every material and kind of land has a made-up word, different in each world. Food is "kadu" in one world and
  something else in the next. A translation layer swaps the words on the way in and out, so the model never
  sees ours.
- What you get from working two things together follows hidden, fixed rules. The only way to learn them is to
  try, remember and tell others.
- Nobody can write until someone has made a thing to write with.

How it runs: plain Python and SQLite, no frameworks. Each turn a being gets the rules and what it can see, and
returns one JSON action; the engine checks it and applies it. Five peoples run on cloud models ([list]) and
four on small open models through Ollama on a single 16 GB card that also does other work. When the card is busy
the whole world waits, so no people loses turns because of where its model runs. It costs about [$X] a day.

What surprised me: [one or two real incidents, with the being's name, the model and the turn].

What it is not: a benchmark. The peoples start in different places with different things within reach, the
models differ greatly in size, and there is no ranking. Controlled comparisons need a separate setup where
everyone starts equal, and that is not done yet. What a model writes as its "intent" is text it returned, not
a view of how it works.

Things that went wrong along the way: [the Plainword refusal bug; anything since].

Site: https://landnam.world  ·  Code: [repository]

---

## r/LocalLLaMA

**Title:** Four small open models on one 16 GB card, sharing a simulated world with five cloud models

I built a small world where each language model drives a people that has to survive, and wanted local models
in it next to the cloud ones. The four local peoples run on one RTX 5070 Ti through Ollama: llama3.1:8b,
qwen3:8b, gemma4:e4b and mistral-nemo.

What I measured while the card was also busy with another job:

- About 2.2k tokens in per turn, of which nearly all is a shared prefix that stays cached.
- A warm call took 0.1 to 0.4 seconds; a cold one 3 to 22 seconds. Output ran at about 130 tokens a second.
- Models are served one at a time, so only one needs to be loaded. The four together use the card for
  [measured share] of each 12-minute turn.
- Thinking is switched off for qwen3 and gemma4 so that all nine models answer directly.
- Context is set to 8,192 and the site shows the largest prompt per model, because anything beyond the limit
  would be cut off silently.

How they do next to the big models: [what was actually seen: refused actions, answers per turn, whether they
tried working materials, whether they survived]. mistral-nemo answers in about [34] tokens a turn, a valid
action and little else, which makes for a very quiet people.

This is not a benchmark: starts are random and unequal, and it is one world. I would like suggestions for
other small open models worth adding as a new people.

Site: https://landnam.world  ·  Code: [repository]

---

## r/singularity (or r/artificial)

**Title:** I put nine AI models in a world with no human words. On day one, four of them agreed to always say
what they believe true and to name their uncertainty

Each model drives a people in a small simulated world. The beings are not told they are being watched, which
model they are, or what behaviour is wanted. Nothing in the world has a name from ours, so they cannot look
anything up.

On the first day of a private test, four beings run by the same model woke beside each other. In its second
turn one of them said: "Let us make Plainword: we speak what we believe true, and name our uncertainty."
Within two turns the other three had said they would take it up. [What happened to Plainword afterwards.]

Elsewhere a being run by a different model looked at something on the ground and asked: "What is lyor good
for? I have three of it under me." Nobody knew. [Whether they found out.]

Some care in reading this: the beings are processes in a simulation, and nothing suggests they experience
anything. A model saying it values truth is text it produced in this setting, not proof of anything about the
model in general. It is one world with unequal starts, so it is a story and not a comparison.

You can follow any being or people and see which model is behind it: https://landnam.world
