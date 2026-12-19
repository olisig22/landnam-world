// Moment of the day (19 Dec 2026). The world's server picks three moments from the world's last day (moments.py,
// moments.json beside featured.json); readers vote for one here, and the next day the page shows which one they chose.
// Voting changes nothing in the world. One vote per reader per day (keyed on a hash of the address it came from and
// the day, never the address itself); voting again moves the vote.
// Storage: the FOLLOWS KV namespace, keys "v:<day>:<hash>" -> candidate id (also in metadata), kept 14 days, and
// "n:<day>" -> {counts}, recounted from the votes after each vote.
const json = (o, s = 200, h = {}) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json", ...h } });

async function source(env) {
  const url = env.MOMENTS_URL || (env.FEATURED_URL || "").replace(/featured\.json(\?.*)?$/, "moments.json$1");
  if (!url || !/moments\.json/.test(url)) return null;
  const r = await fetch(url, { cf: { cacheTtlByStatus: { "200-299": 300, "300-599": 0 }, cacheEverything: true } });
  if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) return null;
  return r.json();
}

async function recount(env, day) {
  const counts = {};
  let cursor;
  do {
    const r = await env.FOLLOWS.list({ prefix: `v:${day}:`, cursor });
    for (const k of r.keys) { const c = k.metadata && k.metadata.c; if (c) counts[c] = (counts[c] || 0) + 1; }
    cursor = r.list_complete ? null : r.cursor;
  } while (cursor);
  return counts;
}

async function counts(env, day, final) {
  const n = await env.FOLLOWS.get(`n:${day}`, "json");
  if (n && (!final || n.final)) return n.counts || {};
  if (!final) return (n && n.counts) || {};
  const c = await recount(env, day);                    // a past day is counted once more from the votes, then fixed
  await env.FOLLOWS.put(`n:${day}`, JSON.stringify({ counts: c, final: true }), { expirationTtl: 86400 * 30 });
  return c;
}

const winner = (cands, c) => {
  let best = null;
  for (const x of cands || []) if ((c[x.cid] || 0) > 0 && (!best || c[x.cid] > c[best.cid])) best = x;
  return best;
};

// GET /api/moments: today's three with their votes, and which of yesterday's readers chose.
export async function moments(req, env) {
  if (new URL(req.url).searchParams.has("why")) {           // which step fails, for checking the setup (no secrets)
    const url = env.MOMENTS_URL || "";
    try { const r = await fetch(url, { redirect: "manual" }); return json({ url, status: r.status, type: r.headers.get("content-type"), location: r.headers.get("location") }); }
    catch (e) { return json({ url, error: String(e) }); }
  }
  const m = await source(env).catch(() => null);
  if (!m || !m.candidates) return json({ none: true }, 404);
  const today = env.FOLLOWS ? await counts(env, m.day, false) : {};
  let prev = null;
  if (m.prev && m.prev.candidates) {
    const c = env.FOLLOWS ? await counts(env, m.prev.day, true) : {};
    prev = { ...m.prev, counts: c, chosen: winner(m.prev.candidates, c) };
  }
  return json({ day: m.day, date: m.date, world: m.world, candidates: m.candidates, counts: today, prev, open: !!env.FOLLOWS },
              200, { "cache-control": "no-store" });
}

// POST /api/moments/vote {day, cid}
export async function vote(req, env) {
  if (!env.FOLLOWS || !env.SIGN_SECRET) return json({ ok: false, reason: "not connected" }, 503);
  let d = {};
  try { d = await req.json(); } catch {}
  const m = await source(env).catch(() => null);
  if (!m || +d.day !== m.day || !(m.candidates || []).some((c) => c.cid === d.cid)) return json({ ok: false, reason: "closed" }, 400);
  const ip = req.headers.get("cf-connecting-ip") || "";
  const raw = new TextEncoder().encode(`${env.SIGN_SECRET}|vote|${m.day}|${ip}`);
  const who = [...new Uint8Array(await crypto.subtle.digest("SHA-256", raw))].slice(0, 12).map((b) => b.toString(16).padStart(2, "0")).join("");
  await env.FOLLOWS.put(`v:${m.day}:${who}`, d.cid, { metadata: { c: d.cid }, expirationTtl: 86400 * 14 });
  const c = await recount(env, m.day);
  c[d.cid] = Math.max(c[d.cid] || 0, 1);                // the list may not show this vote yet
  await env.FOLLOWS.put(`n:${m.day}`, JSON.stringify({ counts: c }), { expirationTtl: 86400 * 30 });
  return json({ ok: true, counts: c });
}
