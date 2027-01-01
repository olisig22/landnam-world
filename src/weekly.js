// The weekly letter (1 Jan 2027). Everyone who confirmed the mailing list gets at most one letter a week about what
// happened in the world. The world's server writes the letter from its own record (weekly.py) and hands it here; this
// Worker sends it as a Resend broadcast to the Landnám segment, with Resend's own unsubscribe link.
//
// POST /api/weekly {subject, html, text, test?}    auth: x-notify NOTIFY_SECRET
//   test = an address: that address alone gets the letter (a preview); nothing goes to the list.
// POST /api/weekly/migrate {since}                 auth: x-notify NOTIFY_SECRET
//   puts the confirmed, subscribed contacts created on or after `since` (YYYY-MM-DD) into the Landnám segment
//   (sign-ups from before the segment existed). Returns how many.
// The segment is RESEND_SEGMENT if set, else one named "Landnám weekly letter", found or made once and kept in KV.
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json" } });
const NAME = "Landnám weekly letter";

async function api(env, method, path, body) {
  const r = await fetch("https://api.resend.com" + path, {
    method, body: body ? JSON.stringify(body) : undefined,
    headers: { authorization: `Bearer ${env.RESEND_API_KEY}`, "content-type": "application/json" },
  });
  let d = null;
  try { d = await r.json(); } catch {}
  return { ok: r.ok || r.status === 409, status: r.status, d };
}

export async function segment(env) {
  if (env.RESEND_SEGMENT) return env.RESEND_SEGMENT;
  const kept = env.FOLLOWS && await env.FOLLOWS.get("cfg:segment");
  if (kept) return kept;
  let id = null;
  const list = await api(env, "GET", "/segments");
  if (list.ok && list.d && Array.isArray(list.d.data)) id = (list.d.data.find((s) => s.name === NAME) || {}).id || null;
  if (!id) {
    const made = await api(env, "POST", "/segments", { name: NAME });
    id = made.ok && made.d ? made.d.id : null;
  }
  if (id && env.FOLLOWS) await env.FOLLOWS.put("cfg:segment", id);
  return id;
}

function authed(req, env) {   // the same header and secret as /api/notify (x-notify: NOTIFY_SECRET)
  const a = req.headers.get("x-notify") || "", b = env.NOTIFY_SECRET || "";
  if (!b || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

export async function weekly(req, env) {
  if (!authed(req, env)) return json({ ok: false }, 403);
  if (!env.RESEND_API_KEY) return json({ ok: false, reason: "not connected" }, 503);
  let d = {};
  try { d = await req.json(); } catch {}
  const subject = String(d.subject || "").slice(0, 150), html = String(d.html || ""), text = String(d.text || "");
  if (!subject || !html) return json({ ok: false, reason: "input" }, 400);
  const from = env.MAIL_FROM || "Landnám <hello@landnam.world>";
  if (d.test) {
    const r = await api(env, "POST", "/emails", { from, to: [String(d.test)], subject: "[preview] " + subject,
      html: html.replace(/\{\{\{RESEND_UNSUBSCRIBE_URL\}\}\}/g, "https://landnam.world/"), text });
    return json({ ok: r.ok, preview: true, status: r.status });
  }
  const seg = await segment(env);
  if (!seg) return json({ ok: false, reason: "no segment" }, 502);
  const r = await api(env, "POST", "/broadcasts", { segment_id: seg, from, subject, html, text,
    name: `Weekly letter ${new Date().toISOString().slice(0, 10)}`, send: true });
  return json({ ok: r.ok, status: r.status, id: r.d && r.d.id });
}

export async function migrate(req, env) {
  if (!authed(req, env)) return json({ ok: false }, 403);
  let d = {};
  try { d = await req.json(); } catch {}
  const since = String(d.since || "");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(since)) return json({ ok: false, reason: "since" }, 400);
  const seg = await segment(env);
  if (!seg) return json({ ok: false, reason: "no segment" }, 502);
  let after = "", added = 0, seen = 0;
  for (let page = 0; page < 50; page++) {
    const r = await api(env, "GET", `/contacts?limit=100${after ? "&after=" + after : ""}`);
    if (!r.ok || !r.d || !Array.isArray(r.d.data)) return json({ ok: false, reason: "list", status: r.status, added });
    for (const c of r.d.data) {
      seen++;
      if (c.unsubscribed || String(c.created_at || "").slice(0, 10) < since) continue;
      const a = await api(env, "POST", `/contacts/${encodeURIComponent(c.id)}/segments/${seg}`);
      if (a.ok) added++;
    }
    if (!r.d.has_more || !r.d.data.length) break;
    after = r.d.data[r.d.data.length - 1].id;
  }
  return json({ ok: true, segment: seg, seen, added });
}

// POST /api/weekly/header?name=header-YYYY-Www.png, body = the PNG       auth: x-notify NOTIFY_SECRET
export async function header(req, env) {
  if (!authed(req, env) || !env.FOLLOWS) return json({ ok: false }, 403);
  const name = new URL(req.url).searchParams.get("name") || "";
  if (!/^header-\d{4}-W\d{2}\.png$/.test(name)) return json({ ok: false, reason: "name" }, 400);
  const png = await req.arrayBuffer();
  const sig = new Uint8Array(png.slice(0, 8));
  if (png.byteLength > 2e6 || sig[0] !== 137 || sig[1] !== 80 || sig[2] !== 78 || sig[3] !== 71) return json({ ok: false, reason: "png" }, 400);
  await env.FOLLOWS.put("img:" + name, png, { expirationTtl: 60 * 60 * 24 * 400 });
  return json({ ok: true, url: new URL("/mail/weekly/" + name, req.url).href });
}

// POST /api/weekly/count       auth: x-notify NOTIFY_SECRET
// How many are on the mailing list, and how many joined on each of the last days. Numbers only, never addresses.
export async function count(req, env) {
  if (!authed(req, env)) return json({ ok: false }, 403);
  let after = "", total = 0, subscribed = 0;
  const days = {};
  for (let page = 0; page < 50; page++) {
    const r = await api(env, "GET", `/contacts?limit=100${after ? "&after=" + after : ""}`);
    if (!r.ok || !r.d || !Array.isArray(r.d.data)) return json({ ok: false, reason: "list", status: r.status });
    for (const c of r.d.data) {
      total++;
      if (!c.unsubscribed) subscribed++;
      const d = String(c.created_at || "").slice(0, 10);
      days[d] = (days[d] || 0) + 1;
    }
    if (!r.d.has_more || !r.d.data.length) break;
    after = r.d.data[r.d.data.length - 1].id;
  }
  const last = Object.fromEntries(Object.entries(days).sort().slice(-14));
  return json({ ok: true, total, subscribed, joined_by_day: last });
}
