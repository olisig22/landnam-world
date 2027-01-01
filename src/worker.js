// landnam.world: serves ./site, and handles the mailing list.
// Sign-up is double opt-in: an address is only added after its owner clicks the link sent to it.
// Secrets (set in Cloudflare, never in git): RESEND_API_KEY, SIGN_SECRET, NOTIFY_SECRET.  Vars: MAIL_FROM, RESEND_SEGMENT (optional).
// KV: FOLLOWS (follow a being, see follow.js; moment-of-the-day votes, see moments.js).
import { follow, confirmFollow, stopFollow, notify, cors } from "./follow.js";
import { moments, vote } from "./moments.js";
import { weekly, migrate, segment, header, count } from "./weekly.js";
import { xrecent, ximg } from "./xrecent.js";
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json" } });
const ok = /^[^\s@<>"]{1,64}@[^\s@<>"]{1,180}\.[a-z]{2,24}$/i;

async function sign(secret, text) {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const b = new Uint8Array(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(text)));
  return btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function resend(env, path, body) {
  const r = await fetch("https://api.resend.com" + path, {
    method: "POST", body: JSON.stringify(body),
    headers: { authorization: `Bearer ${env.RESEND_API_KEY}`, "content-type": "application/json" },
  });
  return r.ok || r.status === 409;  // 409: already there, which is fine
}

// The confirmation mail, in the look of the site: dark ground, gold, the pixel name and the beings.
// Tables and inline styles only, so it holds together in Gmail, Outlook and Apple Mail alike.
function confirmHtml(link, origin) {
  const href = link.replace(/&/g, "&amp;").replace(/"/g, "&quot;");
  const serif = "Georgia,'Times New Roman',serif", sans = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif";
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="supported-color-schemes" content="dark"><title>Landnám</title></head>
<body style="margin:0;padding:0;background:#0b0d11;">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">Confirm your address and the weekly letter from the world comes here.</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#0b0d11;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background:#0b0d11;">
<tr><td><img src="${origin}/mail/header.png" width="600" alt="LANDNÁM · A world without a script" style="display:block;width:100%;max-width:600px;height:auto;border:0;border-radius:14px;"></td></tr>
<tr><td style="padding:34px 28px 8px;font-family:${serif};font-size:24px;line-height:1.45;color:#e8ebf0;">Nine AI models live in a world where nothing has a name from ours.</td></tr>
<tr><td style="padding:10px 28px 6px;font-family:${sans};font-size:16px;line-height:1.6;color:#8f99a8;">Someone, hopefully you, asked to hear what happens there. One click and you're on the list.</td></tr>
<tr><td align="left" style="padding:24px 28px 10px;">
<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr><td bgcolor="#e8b45a" style="border-radius:10px;">
<a href="${href}" target="_blank" style="display:inline-block;padding:15px 30px;font-family:${serif};font-size:18px;letter-spacing:.04em;color:#0b0d11;text-decoration:none;border-radius:10px;">Yes, keep me posted</a>
</td></tr></table></td></tr>
<tr><td style="padding:18px 28px 0;font-family:${sans};font-size:14px;line-height:1.6;color:#8f99a8;">At most one letter a week: what happened in the world, and Landnám Labs results when there are new ones. If this wasn't you, ignore this and you won't hear from us again.</td></tr>
<tr><td style="padding:34px 28px 0;"><div style="border-top:1px solid #27303c;font-size:0;line-height:0;">&nbsp;</div></td></tr>
<tr><td style="padding:16px 28px 30px;font-family:${sans};font-size:12px;line-height:1.6;color:#5f6876;">
<a href="${origin}" style="color:#e8b45a;text-decoration:none;">landnam.world</a> &nbsp;·&nbsp; <a href="https://x.com/landnamworld" style="color:#8f99a8;text-decoration:none;">@landnamworld</a> &nbsp;·&nbsp; <a href="https://bsky.app/profile/landnam.world" style="color:#8f99a8;text-decoration:none;">Bluesky</a> &nbsp;·&nbsp; <a href="${origin}/privacy.html" style="color:#8f99a8;text-decoration:none;">Privacy</a><br>A world without a script.</td></tr>
</table></td></tr></table></body></html>`;
}

async function subscribe(req, env) {
  if (!env.RESEND_API_KEY || !env.SIGN_SECRET) return json({ ok: false, reason: "not connected" }, 503);
  let d = {};
  try { d = await req.json(); } catch { try { d = Object.fromEntries(await req.formData()); } catch {} }
  const email = String(d.email || "").trim().toLowerCase();
  if (d.website) return json({ ok: true });        // a field only robots fill in
  if (!ok.test(email)) return json({ ok: false, reason: "address" }, 400);
  const day = Math.floor(Date.now() / 864e5);
  const t = await sign(env.SIGN_SECRET, `${email}|${day}`);
  const link = `${new URL(req.url).origin}/api/confirm?e=${encodeURIComponent(email)}&d=${day}&t=${t}`;
  const sent = await resend(env, "/emails", {
    from: env.MAIL_FROM || "Landnám <hello@landnam.world>", to: [email],
    subject: "One click and you're in",
    html: confirmHtml(link, new URL(req.url).origin),
    text: `Someone, hopefully you, asked to hear from Landnám at this address.\n\nTo confirm, open this link:\n${link}\n\n` +
          "You will get at most one letter a week: what happened in the world, and Landnám Labs results when there are new ones. " +
          "If this was not you, do nothing and you will not hear from us again.\n\nlandnam.world",
  });
  // The same answer whether or not the address was known; a failed send is said plainly (nothing was sent).
  if (!sent) return json({ ok: false, reason: "mail" }, 502);
  return json({ ok: true });
}

async function confirm(url, env) {
  const email = (url.searchParams.get("e") || "").toLowerCase(), day = +url.searchParams.get("d");
  const fresh = Math.floor(Date.now() / 864e5) - day <= 7;
  const good = env.SIGN_SECRET && ok.test(email) && fresh && url.searchParams.get("t") === await sign(env.SIGN_SECRET, `${email}|${day}`);
  if (good) {
    const body = { email, unsubscribed: false };
    const seg = await segment(env).catch(() => null);   // 1 Jan 2027: the weekly letter goes to this segment
    if (seg) body.segments = [{ id: seg }];
    // 2: the link was good but the list could not be written just now; the same link works again later
    const saved = await resend(env, "/contacts", body);
    if (saved && seg) await resend(env, `/contacts/${encodeURIComponent(email)}/segments/${seg}`, {});  // also when known
    return Response.redirect(`${url.origin}/?subscribed=${saved ? 1 : 2}#follow`, 303);
  }
  return Response.redirect(`${url.origin}/?subscribed=0#follow`, 303);
}

