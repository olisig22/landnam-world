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
let mailOk = true, failTo = null, pulseTick = 9;
globalThis.fetch = async (u, o) => {
  u = String(u);
  if (u.includes("resend")) {
    const body = JSON.parse(o.body || "{}"), to = (Array.isArray(body) ? body : [body]).flatMap((m) => m.to || []);
    return new Response("{}", { status: mailOk && !(failTo && to.includes(failTo)) ? 200 : 503 });
  }
  return new Response(JSON.stringify({ moments, pulse: { world: "the world", world_id: "w1", engine: "4.0", prompt: "abc", config: "c1", tick: pulseTick, heartbeat: now - 60, tick_seconds: 720 } }),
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
const OK = { state: "open", world_id: "w1", engine: "4.0", prompt: "abc", config: "c1", url: "/live/" };
assert.equal((await call(env(OK), "/api/status"))[1].live, true);
assert.equal((await call(env({ ...OK, config: "" }), "/api/status"))[1].live, false);   // every id required
assert.equal((await call(env({ ...OK, engine: undefined }), "/api/status"))[1].live, false);
assert.equal((await call(env({ ...OK, config: "other" }), "/api/status"))[1].live, false);
// 30 Dec (review B5): a label alone opens nothing; the id, engine and rules must match the running world
assert.equal((await call(env({ state: "open", world: "the world", url: "/live/" }), "/api/status"))[1].live, false);
assert.equal((await call(env({ state: "open", world_id: "other", url: "/live/" }), "/api/status"))[1].live, false);
assert.equal((await call(env({ state: "open", world_id: "w1", engine: "3.5", url: "/live/" }), "/api/status"))[1].live, false);
assert.equal((await call(env({ state: "open", world_id: "w1", prompt: "zzz", url: "/live/" }), "/api/status"))[1].live, false);

// a world that has not finished its first turn does not open
pulseTick = 0;
assert.equal((await call(env(OK), "/api/status"))[1].live, false);
pulseTick = 9;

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
// following one being: a confirmation letter that did not go out is not reported as sent
mailOk = false;
assert.equal((await call(env(), "/api/follow", { email: "a@b.is", world: "w", id: 3, name: "Rasvi" }))[0], 502);
mailOk = true;
assert.equal((await call(env(), "/api/follow", { email: "a@b.is", world: "w", id: 3, name: "Rasvi" }))[0], 200);

// letters about a being that died: 101 followers, one letter fails; next time only that one goes again, once,
// and every follow of the dead being ends once its letter is out
e = env(); e.NOTIFY_SECRET = "n";
for (let i = 0; i < 101; i++) await e.FOLLOWS.put(`f:w:7:p${i}@x.is`, "{}");
const note = async () => (await W.fetch(new Request("https://landnam.world/api/notify", { method: "POST", headers: { "x-notify": "n" },
  body: JSON.stringify({ world: "w", items: [{ id: 7, name: "Orul", died: true, lines: ["Orul died of old age."] }] }) }), e)).json();
failTo = "p100@x.is";
let n1 = await note();
assert.equal(n1.letters, 100); assert.equal(n1.failed, 1);
assert.ok(e.FOLLOWS.m.has("f:w:7:p100@x.is") && !e.FOLLOWS.m.has("f:w:7:p0@x.is"));
failTo = null;
const n2 = await W.fetch(new Request("https://landnam.world/api/notify", { method: "POST", headers: { "x-notify": "n" },
  body: JSON.stringify({ world: "w", items: [] }) }), e).then((r) => r.json());
assert.equal(n2.retried, 1); assert.equal(n2.letters, 0);
assert.ok(![...e.FOLLOWS.m.keys()].some((k) => k.startsWith("f:w:7:") || k.startsWith("q:w:")), "every follow of the dead being ends");
console.log("ok  worker: opening status (first turn), votes, ties, sign-up, follow confirmation, retried last letters");

// video: byte ranges answered with 206, so Safari and iPhones can play it
{
  const bytes = new Uint8Array(100).map((_, i) => i);
  const e = { ASSETS: { fetch: async () => new Response(bytes, { headers: { "content-type": "video/mp4" } }) } };
  const get = (range) => W.fetch(new Request("https://landnam.world/media/a.mp4", range ? { headers: { range } } : {}), e);
  let r = await get("bytes=0-1");
  assert.equal(r.status, 206); assert.equal(r.headers.get("content-range"), "bytes 0-1/100");
  assert.deepEqual([...new Uint8Array(await r.arrayBuffer())], [0, 1]);
  r = await get("bytes=90-"); assert.equal(r.headers.get("content-range"), "bytes 90-99/100");
  r = await get("bytes=-5"); assert.equal(r.headers.get("content-range"), "bytes 95-99/100");
  r = await get("bytes=200-"); assert.equal(r.status, 416);
  r = await get(); assert.equal(r.status, 200); assert.equal(r.headers.get("accept-ranges"), "bytes");
}
console.log("media ok");

// weekly letter (1 Jan 2027): one broadcast to the Landnám segment; previews go to one address; old sign-ups join the segment
{
  const calls = [];
  globalThis.fetch = async (u, o = {}) => {
    u = String(u); const m = o.method || "GET", b = o.body ? JSON.parse(o.body) : null; calls.push([m, u.replace("https://api.resend.com", ""), b]);
    if (u.endsWith("/segments") && m === "GET") return new Response(JSON.stringify({ data: [{ id: "other", name: "x" }] }));
    if (u.endsWith("/segments") && m === "POST") return new Response(JSON.stringify({ id: "seg1" }));
    if (u.includes("/contacts?")) return new Response(JSON.stringify(u.includes("after=") ? { has_more: false, data: [{ id: "c3", created_at: "2026-12-20 10:00", unsubscribed: false }] }
      : { has_more: true, data: [{ id: "c1", created_at: "2026-12-16 09:00", unsubscribed: false }, { id: "c2", created_at: "2026-12-17", unsubscribed: true }] }));
    if (u.endsWith("/broadcasts")) return new Response(JSON.stringify({ id: "b1" }));
    return new Response("{}");
  };
  const e = { RESEND_API_KEY: "k", NOTIFY_SECRET: "n", FOLLOWS: kv() };
  const post = (path, body, secret = "n") => W.fetch(new Request("https://landnam.world" + path, { method: "POST", headers: { "x-notify": secret },
    body: JSON.stringify(body) }), e).then(async (r) => [r.status, await r.json()]);
  let [s] = await post("/api/weekly", { subject: "a", html: "<p>x</p>" }, "wrong");
  assert.equal(s, 403);
  let [, r] = await post("/api/weekly", { subject: "Landnám: years 1–8", html: "<a href='{{{RESEND_UNSUBSCRIBE_URL}}}'>u</a>", text: "t", test: "me@x.is" });
  assert.ok(r.ok && r.preview); assert.ok(!calls.some(([, u]) => u === "/broadcasts"), "a preview sends no broadcast");
  assert.ok(!calls.at(-1)[2].html.includes("RESEND_UNSUBSCRIBE"));
  [, r] = await post("/api/weekly/migrate", { since: "2026-12-15" });
  assert.equal(r.added, 2); assert.equal(r.segment, "seg1"); assert.equal(await e.FOLLOWS.get("cfg:segment"), "seg1");
  assert.ok(calls.some(([m, u]) => u === "/contacts/c3/segments/seg1") && !calls.some(([, u]) => u.includes("/contacts/c2/")));
  [, r] = await post("/api/weekly", { subject: "Landnám: years 1–8", html: "<p>{{{RESEND_UNSUBSCRIBE_URL}}}</p>", text: "t" });
  const bc = calls.find(([, u]) => u === "/broadcasts")[2];
  assert.ok(r.ok); assert.equal(bc.segment_id, "seg1"); assert.equal(bc.send, true); assert.ok(bc.html.includes("{{{RESEND_UNSUBSCRIBE_URL}}}"));
  assert.equal(calls.filter(([m, u]) => m === "POST" && u === "/segments").length, 1, "the segment is made once");
}
console.log("weekly ok");

// the weekly header picture: handed over by the server, kept in KV, served to mail clients
{
  const e = { NOTIFY_SECRET: "n", FOLLOWS: kv(), ASSETS: { fetch: async () => new Response("nf", { status: 404 }) } };
  const png = new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10, 1, 2, 3]);
  const up = (name, body, secret = "n") => W.fetch(new Request("https://landnam.world/api/weekly/header?name=" + name, { method: "POST", headers: { "x-notify": secret }, body }), e);
  assert.equal((await up("header-2026-W53.png", png, "x")).status, 403);
  assert.equal((await up("../state.json", png)).status, 400);
  assert.equal((await up("header-2026-W53.png", new Uint8Array([1, 2, 3]))).status, 400);
  assert.equal((await up("header-2026-W53.png", png)).status, 200);
  const kv2 = e.FOLLOWS; const raw = kv2.m.get("img:header-2026-W53.png").v;
  kv2.get = async (k, type) => (kv2.m.get(k) || {}).v ?? null;
  const r = await W.fetch(new Request("https://landnam.world/mail/weekly/header-2026-W53.png"), e);
  assert.equal(r.status, 200); assert.equal(r.headers.get("content-type"), "image/png");
  assert.equal(new Uint8Array(await r.arrayBuffer()).length, png.length, String(raw));
  assert.equal((await W.fetch(new Request("https://landnam.world/mail/weekly/header-2026-W01.png"), e)).status, 404);
}
console.log("weekly header ok");

