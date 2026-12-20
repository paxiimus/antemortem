// Runs on Cloudflare in front of every page (assets are excluded in public/_routes.json).
// Country block, www → bare domain, old API paths → the API host, and security headers.
// Pages settings → Environment variables: GEO_BLOCK (default "GB"), GEO_ALLOW_IPS (your own IPs, comma-separated).
const API = "https://api.antemortem.fyi";
const HEADERS = {
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), interest-cohort=()",
  "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
};
const UNAVAILABLE = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Not available · Ante Mortem</title><meta name="robots" content="noindex"></head><body>
<h1>Not available here.</h1><p>Ante Mortem isn't available in the United Kingdom.</p></body></html>`;
const list = v => (v || "").split(",").map(s => s.trim()).filter(Boolean);

function secure(res) {
  const r = new Response(res.body, res);
  for (const [k, v] of Object.entries(HEADERS)) r.headers.set(k, v);
  return r;
}

export async function onRequest({ request, next, env }) {
  const url = new URL(request.url);
  if (url.hostname.startsWith("www.")) {
    url.hostname = url.hostname.slice(4);
    return Response.redirect(url.toString(), 301);
  }
  const blocked = list(env.GEO_BLOCK ?? "GB").map(c => c.toUpperCase());
  const ip = request.headers.get("CF-Connecting-IP") || "";
  if (blocked.includes(request.cf?.country) && !list(env.GEO_ALLOW_IPS).includes(ip)) {
    return secure(new Response(UNAVAILABLE, { status: 451, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } }));
  }
  // Contact links, check-ins and memorial pages live on the API host.
  const m = url.pathname.match(/^\/(c|checkin|necropolis|cemetery)(\/.*)?$/);
  if (m) {
    const path = m[1] === "cemetery" ? `/necropolis${m[2] || "/"}` : url.pathname;
    return Response.redirect(`${API}${path}${url.search}`, 301);
  }
  return secure(await next());
}