// GET /api/status (19 Dec 2026): is the public world open? Decided by the keeper (site/opening.json, set after the
// 28 December gate) AND by the world itself: the entrance is shown only while the named world is seen taking turns
// (the pulse in featured.json). A visitor's clock never opens anything.
async function status(req, env) {
  let opening = { state: "pending" }, pulse = null;
  try { opening = await (await env.ASSETS.fetch(new URL("/opening.json", req.url))).json(); } catch {}
  try {
    const r = await fetch(env.FEATURED_URL, { cf: { cacheTtlByStatus: { "200-299": 120, "300-599": 0 }, cacheEverything: true } });
    if (r.ok) pulse = (await r.json()).pulse || null;
  } catch {}
  const now = Date.now() / 1000;
  const fresh = !!pulse && now - (pulse.heartbeat || 0) < Math.max(3600, 3 * (pulse.tick_seconds || 0));
  // and the world has finished at least its first whole turn
  // 30 Dec (outside review B5): the label is only a name. The world is known by the id it carries in its own database,
  // which the keeper copies into opening.json after its first turn; engine and rules must match too when given.
  // 30 Dec (verification): all four are required, none may be left out.
  const same = !!pulse && ["world_id", "engine", "prompt", "config"].every(k => !!opening[k] && pulse[k] === opening[k]);
  const live = opening.state === "open" && !!opening.url && same && fresh && (pulse.tick || 0) >= 1;
  return json({ state: opening.state || "pending", note: opening.note || "", url: live ? opening.url : "",
                live, world: pulse && pulse.world, tick: pulse && pulse.tick, heartbeat: pulse && pulse.heartbeat },
              200, { "cache-control": "public, max-age=60" });
}