// Latest on X: posts handed over by the server, newest first, with their pictures
{
  const e = { NOTIFY_SECRET: "n", FOLLOWS: kv(), ASSETS: { fetch: async () => new Response("nf", { status: 404 }) } };
  e.FOLLOWS.getWithMetadata = async (k) => { const x = e.FOLLOWS.m.get(k); return x ? { value: x.v, metadata: (x.o || {}).metadata } : null; };
  const up = (b, s = "n") => W.fetch(new Request("https://landnam.world/api/xrecent", { method: "POST", headers: { "x-notify": s }, body: JSON.stringify(b) }), e);
  assert.equal((await up({ id: "123456", text: "a" }, "x")).status, 403);
  assert.equal((await up({ id: "../x", text: "a" })).status, 400);
  await up({ id: "111111", date: "2027-01-01", text: "first" });
  await up({ id: "222222", date: "2027-01-02", text: "second", img: btoa("\x89PNGxx"), type: "image/png" });
  const L = await (await W.fetch(new Request("https://landnam.world/api/xrecent"), e)).json();
  assert.deepEqual(L.map((p) => p.id), ["222222", "111111"]); assert.equal(L[0].img, "/api/ximg/222222");
  const im = await W.fetch(new Request("https://landnam.world/api/ximg/222222"), e);
  assert.equal(im.status, 200); assert.equal(im.headers.get("content-type"), "image/png");
}
console.log("xrecent ok");

// the live world through landnam.world/world/
{
  let asked = "";
  globalThis.fetch = async (u) => { asked = String(u); return u.includes("moved") ? new Response("", { status: 302, headers: { location: "https://x.cloudflareaccess.com/" } }) : new Response("{}", { headers: { "content-type": "application/json", "set-cookie": "a=b" } }); };
  const e = { ASSETS: { fetch: async () => new Response("nf", { status: 404 }) } };
  let r = await W.fetch(new Request("https://landnam.world/world/state.json?t=1"), e);
  assert.equal(asked, "https://dataservice.is/landnam/state.json?t=1"); assert.equal(r.status, 200); assert.equal(r.headers.get("set-cookie"), null);
  r = await W.fetch(new Request("https://landnam.world/world/moved.json"), e); assert.equal(r.status, 503);
  r = await W.fetch(new Request("https://landnam.world/world"), e); assert.equal(r.status, 301);
  r = await W.fetch(new Request("https://landnam.world/world/../landnam-ops/x"), e); assert.notEqual(asked.includes("ops"), true);
}
console.log("world proxy ok");
