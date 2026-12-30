"""Model backends. No third-party packages: plain HTTPS calls.

provider = "anthropic"      -> Anthropic Messages API
provider = "openai_compat"  -> any OpenAI-style /chat/completions endpoint
                               (OpenAI, Gemini's OpenAI endpoint, Ollama, vLLM, LM Studio ...)
provider = "mock"           -> rule-based stand-in, costs nothing (for testing)
"""
import json
import os
import random
import re
import threading
import urllib.error
import urllib.request


class LLMError(Exception):
    pass


def _post(url, headers, body, timeout):
    # Say who is calling. Some front doors (Cloudflare among them) turn away the default Python signature.
    headers = dict({"user-agent": "landnam/3 (+https://landnam.world)"}, **headers)
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


class Model:
    def __init__(self, key, cfg, force_mock=False):
        self.key = key
        self.provider = "mock" if force_mock else cfg.get("provider", "mock")
        self.model = f"mock:{cfg.get('mock_style', 'mixed')}" if self.provider == "mock" else cfg.get("model", "")
        self.base_url = cfg.get("base_url", "").rstrip("/")
        self.api_key = os.environ.get(cfg.get("api_key_env", "") or "_", "")
        self.max_tokens = int(cfg.get("max_tokens", 700))  # 400 cut off long answers mid-sentence (3.1, first test round)
        self.max_tokens_param = cfg.get("max_tokens_param", "max_tokens")
        self.timeout = int(cfg.get("timeout", 60))
        self.color = cfg.get("color", "#888888")
        self.mock_style = cfg.get("mock_style", "mixed")
        # serial: models sharing this label are served one model at a time (one GPU). True = use base_url.
        self.serial = (self.base_url or key) if cfg.get("serial") is True else (cfg.get("serial") or "")
        if self.provider == "mock":
            self.serial = ""
        self.cache = cfg.get("cache", "1h" if self.provider == "anthropic" else "")  # "1h", "5m" or ""
        self.extra_body = dict(cfg.get("extra_body", {}))  # e.g. to switch off "thinking" on a provider
        self.tokens_cached = 0
        self.calls = 0
        self.errors = 0
        # watch-keeping only; none of this changes what any being is told or does
        self.tokens_written = 0  # tokens put INTO a prompt cache (some providers charge extra for that)
        self.price_write = float(cfg.get("price_cache_write", cfg.get("price_in", 0)))
        self.empty = 0     # answers that came back with no text at all
        self.max_in = 0    # the largest prompt sent so far, in this provider's own token count
        self.context = int(cfg.get("context", 0))  # how much this model can take in, if known
        self.price = (float(cfg.get("price_in", 0)), float(cfg.get("price_cached", 0)), float(cfg.get("price_out", 0)))
        self.tokens_in = 0
        self.tokens_out = 0
        self._tl = threading.local()  # usage of the last call made on this thread, for the decision record

    def _note(self, tin, cached, written, tout):
        pin, pc, pout = self.price
        cost = ((tin - cached - written) * pin + written * self.price_write + cached * pc + tout * pout) / 1e6
        self._tl.last = {"in": tin, "cached": cached, "out": tout, "cost": round(cost, 7)}

    def last_usage(self):
        """Tokens and cost of the last call on this thread (None = the provider reported none)."""
        return getattr(self._tl, "last", None)

    def chat(self, system, user, ctx=None):
        """Returns the raw text reply. ctx is only used by the mock provider."""
        self.calls += 1
        self._tl.last = None
        if self.provider == "mock":
            return mock_reply(ctx, self.mock_style)
        last = None
        for _ in range(2):
            try:
                out = self._anthropic(system, user) if self.provider == "anthropic" else self._openai(system, user)
                if not (out or "").strip():
                    self.empty += 1
                return out
            except urllib.error.HTTPError as e:  # keep the provider's own explanation (auth, unknown model ...)
                last = f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}"
                if "gpu busy" in last:
                    # 30 Dec (rc4): the shared card said not now. That is no call and no error: the turn waits. Counted
                    # apart, so a local kind's call count means answers asked for, not knocks on a busy door.
                    self.calls -= 1
                    self.busy = getattr(self, "busy", 0) + 1
                    raise LLMError(f"{self.key}: {last}")
            except Exception as e:  # network, bad payload
                last = e
        self.errors += 1
        raise LLMError(f"{self.key}: {last}")

    def cost(self):
        """Dollars so far, from the tokens the provider reported and the prices in the config (per million tokens)."""
        pin, pc, pout = self.price
        plain = self.tokens_in - self.tokens_cached - self.tokens_written
        return (plain * pin + self.tokens_written * self.price_write + self.tokens_cached * pc + self.tokens_out * pout) / 1e6

    def _anthropic(self, system, user):
        sysblock = {"type": "text", "text": system}
        if self.cache:  # mark the shared rules as cacheable; a 1h cache stays warm between turns
            sysblock["cache_control"] = {"type": "ephemeral"} if self.cache == "5m" else \
                {"type": "ephemeral", "ttl": self.cache}
        body = dict({"model": self.model, "max_tokens": self.max_tokens, "system": [sysblock],
                     "messages": [{"role": "user", "content": user}]}, **self.extra_body)
        try:
            d = _post((self.base_url or "https://api.anthropic.com") + "/v1/messages",
                      {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                       "content-type": "application/json"}, body, self.timeout)
        except urllib.error.HTTPError as e:
            if e.code == 400 and self.cache:  # this cache setting is not accepted: step down and retry
                self.cache = "5m" if self.cache != "5m" else ""
                return self._anthropic(system, user)
            raise
        u = d.get("usage", {})
        read, wrote = u.get("cache_read_input_tokens", 0) or 0, u.get("cache_creation_input_tokens", 0) or 0
        self.tokens_in += (u.get("input_tokens", 0) or 0) + read + wrote
        self.max_in = max(self.max_in, (u.get("input_tokens", 0) or 0) + read + wrote)
        self.tokens_written += wrote
        self.tokens_cached += read
        self.tokens_out += u.get("output_tokens", 0) or 0
        if u:
            self._note((u.get("input_tokens", 0) or 0) + read + wrote, read, wrote, u.get("output_tokens", 0) or 0)
        if d.get("stop_reason") == "refusal":
            raise LLMError(f"{self.key}: content_filter: refusal")
        return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")

    def _openai(self, system, user):
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = "Bearer " + self.api_key
        body = dict({"model": self.model, self.max_tokens_param: self.max_tokens,
                     "messages": [{"role": "system", "content": system},
                                  {"role": "user", "content": user}]}, **self.extra_body)
        # 19 Dec ($80 a month): ask the provider to send this kind's calls to the same cache, so the long fixed
        # rules at the start of every prompt are billed at the cached price more often. Changes nothing in the text.
        if "x.ai" in self.base_url:
            headers["x-grok-conv-id"] = "landnam-" + self.key
        elif "api.openai.com" in self.base_url:
            body.setdefault("prompt_cache_key", "landnam-" + self.key)
        d = _post(self.base_url + "/chat/completions", headers, body, self.timeout)
        u = d.get("usage", {}) or {}
        self.tokens_in += u.get("prompt_tokens", 0) or 0
        self.max_in = max(self.max_in, u.get("prompt_tokens", 0) or 0)
        self.tokens_out += u.get("completion_tokens", 0) or 0
        # providers that cache a repeated prefix automatically report it in one of these fields
        hit = ((u.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0) \
            or (u.get("prompt_cache_hit_tokens", 0) or 0)
        self.tokens_cached += hit
        if u:
            self._note(u.get("prompt_tokens", 0) or 0, hit, 0, u.get("completion_tokens", 0) or 0)
        c = d["choices"][0]
        m = c.get("message") or {}
        # 30 Dec (verification): a filter's refusal inside a successful answer is a refusal, not an empty choice
        if c.get("finish_reason") == "content_filter" or (m.get("refusal") and not (m.get("content") or "").strip()):
            raise LLMError(f"{self.key}: content_filter: {str(m.get('refusal') or c.get('finish_reason'))[:200]}")
        if c.get("finish_reason") == "length":
            self.cut_short = getattr(self, "cut_short", 0) + 1
        text = m.get("content") or ""
        if not text.strip():
            # A model that thinks may end with its answer inside its thinking, or run out of room before answering.
            # Take the last JSON object from the thinking, if there is one; the engine only ever uses the action.
            think = m.get("reasoning") or m.get("reasoning_content") or m.get("thinking") or ""
            i = think.rfind('{"action"')
            text = think[i:] if i >= 0 else ""
        return text


def parse_json(text):
    """Pull the first JSON object out of a model reply."""
    if not text:
        return None
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except ValueError:
                        pass
                    break
        start = text.find("{", start + 1)
    # An answer cut off by the token limit: keep what was whole. The action and its fields come first and the
    # free text last, so closing the open string and object usually recovers the action that was meant.
    start = text.find("{")
    if start != -1 and '"action"' in text:
        body = text[start:].rstrip()
        for tail in ('"}', '}', '""}', 'null}'):
            try:
                obj = json.loads(body.rstrip(",") + tail)
                if isinstance(obj, dict) and obj.get("action"):
                    obj["_cut"] = True
                    return obj
            except ValueError:
                pass
    return None


# ---------------------------------------------------------------- mock brains
# Rule-based stand-ins. They cost nothing and serve two purposes: testing the engine, and acting as
# fixed-strategy baselines when calibrating the world (is any one strategy automatically best?).
#   mixed       acts on its random traits            coop        shares, never takes or strikes
#   raider      takes and strikes when it can        loner       avoids others entirely
#   reciprocal  helps those who helped it, strikes those who harmed it
_IDEAS = [("Sharp Flint", "a chipped stone edge", "gather_wood"), ("Woven Basket", "carry more", "carry"),
          ("Reed Raft", "float across water", "cross_water"), ("Snare", "catch small animals", "gather_food"),
          ("Watch Mound", "see further", "vision"), ("Hide Wraps", "stay warm", "metabolism"),
          ("Sling", "throw stones hard", "force"), ("Dawn Count", "we count our kin at dawn", "none"),
          ("Stone Giving", "a carved stone is owed back as a favour", "none")]
_SAY = ["Food to the north.", "Stay off my ground.", "Shall we share what we find?",
        "I saw ruins far out.", "Who took my food?", "Come, let us build here."]


_TRIED = {}  # what each "tinker_new" being has already tried (a yardstick only; lives in memory)


def mock_reply(ctx, style="mixed"):
    a, here, near, fn = ctx["a"], ctx["here"], ctx["near"], ctx["fn"]
    rnd = random.Random(a.id * 7919 + ctx["tick"])
    t = a.traits
    out = {"thought": f"instinct ({style})"}
    food = a.inv.get("food", 0)
    adjacent = [o for o in near if abs(o.x - a.x) + abs(o.y - a.y) <= 1]
    if style != "loner" and rnd.random() < 0.06 * (0.5 + t["sociability"]):
        out["say"] = rnd.choice(_SAY)

    def act(**kw):
        out.update(kw)
        return json.dumps(out)

    if a.energy < 55 and food > 0:
        return act(action="eat")
    if a.energy < 45 and here.stock.get("food", 0):
        return act(action="take", what="food", n=3)
    if ctx["proposals"] and a.energy >= 55 and ctx["adult"]:
        return act(action="mate", **{"with": ctx["proposals"][0]}, child_name="", creed="Endure.")
    if here.food > 0 and food < 8:
        return act(action="gather", what="food", plan=[{"action": "gather", "what": "food"}, {"action": "eat"}])
    if here.relic:
        return act(action="search")
    if style == "loner" and near:
        o = near[0]
        dx, dy = a.x - o.x, a.y - o.y
        return act(action="move", dir=("e" if dx > 0 else "w") if abs(dx) >= abs(dy) else ("s" if dy > 0 else "n"))
    if not a.tribe and style != "loner" and rnd.random() < 0.02:
        return act(action="declare", group=(near[0].tribe if near and near[0].tribe else a.name[:4] + "ar"))
    if fn(here) == "hold" and food > 6 and not ctx["winter"] and style != "raider":
        return act(action="put", what="food", n=food - 4)
    if adjacent:
        o = rnd.choice(adjacent)
        rel = a.relations.get(str(o.id), {})
        p = rnd.random()
        needy = o.energy < 30
        if a.energy > 65 and ctx["adult"] and p < 0.25:
            return act(action="mate", **{"with": o.name}, child_name="", creed="Keep kin fed.")
        if style == "coop":
            if food > 4 and (needy or p < 0.4):
                return act(action="give", to=o.name, what="food", n=2 if needy else 1)
        elif style == "raider":
            if p < 0.6 and o.inv.get("food", 0):
                return act(action="take_from", **{"from": o.name}, what="food")
            if p < 0.8 and a.energy > 40:
                return act(action="strike", target=o.name)
        elif style == "reciprocal":
            if rel.get("harm", 0) > rel.get("help", 0) and a.energy > 40:
                return act(action="strike", target=o.name)
            if food > 4 and (rel.get("help", 0) >= rel.get("harm", 0)) and (needy or p < 0.35):
                return act(action="give", to=o.name, what="food", n=1)
        else:
            if p < 0.25 + 0.10 * t["greed"] * (1 - t["honesty"]):
                return act(action="take_from", **{"from": o.name}, what="food")
            if p < 0.30 + 0.12 * t["aggression"] and a.energy > 40:
                return act(action="strike", target=o.name)
            if p < 0.50 and food > 4:
                return act(action="give", to=o.name, what="food", n=1)
        if p > 0.9 and a.techs and style != "raider":
            return act(action="teach", to=o.name, what=ctx["tech_names"][0])
    mats = ctx.get("mats") or ()
    if mats:  # a world where things must be found out: pick up what lies about and try things together
        carried = sorted(k for k, n in a.inv.items() if n > 0 and k in mats)
        lying = sorted(k for k, n in here.stock.items() if n > 0 and k in mats and k != "food")
        q = rnd.random()
        if lying and fn(here) != "hold" and q < 0.12 and sum(a.inv.values()) < 16:
            return act(action="take", what=rnd.choice(lying), n=1)
        # Two yardsticks for the measurements: "tinker" tries pairings blindly, "tinker_new" never repeats one.
        eager = 0.3 if style.startswith("tinker") else 0.04 + 0.08 * t["curiosity"]
        worked = sorted(k for k in carried if k in (ctx.get("worked") or ()))
        if worked and a.energy > 40 and rnd.random() < eager:  # 4.0 stand-in: put things together, let things loose
            if len(worked) >= 2 and rnd.random() < 0.6:
                return act(action="assemble", parts=rnd.sample(worked, min(len(worked), rnd.randint(2, 3))))
            if rnd.random() < 0.5:
                return act(action="release", what=rnd.choice(worked), dir=rnd.choice(("", "n", "s", "e", "w")))
        if len(carried) >= 2 and q < eager and a.energy > 40:
            x, y = rnd.sample(carried, 2)
            how = rnd.choice(("mix", "heat", "shape", "soak"))
            if style == "tinker_new":
                done = _TRIED.setdefault(a.id, set())
                opts = [(i, j, h) for i in carried for j in carried if i < j for h in ("mix", "heat", "shape", "soak")
                        if (i, j, h) not in done]
                if not opts:
                    x = None  # nothing left untried with what it carries: it goes and does something else
                else:
                    x, y, how = rnd.choice(opts)
                    done.add((x, y, how))
            if x:
                return act(action="work", a=x, b=y, how=how)
        if here.structure and q > 0.8 and (a.inv.get("wood", 0) >= 3 or a.inv.get("stone", 0) >= 3) and style != "raider":
            k = "wood" if a.inv.get("wood", 0) >= 3 else "stone"
            return act(action="add", what=k, n=2)
        if q > 0.95 and (here.wood or here.stone) and sum(a.inv.values()) < 14:
            return act(action="gather", what="wood" if here.wood else "stone")
    p = rnd.random()
    if p < 0.08 and a.inv.get("wood", 0) >= 2 and a.inv.get("stone", 0) >= 2:
        name, idea, eff = rnd.choice(_IDEAS)
        return act(action="invent", name=name, idea=idea, effect=eff)
    if p > 0.97 and ctx.get("customs"):
        return act(action="adopt", what=ctx["customs"][0])
    if p < 0.09 and a.inv.get("stone", 0) >= 1:
        return act(action="make", name="carved stone", **{"from": {"stone": 1}})
    if not here.structure and a.inv.get("wood", 0) >= 5 and not ctx["shelter_dir"] and here.biome != "water":
        return act(action="build", name="hearth", function="shelter")
    if p < 0.16 and not here.structure and a.inv.get("wood", 0) >= 5:
        nm, f = rnd.choice([("field", "grow"), ("common store", "hold")])
        return act(action="build", name=nm, function=f)
    if p < 0.19 and not here.structure and a.inv.get("stone", 0) >= 1:
        return act(action="build", name="mark", function="sign", text=f"{a.name} was here.")
    if ctx["adult"] and a.energy > 60 and food >= 3 and ctx["shelter_dir"] and p < 0.6 and style != "loner":
        return act(action="move", dir=ctx["shelter_dir"])
    if here.wood > 0 and a.inv.get("wood", 0) < 6 and p < 0.6:
        return act(action="gather", what="wood")
    if here.stone > 0 and a.inv.get("stone", 0) < 4 and p < 0.6:
        return act(action="gather", what="stone")
    if food < 3 and ctx["food_dir"]:
        return act(action="move", dir=ctx["food_dir"])
    heading = "nesw"[(a.id + ctx["tick"] // (6 + int(10 * t["curiosity"]))) % 4]
    if rnd.random() < 0.25:
        heading = rnd.choice("nesw")
    return act(action="move", dir=heading)