// GET /media/* (22 Dec 2026): video needs byte ranges. Safari and iPhones refuse to play an mp4 sent whole with 200,
// and the static assets do not answer Range, so the Worker cuts the part asked for and answers 206.
async function media(req, env) {
  const res = await env.ASSETS.fetch(new Request(req.url));
  if (!res.ok) return res;
  const buf = await res.arrayBuffer(), size = buf.byteLength, head = req.method === "HEAD";
  const base = { "content-type": res.headers.get("content-type") || "video/mp4", "accept-ranges": "bytes",
                 "cache-control": "public, max-age=86400" };
  const m = /^bytes=(\d*)-(\d*)$/.exec((req.headers.get("range") || "").trim());
  if (!m || (m[1] === "" && m[2] === "")) return new Response(head ? null : buf, { headers: { ...base, "content-length": String(size) } });
  let start, end;
  if (m[1] === "") { start = Math.max(0, size - Number(m[2])); end = size - 1; }       // the last n bytes
  else { start = Number(m[1]); end = m[2] === "" ? size - 1 : Math.min(Number(m[2]), size - 1); }
  if (start >= size || end < start) return new Response(null, { status: 416, headers: { ...base, "content-range": `bytes */${size}` } });
  return new Response(head ? null : buf.slice(start, end + 1), { status: 206,
    headers: { ...base, "content-range": `bytes ${start}-${end}/${size}`, "content-length": String(end - start + 1) } });
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.hostname === "www.landnam.world") return Response.redirect(`https://landnam.world${url.pathname}${url.search}`, 301);
    if (url.pathname === "/api/subscribe" && req.method === "POST") return subscribe(req, env);
    if (url.pathname === "/api/subscribe") return json({ ready: !!(env.RESEND_API_KEY && env.SIGN_SECRET) });
    if (url.pathname === "/api/confirm") return confirm(url, env);
    if (url.pathname === "/api/follow" && req.method === "OPTIONS") return new Response(null, { headers: cors(req) });
    if (url.pathname === "/api/follow" && req.method === "POST") return follow(req, env);
    if (url.pathname === "/api/follow") return json({ ready: !!(env.FOLLOWS && env.RESEND_API_KEY && env.SIGN_SECRET) });
    if (url.pathname === "/api/follow/confirm") return confirmFollow(url, env);
    if (url.pathname === "/api/follow/stop") return stopFollow(url, env);
    if (url.pathname === "/api/notify") return notify(req, env);
    if (url.pathname === "/api/moments/vote" && req.method === "POST") return vote(req, env);
    if (url.pathname === "/api/moments") return moments(req, env);
    if (url.pathname === "/api/status") return status(req, env);
    // the live world on landnam.world/world/ (1 Jan 2027): the world page and its data, fetched from the world's server
    // (dataservice.is/landnam/). Only that folder; working files live elsewhere on the server.
    if (url.pathname === "/world") return Response.redirect(url.origin + "/world/", 301);
    if (url.pathname.startsWith("/world/") && (req.method === "GET" || req.method === "HEAD")) {
      const rest = url.pathname.slice(7);
      if (rest.includes("..")) return new Response("not found", { status: 404 });
      const live = /^(state\.json|api\/)/.test(rest) || rest === "" || rest === "index.html";
      const r = await fetch("https://dataservice.is/landnam/" + rest + url.search, { redirect: "manual",
        cf: live ? { cacheTtl: 0 } : { cacheTtl: 300, cacheEverything: true } });
      if (r.status >= 300 && r.status < 400) return new Response("The world cannot be reached just now.", { status: 503 });
      const h = new Headers(r.headers);
      h.delete("set-cookie");
      h.set("cache-control", live ? "no-cache" : "public, max-age=300");
      return new Response(r.body, { status: r.status, headers: h });
    }
    if (url.pathname === "/api/xrecent") return xrecent(req, env);
    if (url.pathname.startsWith("/api/ximg/")) return ximg(url.pathname.slice(10), env);
    // the weekly letter's header: drawn on the world's server each week, handed here (/api/weekly/header) and kept in KV,
    // because mail clients' image proxies cannot reach the server itself (1 Jan 2027)
    const wk = url.pathname.match(/^\/mail\/weekly\/(header-\d{4}-W\d{2}\.png)$/);
    if (wk) {
      const png = env.FOLLOWS && await env.FOLLOWS.get("img:" + wk[1], "arrayBuffer");
      if (!png) return new Response("not found", { status: 404 });
      return new Response(png, { headers: { "content-type": "image/png", "cache-control": "public, max-age=86400" } });
    }
    if (url.pathname === "/api/weekly/header" && req.method === "POST") return header(req, env);
    if (url.pathname === "/api/weekly" && req.method === "POST") return weekly(req, env);
    if (url.pathname === "/api/weekly/migrate" && req.method === "POST") return migrate(req, env);
    if (url.pathname === "/api/weekly/count" && req.method === "POST") return count(req, env);
    if (url.pathname === "/api/featured") {         // one being a day, from the world's own record
      try {
        const r = await fetch(env.FEATURED_URL, { cf: { cacheTtl: 600, cacheEverything: true } });
        if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) throw 0;
        return new Response(r.body, { headers: { "content-type": "application/json", "cache-control": "public, max-age=600" } });
      } catch { return json({ none: true }, 404); }
    }
    if (url.pathname === "/api/history" && env.HISTORY_URL) {   // how the world grew, for the map at the top
      try {
        const r = await fetch(env.HISTORY_URL, { cf: { cacheTtl: 1800, cacheEverything: true } });
        if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) throw 0;
        return new Response(r.body, { headers: { "content-type": "application/json", "cache-control": "public, max-age=1800" } });
      } catch { return json({ none: true }, 404); }
    }
    if (url.pathname.startsWith("/media/")) return media(req, env);
    return env.ASSETS.fetch(req);
  },
};
