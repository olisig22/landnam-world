// Follow a being (19 Dec 2026): a reader leaves an address on a being's page and gets at most one letter a day
// about that being's life: what it did, made, found, its children, and its death. Double opt-in, one-click stop.
// Storage: the KV namespace bound as FOLLOWS, keys "f:<world>:<being id>:<email>" -> {"name", "since"}.
// The world's server asks which beings are followed and sends what happened to them (POST /api/notify),
// authenticated with NOTIFY_SECRET, set both as a Worker secret and in the server's .env. Nothing here changes the world.
const ok = /^[^\s@<>"]{1,64}@[^\s@<>"]{1,180}\.[a-z]{2,24}$/i;
const MAX_PER_ADDRESS = 9;
const json = (o, s = 200, h = {}) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json", ...h } });
const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const slug = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);

export function cors(req) {
  const o = req.headers.get("origin") || "";
  const allowed = /^https:\/\/(landnam\.world|dataservice\.is)$/.test(o) ? o : "https://landnam.world";
  return { "access-control-allow-origin": allowed, "access-control-allow-methods": "POST, GET, OPTIONS",
           "access-control-allow-headers": "content-type", vary: "origin" };
}

async function sign(secret, text) {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const b = new Uint8Array(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(text)));
  return btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function same(a, b) {               // compare secrets without leaking how much matched
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

async function send(env, mails) {    // Resend takes up to 100 letters per batch call; returns the addresses reached
  const sent = new Set();
  for (let i = 0; i < mails.length; i += 100) {
    const part = mails.slice(i, i + 100);
    try {
      const r = await fetch("https://api.resend.com/emails/batch", {
        method: "POST", body: JSON.stringify(part),
        headers: { authorization: `Bearer ${env.RESEND_API_KEY}`, "content-type": "application/json" },
      });
      if (r.ok) for (const m of part) sent.add(m.to[0]);
    } catch {}
  }
  return sent;
}

function letter(origin, title, intro, blocks, foot) {
  const serif = "Georgia,'Times New Roman',serif", sans = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif";
  const body = blocks.map((b) => `<tr><td style="padding:18px 28px 0;font-family:${serif};font-size:20px;color:#e8b45a;">${esc(b.head)}</td></tr>` +
    b.lines.map((l) => `<tr><td style="padding:6px 28px 0;font-family:${sans};font-size:15px;line-height:1.55;color:#d6dbe3;">${esc(l)}</td></tr>`).join("") +
    (b.link ? `<tr><td style="padding:8px 28px 0;font-family:${sans};font-size:13px;"><a href="${esc(b.link)}" style="color:#8f99a8;">${esc(b.linkText)}</a></td></tr>` : "")).join("");
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><title>${esc(title)}</title></head><body style="margin:0;padding:0;background:#0b0d11;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#0b0d11;"><tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;">
<tr><td style="padding:8px 28px 4px;font-family:${serif};font-size:22px;letter-spacing:.08em;color:#e8b45a;">LANDNÁM</td></tr>
<tr><td style="padding:12px 28px 0;font-family:${serif};font-size:22px;line-height:1.4;color:#e8ebf0;">${esc(intro)}</td></tr>
${body}
<tr><td style="padding:30px 28px 0;"><div style="border-top:1px solid #27303c;font-size:0;line-height:0;">&nbsp;</div></td></tr>
<tr><td style="padding:14px 28px 28px;font-family:${sans};font-size:12px;line-height:1.6;color:#5f6876;">${foot}<br>
<a href="${origin}" style="color:#e8b45a;text-decoration:none;">landnam.world</a> · A world without a script.</td></tr>
</table></td></tr></table></body></html>`;
}

// POST /api/follow {email, world, id, name}: sends the confirmation letter.
export async function follow(req, env) {
  const h = cors(req);
  if (!env.FOLLOWS || !env.RESEND_API_KEY || !env.SIGN_SECRET) return json({ ok: false, reason: "not connected" }, 503, h);
  let d = {};
  try { d = await req.json(); } catch {}
  const email = String(d.email || "").trim().toLowerCase(), world = slug(d.world), id = parseInt(d.id, 10);
  const name = String(d.name || "").slice(0, 40);
  if (d.website) return json({ ok: true }, 200, h);
  if (!ok.test(email) || !world || !(id > 0) || !name) return json({ ok: false, reason: "input" }, 400, h);
  const day = Math.floor(Date.now() / 864e5), origin = new URL(req.url).origin;
  const t = await sign(env.SIGN_SECRET, `follow|${email}|${world}|${id}|${day}`);
  const q = new URLSearchParams({ e: email, w: world, i: String(id), n: name, d: String(day), t });
  const link = `${origin}/api/follow/confirm?${q}`;
  const sent = await send(env, [{
    from: env.MAIL_FROM || "Landnám <hello@landnam.world>", to: [email], subject: `Follow ${name}?`,
    html: letter(origin, `Follow ${name}?`, `Someone, hopefully you, wants to follow ${name} in Landnám.`,
      [{ head: "One click", lines: [`You'll get at most one letter a day about ${name}: what it does, makes and finds, its children, and its end.`],
         link, linkText: `Yes, follow ${name}` }],
      "If this wasn't you, ignore this and nothing happens."),
    text: `Follow ${name} in Landnám? Open this link to confirm:\n${link}\n\nAt most one letter a day. If this wasn't you, ignore this.`,
  }]);
  if (!sent.has(email)) return json({ ok: false, reason: "mail" }, 502, h);   // said plainly: nothing was sent
  return json({ ok: true }, 200, h);
}

