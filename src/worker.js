// landnam.world: serves ./site, and handles the mailing list.
// Sign-up is double opt-in: an address is only added after its owner clicks the link sent to it.
// Secrets (set in Cloudflare, never in git): RESEND_API_KEY, SIGN_SECRET.  Vars: MAIL_FROM, RESEND_SEGMENT (optional).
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
  await resend(env, "/emails", {
    from: env.MAIL_FROM || "Landnám <hello@landnam.world>", to: [email],
    subject: "Confirm: news from Landnám",
    text: `Someone, hopefully you, asked to hear from Landnám at this address.\n\nTo confirm, open this link:\n${link}\n\n` +
          "You will get one message when the world opens on 1 January 2027, and after that at most one a week. " +
          "If this was not you, do nothing and you will not hear from us again.\n\nlandnam.world",
  });
  return json({ ok: true });                         // the same answer whether or not the address was known
}

async function confirm(url, env) {
  const email = (url.searchParams.get("e") || "").toLowerCase(), day = +url.searchParams.get("d");
  const fresh = Math.floor(Date.now() / 864e5) - day <= 7;
  const good = env.SIGN_SECRET && ok.test(email) && fresh && url.searchParams.get("t") === await sign(env.SIGN_SECRET, `${email}|${day}`);
  if (good) {
    const body = { email, unsubscribed: false };
    if (env.RESEND_SEGMENT) body.segments = [{ id: env.RESEND_SEGMENT }];
    await resend(env, "/contacts", body);
  }
  return Response.redirect(`${url.origin}/?subscribed=${good ? 1 : 0}#follow`, 303);
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.hostname === "www.landnam.world") return Response.redirect(`https://landnam.world${url.pathname}${url.search}`, 301);
    if (url.pathname === "/api/subscribe" && req.method === "POST") return subscribe(req, env);
    if (url.pathname === "/api/subscribe") return json({ ready: !!(env.RESEND_API_KEY && env.SIGN_SECRET) });
    if (url.pathname === "/api/confirm") return confirm(url, env);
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
    return env.ASSETS.fetch(req);
  },
};
