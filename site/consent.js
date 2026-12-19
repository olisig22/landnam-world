// Google Analytics for landnam.world, only with the visitor's consent (Consent Mode v2, same as watx.io).
// Google's script is not even fetched until the visitor accepts (19 Dec 2026: with Consent Mode alone, a declined
// visitor's browser still loaded it and could send cookieless pings, which the privacy page says we do not do).
// The choice is kept in localStorage and can be changed from the privacy page.
(function () {
  var GA_ID = "G-V2P1CVNSYW";                    // the Measurement ID of the landnam.world property, e.g. G-XXXXXXXXXX
  var KEY = "landnam_consent";
  if (!GA_ID) return;
  function read() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function save(v) { try { localStorage.setItem(KEY, v); } catch (e) {} }
  window.dataLayer = window.dataLayer || [];
  window.gtag = function () { dataLayer.push(arguments); };
  gtag("consent", "default", { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied",
                               analytics_storage: read() === "granted" ? "granted" : "denied" });
  var loaded = false;
  function load() {
    if (loaded) return; loaded = true;
    gtag("js", new Date());
    gtag("config", GA_ID);
    var s = document.createElement("script"); s.async = true; s.src = "https://www.googletagmanager.com/gtag/js?id=" + GA_ID;
    document.head.appendChild(s);
  }
  if (read() === "granted") load();
  window.landnamConsent = function (v) { save(v); gtag("consent", "update", { analytics_storage: v === "granted" ? "granted" : "denied" });
    if (v === "granted") load();
    var b = document.getElementById("landnam-consent"); if (b) b.remove(); };
  function banner() {
    var el = document.createElement("div"); el.id = "landnam-consent"; el.setAttribute("role", "dialog"); el.setAttribute("aria-label", "Cookie consent");
    el.style.cssText = "position:fixed;left:12px;right:12px;bottom:12px;z-index:9999;max-width:560px;margin:0 auto;background:#141922;" +
      "color:#e8ebf0;border:1px solid #27303c;border-radius:12px;padding:14px 16px;font:14px/1.45 system-ui,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.4)";
    el.innerHTML = '<div style="margin-bottom:10px">Landn\u00e1m uses Google Analytics to count visits, only if you agree. ' +
      '<a href="/privacy.html" style="color:#e8b45a">Privacy</a></div><div style="display:flex;gap:8px;justify-content:flex-end">' +
      '<button type="button" onclick="landnamConsent(\'denied\')" style="padding:8px 14px;border-radius:8px;border:1px solid #e8b45a;background:transparent;color:#e8ebf0;cursor:pointer">Decline</button>' +
      '<button type="button" onclick="landnamConsent(\'granted\')" style="padding:8px 14px;border-radius:8px;border:0;background:#e8b45a;color:#0b0d11;font-weight:600;cursor:pointer">Accept</button></div>';
    document.body.appendChild(el);
  }
  if (!read()) { if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", banner); else banner(); }
})();