export async function confirmFollow(url, env) {
  const p = url.searchParams, email = (p.get("e") || "").toLowerCase(), world = slug(p.get("w")), id = parseInt(p.get("i"), 10);
  const name = (p.get("n") || "").slice(0, 40), day = +p.get("d");
  const fresh = Math.floor(Date.now() / 864e5) - day <= 7;
  let good = !!(env.FOLLOWS && env.SIGN_SECRET && ok.test(email) && world && id > 0 && fresh &&
    p.get("t") === await sign(env.SIGN_SECRET, `follow|${email}|${world}|${id}|${day}`));
  if (good) {
    const mine = await env.FOLLOWS.list({ prefix: `e:${email}:` });
    if (mine.keys.length >= MAX_PER_ADDRESS) good = false;
    else {
      const since = new Date().toISOString().slice(0, 10);
      await env.FOLLOWS.put(`f:${world}:${id}:${email}`, JSON.stringify({ name, since }));
      await env.FOLLOWS.put(`e:${email}:${world}:${id}`, "1");
    }
  }
  return Response.redirect(`${url.origin}/?followed=${good ? encodeURIComponent(name) : 0}`, 303);
}

export async function stopFollow(url, env) {
  const p = url.searchParams, email = (p.get("e") || "").toLowerCase(), world = slug(p.get("w")), id = parseInt(p.get("i"), 10);
  const good = !!(env.FOLLOWS && env.SIGN_SECRET && p.get("t") === await sign(env.SIGN_SECRET, `stop|${email}|${world}|${id}`));
  if (good) {
    await env.FOLLOWS.delete(`f:${world}:${id}:${email}`);
    await env.FOLLOWS.delete(`e:${email}:${world}:${id}`);
  }
  return new Response(`<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<body style="background:#0b0d11;color:#e8ebf0;font-family:Georgia,serif;padding:40px;text-align:center">
<p style="font-size:20px">${good ? "Done. You won't hear about this being again." : "That link didn't work."}</p>
<p><a href="${url.origin}" style="color:#e8b45a">landnam.world</a></p></body>`, { headers: { "content-type": "text/html; charset=utf-8" } });
}

