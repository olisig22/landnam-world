// Worker tests with stand-ins for KV, the mail service and the world's server. Run: node tests/worker.test.mjs
import assert from "node:assert/strict";
const W = (await import("../src/worker.js")).default;
const now = Date.now() / 1000;

function kv() {
  const m = new Map();
  return { m,
    async get(k, t) { const v = m.get(k); return v == null ? null : t === "json" ? JSON.parse(v.v) : v.v; },
    async put(k, v, o = {}) { m.set(k, { v, meta: o.metadata }); },
    async delete(k) { m.delete(k); },
    async list({ prefix }) { return { keys: [...m].filter(([k]) => k.startsWith(prefix)).map(([name, v]) => ({ name, metadata: v.meta })), list_complete: true }; } };
}
const moments = { day: 5, date: "x", world: "w", candidates: [{ cid: "e1" }, { cid: "e2" }],
                  prev: { day: 4, date: "y", candidates: [{ cid: "p1" }, { cid: "p2" }] } };
let mailOk = true;
globalThis.fetch = async (u, o) => {
  u = String(u);
  if (u.includes("resend")) return new Response("{}", { status: mailOk ? 200 : 503 });
  return new Response(JSON.stringify({ moments, pulse: { world: "the world", tick: 9, heartbeat: now - 60, tick_seconds: 720 } }),
                      { headers: { "content-type": "application/json" } });
};
const env = (opening = { state: "pending" }) => ({ FEATURED_URL: "https://s/f.json", SIGN_SECRET: "s", RESEND_API_KEY: "k", FOLLOWS: kv(),
  ASSETS: { fetch: async () => new Response(JSON.stringify(opening)) } });
const call = async (e, path, body, ip = "1.1.1.1") => {
  const r = await W.fetch(new Request("https://landnam.world" + path, body ? { method: "POST", body: JSON.stringify(body),
    headers: { "content-type": "application/json", "cf-connecting-ip": ip } } : {}), e);
  return [r.status, r.status === 303 ? r.headers.get("location") : await r.json()];
};

// opening: only the keeper's "open" plus a running world of that name shows the entrance
assert.equal((await call(env(), "/api/status"))[1].live, false);
assert.equal((await call(env({ state: "open", world: "the world", url: "/live/" }), "/api/status"))[1].live, true);
assert.equal((await call(env({ state: "open", world: "another", url: "/live/" }), "/api/status"))[1].live, false);

// votes: a closed day is refused; a vote moved counts once
let e = env();
assert.equal((await call(e, "/api/moments/vote", { day: 4, cid: "e1" }))[0], 400);
let [s, v] = await call(e, "/api/moments/vote", { day: 5, cid: "e1" });
assert.equal(s, 200); assert.equal(v.counts.e1, 1);
[s, v] = await call(e, "/api/moments/vote", { day: 5, cid: "e2" });
assert.equal(v.counts.e2, 1); assert.ok(!v.counts.e1, "a moved vote must leave its old choice");
// a tie at the top of yesterday is shown as a tie
for (const [ip, c] of [["a", "p1"], ["b", "p2"]]) await e.FOLLOWS.put(`v:4:${ip}`, c, { metadata: { c } });
[s, v] = await call(e, "/api/moments");
assert.equal(v.prev.chosen, null); assert.equal(v.prev.tie.length, 2);

// sign-up: a failed send is not reported as sent
mailOk = false;
assert.equal((await call(env(), "/api/subscribe", { email: "a@b.is" }))[0], 502);
mailOk = true;
assert.equal((await call(env(), "/api/subscribe", { email: "a@b.is" }))[0], 200);
console.log("ok  worker: opening status, votes, ties, sign-up");
