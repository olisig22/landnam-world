// "Latest on X" on the landing page (1 Jan 2027). The world's server posts to X and then hands each post here
// (xpost.py share()), because the server itself sits behind Cloudflare Access. Kept in KV: the newest 10, with pictures.
//   POST /api/xrecent {id, date, text, img?: base64, type?}   auth: x-notify NOTIFY_SECRET
//   GET  /api/xrecent                                        -> [{id, date, text, img?}] newest first
//   GET  /api/ximg/<id>                                      -> the picture
const json = (o, s = 200, h = {}) => new Response(JSON.stringify(o), { status: s, headers: { "content-type": "application/json", ...h } });

function authed(req, env) {
  const a = req.headers.get("x-notify") || "", b = env.NOTIFY_SECRET || "";
  if (!b || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

export async function xrecent(req, env) {
  if (!env.FOLLOWS) return json([], 200);
  let list = [];
  try { list = JSON.parse(await env.FOLLOWS.get("x:recent") || "[]"); } catch {}
  if (req.method !== "POST") return json(list, 200, { "cache-control": "public, max-age=300" });
  if (!authed(req, env)) return json({ ok: false }, 403);
  let d = {};
  try { d = await req.json(); } catch {}
  const id = String(d.id || "");
  if (!/^\d{5,25}$/.test(id) || !d.text) return json({ ok: false, reason: "input" }, 400);
  const item = { id, date: String(d.date || "").slice(0, 10), text: String(d.text).slice(0, 2000) };
  if (d.img && /^image\/(png|jpeg)$/.test(d.type || "")) {
    const bin = Uint8Array.from(atob(String(d.img)), (c) => c.charCodeAt(0));
    if (bin.length < 3e6) {
      await env.FOLLOWS.put("ximg:" + id, bin, { metadata: { type: d.type } });
      item.img = "/api/ximg/" + id;
    }
  }
  list = [item, ...list.filter((p) => p.id !== id)].slice(0, 10);
  await env.FOLLOWS.put("x:recent", JSON.stringify(list));
  return json({ ok: true, n: list.length });
}

export async function ximg(id, env) {
  if (!/^\d{5,25}$/.test(id) || !env.FOLLOWS) return new Response("not found", { status: 404 });
  const r = await env.FOLLOWS.getWithMetadata("ximg:" + id, "arrayBuffer");
  if (!r || !r.value) return new Response("not found", { status: 404 });
  return new Response(r.value, { headers: { "content-type": (r.metadata && r.metadata.type) || "image/png", "cache-control": "public, max-age=86400" } });
}