// GET /api/notify?world=w : which beings are followed (the server asks before it gathers news). Auth: NOTIFY_SECRET.
// POST /api/notify {world, items:[{id, name, lines:[...], died?, children?:[{id,name}]}]} : one letter per address.
export async function notify(req, env) {
  if (!env.FOLLOWS || !env.NOTIFY_SECRET || !same(req.headers.get("x-notify") || "", env.NOTIFY_SECRET)) return json({ ok: false }, 403);
  const url = new URL(req.url), origin = url.origin;
  if (req.method === "GET") {
    const world = slug(url.searchParams.get("world")), ids = new Set();
    let cursor;
    do {
      const r = await env.FOLLOWS.list({ prefix: `f:${world}:`, cursor });
      for (const k of r.keys) ids.add(+k.name.split(":")[2]);
      cursor = r.list_complete ? null : r.cursor;
    } while (cursor);
    return json({ world, ids: [...ids] });
  }
  const d = await req.json(), world = slug(d.world), per = new Map(), gone = [];
  for (const it of (d.items || []).slice(0, 500)) {
    const id = parseInt(it.id, 10), lines = (it.lines || []).map(String).slice(0, 12);
    if (!(id > 0) || (!lines.length && !it.died)) continue;
    let cursor;
    do {
      const r = await env.FOLLOWS.list({ prefix: `f:${world}:${id}:`, cursor });
      for (const k of r.keys) {
        const email = k.name.split(":").slice(3).join(":");
        if (!per.has(email)) per.set(email, []);
        const stop = `${origin}/api/follow/stop?` + new URLSearchParams({ e: email, w: world, i: String(id),
          t: await sign(env.SIGN_SECRET, `stop|${email}|${world}|${id}`) });
        const kids = (it.children || []).map((c) => c.name).filter(Boolean);
        per.get(email).push({ head: it.died ? `${it.name} has died` : it.name,
          lines: lines.concat(it.died && kids.length ? [`${it.name} leaves ${kids.join(", ")}. You can follow a child on its page.`] : []),
          link: stop, linkText: `Stop following ${it.name}` });
        // the follow of a being that died ends only once its last letter has gone out (below)
        if (it.died) gone.push([email, k.name, `e:${email}:${world}:${id}`]);
      }
      cursor = r.list_complete ? null : r.cursor;
    } while (cursor);
  }
  const mails = [...per].map(([email, blocks]) => ({
    from: env.MAIL_FROM || "Landnám <hello@landnam.world>", to: [email],
    subject: blocks.length === 1 ? `${blocks[0].head}: today in Landnám` : `${blocks.length} beings you follow: today in Landnám`,
    html: letter(origin, "Today in Landnám", "What happened today to the beings you follow.", blocks,
      "You get this because you chose to follow these beings. Each has its own stop link above."),
    text: blocks.map((b) => `${b.head}\n${b.lines.map((l) => "- " + l).join("\n")}\nStop: ${b.link}`).join("\n\n"),
  }));
  // Letters that failed last time go again first (kept here for 3 days, "q:<world>:<email>"), each exactly once.
  const retry = [];
  let qc;
  do {
    const r = await env.FOLLOWS.list({ prefix: `q:${world}:`, cursor: qc });
    for (const k of r.keys) { const v = await env.FOLLOWS.get(k.name, "json"); if (v && v.mail) retry.push([k.name, v]); }
    qc = r.list_complete ? null : r.cursor;
  } while (qc);
  const again = await send(env, retry.map(([, v]) => v.mail));
  for (const [key, v] of retry) if (again.has(v.mail.to[0])) {
    await env.FOLLOWS.delete(key);
    for (const g of v.gone || []) await env.FOLLOWS.delete(g);
  }
  const sent = await send(env, mails);
  const endsOf = (email) => gone.filter((g) => g[0] === email).flatMap((g) => g.slice(1));
  for (const m of mails) {
    const email = m.to[0];
    if (sent.has(email)) for (const key of endsOf(email)) await env.FOLLOWS.delete(key);
    // a letter that did not go out is kept and sent once more next time; the news itself is not asked for again,
    // so nobody who did get it gets it twice
    else await env.FOLLOWS.put(`q:${world}:${email}`, JSON.stringify({ mail: m, gone: endsOf(email) }), { expirationTtl: 86400 * 3 });
  }
  return json({ ok: sent.size === mails.length, letters: sent.size, failed: mails.length - sent.size,
                retried: again.size, waiting: retry.length - again.size + mails.length - sent.size });
}
