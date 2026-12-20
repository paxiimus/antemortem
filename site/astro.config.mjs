// Static site for antemortem.fyi, served by Cloudflare Pages. functions/_middleware.js adds the country
// block, security headers and redirects to the API host. The API itself is not behind Cloudflare.
import { defineConfig } from "astro/config";
import sitemap from "@astrojs/sitemap";

export default defineConfig({
  site: "https://antemortem.fyi",
  trailingSlash: "never",
  // privacy.html, not privacy/index.html: the store listings link /privacy.html. Pages serves it at /privacy.
  build: { format: "file", inlineStylesheets: "never" },   // CSP: style-src 'self', no inline CSS
  integrations: [sitemap({ filter: p => !p.endsWith("/404"), serialize: i => ({ ...i, url: i.url.replace(/\.html$/, "") }) })],
});
