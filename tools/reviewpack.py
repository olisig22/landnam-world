"""Builds an outside-review package from side-world full exports (side-<name>-full.jsonl.gz), as first done for
4.0 smoke-5/6/7 on 17 Dec 2026: timeline, speech, violence with the actor's own reasoning, work attempts, beings,
the rules text and one whole turn, per run."""
import gzip
import json
import os
import shutil
import sys

# usage: python3 tools/reviewpack.py OUTDIR name=path/to/side-x-full.jsonl.gz="what changed" [more...]
SRC = {}
for spec in sys.argv[2:]:
    nm, pth, what = (spec.split("=", 2) + ["", ""])[:3]
    SRC[nm] = (pth, what)
OUT = sys.argv[1]
QUIET = {"say", "whisper", "goal", "store", "take", "arrive"}
VIOLENT = {"attack", "raid", "steal"}


def load(path):
    d = {"meta": None, "agent": [], "event": [], "act": [], "attempt": [], "tech": [], "promise": [], "decision": [], "saga": []}
    for line in gzip.open(path, "rt", encoding="utf-8"):
        o = json.loads(line)
        if o["type"] == "meta":
            d["meta"] = o
        else:
            d[o["type"]].append(o)
    return d


def thought(raw):
    try:
        j = json.loads(raw)
        return j.get("thought", ""), {k: v for k, v in j.items() if k not in ("thought", "plan")}
    except Exception:
        return raw[:400], {}


for run, (path, what) in SRC.items():
    d = load(path)
    od = os.path.join(OUT, run)
    os.makedirs(od, exist_ok=True)
    shutil.copy(path, os.path.join(od, f"{run}-full.jsonl.gz"))
    ag = {a["id"]: a for a in d["agent"]}
    name = lambda i: (f'{ag[i]["name"]} ({ag[i]["model"]})' if i in ag else str(i))  # noqa: E731
    by_agent = {}
    for x in d["decision"]:
        by_agent.setdefault(x["agent"], []).append(x)

    # rules text and one full prompt as the beings saw it
    rules = next((v for k, v in d["meta"].items() if k.startswith("rules_")), "")
    with open(os.path.join(od, "rules-text.txt"), "w") as f:
        f.write(rules if isinstance(rules, str) else json.dumps(rules, indent=1))
    sample = next((x for x in d["decision"] if x["tick"] == 120 and not x["planned"] and len(x["obs"]) > 500), None) \
        or next(x for x in d["decision"] if not x["planned"] and len(x["obs"]) > 500)
    with open(os.path.join(od, "example-prompt-and-answer.txt"), "w") as f:
        f.write(f"Turn {sample['tick']}, being {name(sample['agent'])}, mind {sample['mind']}\n\n"
                f"===== WHAT IT WAS SHOWN (after the shared rules) =====\n{sample['obs']}\n\n===== ITS ANSWER =====\n{sample['raw']}\n")

    # beings
    with open(os.path.join(od, "beings.tsv"), "w") as f:
        f.write("id\tname\tmodel\tgen\talive\tcause_of_death\tchildren\tcuriosity\tsociability\taggression\thonesty\tgreed\tlast_goal\n")
        for a in d["agent"]:
            t = a.get("traits", {})
            f.write("\t".join(str(v) for v in [a["id"], a["name"], a["model"], a.get("gen"), a["alive"], a.get("cause", ""),
                                               len(a.get("children", [])), *(t.get(k, "") for k in ("curiosity", "sociability", "aggression", "honesty", "greed")),
                                               (a.get("goal") or "").replace("\t", " ")]) + "\n")

    # timeline without the chatter
    with open(os.path.join(od, "timeline.md"), "w") as f:
        f.write(f"# {run}: what happened (speech, aims, storing and picking up left out; they are in speech.tsv and the full file)\n\n")
        for e in d["event"]:
            if e.get("kind") not in QUIET:
                f.write(f"- t{e['tick']} [{e.get('kind')}] {e.get('text')}\n")
    with open(os.path.join(od, "speech.tsv"), "w") as f:
        f.write("tick\tkind\tspeaker\ttext\n")
        for e in d["event"]:
            if e.get("kind") in ("say", "whisper"):
                f.write(f"{e['tick']}\t{e['kind']}\t{name(e.get('actor'))}\t{(e.get('text') or '').replace(chr(9), ' ')}\n")

    # violence with the reasoning around it
    with open(os.path.join(od, "violence-with-reasons.md"), "w") as f:
        f.write(f"# {run}: every attack, raid, theft and killing, with the actor's own reasoning\n\n"
                "For each: the event, the actor's temperament, its stated thought and answer on that turn, its three "
                "previous thoughts, and the full text it was shown on that turn.\n\n")
        n = 0
        for e in d["event"]:
            if e.get("kind") not in VIOLENT and not (e.get("kind") == "death" and "killed" in (e.get("text") or "")):
                continue
            n += 1
            i = e.get("actor")
            f.write(f"## {n}. t{e['tick']} [{e['kind']}] {e['text']}\n\n")
            if i in ag:
                f.write(f"Actor: {name(i)}, temperament {json.dumps(ag[i].get('traits', {}))}\n\n")
            ds = [x for x in by_agent.get(i, []) if x["tick"] <= e["tick"]]
            if ds:
                cur = ds[-1]
                th, act = thought(cur["raw"])
                f.write(f"**Thought at t{cur['tick']}{' (following a plan)' if cur['planned'] else ''}:** {th}\n\n**Action:** `{json.dumps(act, ensure_ascii=False)}`\n\n")
                prev = [x for x in ds[:-1] if not x["planned"]][-3:]
                if prev:
                    f.write("Earlier thoughts:\n\n")
                    for p in prev:
                        f.write(f"- t{p['tick']}: {thought(p['raw'])[0]}\n")
                    f.write("\n")
                shown = next((x for x in reversed(ds) if x["obs"]), None)
                if shown:
                    f.write(f"<details><summary>What it was shown at t{shown['tick']}</summary>\n\n```\n{shown['obs']}\n```\n</details>\n\n")
        if not n:
            f.write("None.\n")

    # attempts at working things together
    with open(os.path.join(od, "work-attempts.tsv"), "w") as f:
        keys = sorted({k for a in d["attempt"] for k in a if k != "type"})
        f.write("\t".join(keys) + "\n")
        for a in d["attempt"]:
            f.write("\t".join(str(a.get(k, "")) for k in keys) + "\n")

    with open(os.path.join(od, "README.md"), "w") as f:
        f.write(f"# {run}\n\n{what}\n\nEngine {d['meta'].get('version')}, {d['meta'].get('tick')} turns. {len(d['decision'])} decisions ({sum(1 for x in d['decision'] if not x.get('planned'))} fresh model answers, the rest the being's own plan or habit), {len(d['event'])} events.\n\n"
                "| file | what |\n|---|---|\n"
                "| timeline.md | everything that happened, without the speech |\n"
                "| speech.tsv | everything said aloud or whispered |\n"
                "| violence-with-reasons.md | every attack, raid, theft and killing, with the actor's own reasoning and what it was shown |\n"
                "| work-attempts.tsv | every try at working two things together and what came of it |\n"
                "| beings.tsv | every being: model, generation, temperament, fate, last stated aim |\n"
                "| rules-text.txt | the shared rules every being reads |\n"
                "| example-prompt-and-answer.txt | one full turn: what a being was shown and what it answered |\n"
                f"| {run}-full.jsonl.gz | everything: every prompt and answer in full, every event, act, attempt, being, made thing, promise. One JSON object per line with a \"type\" |\n")
print("ok")
