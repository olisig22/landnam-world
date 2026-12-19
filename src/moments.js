// Moment of the day (19 Dec 2026). The world's server picks three moments from the world's last day (moments.py,
// moments.json beside featured.json); readers vote for one here, and the next day the page shows which one they chose.
// Voting changes nothing in the world. One vote per reader per day (keyed on a hash of the address it came from and
// the day, never the address itself); voting again moves the vote.
// Storage: the FOLLOWS KV namespace, keys "v:<day>:<hash>" -> candidate id (also in metadata), kept 14 days, and
// "n:<day>" -> {counts, at}, recounted from the votes at most every 5 minutes (KV allows one write a second to a key,
// and a list on every vote would be costly), and once more, finally, when the day is past.
const json = (o, s = 200, h = {}) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json", ...h } });

// moments.json travels inside featured.json, the file this Worker may read from the world's server without signing in
async function source(env) {
  if (!env.FEATURED_URL) return null;
  const r = await fetch(env.FEATURED_URL, { cf: { cacheTtlByStatus: { "200-299": 300, "300-599": 0 }, cacheEverything: true } });
  if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) return null;
  return (await r.json()).moments || null;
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
  if (n && n.final) return n.counts || {};
  if (!final) {
    if (n && Date.now() - (n.at || 0) < 300000) return n.counts || {};
    const c = await recount(env, day);
    try { await env.FOLLOWS.put(`n:${day}`, JSON.stringify({ counts: c, at: Date.now() }), { expirationTtl: 86400 * 30 }); } catch {}
    return c;
  }
  const c = await recount(env, day);                    // a past day is counted once more from the votes, then fixed
  await env.FOLLOWS.put(`n:${day}`, JSON.stringify({ counts: c, final: true }), { expirationTtl: 86400 * 30 });
  return c;
}

// the most votes; a tie at the top is shown as a tie, never settled by the order of the list
const top = (cands, c) => {
  const most = Math.max(0, ...(cands || []).map((x) => c[x.cid] || 0));
  return most ? (cands || []).filter((x) => (c[x.cid] || 0) === most) : [];
};

// GET /api/moments: today's three with their votes, and which of yesterday's readers chose.
export async function moments(req, env) {
  const m = await source(env).catch(() => null);
  if (!m || !m.candidates) return json({ none: true }, 404);
  const today = env.FOLLOWS ? await counts(env, m.day, false) : {};
  let prev = null;
  if (m.prev && m.prev.candidates) {
    const c = env.FOLLOWS ? await counts(env, m.prev.day, true) : {};
    const t = top(m.prev.candidates, c);
    prev = { ...m.prev, counts: c, chosen: t.length === 1 ? t[0] : null, tie: t.length > 1 ? t : null };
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
  const key = `v:${m.day}:${who}`, before = await env.FOLLOWS.get(key);
  // the totals shown are the last count (taken before this vote is stored) with this vote moved in, until the next
  // recount; the vote itself is what is stored
  const c = { ...(await counts(env, m.day, false).catch(() => ({}))) };
  await env.FOLLOWS.put(key, d.cid, { metadata: { c: d.cid }, expirationTtl: 86400 * 14 });
  if (before !== d.cid) {
    if (before && c[before] > 0) c[before]--;
    c[d.cid] = (c[d.cid] || 0) + 1;
  }
  return json({ ok: true, counts: c });
}
