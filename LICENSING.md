# Licensing

| Path | License |
|---|---|
| `backend/`, `scripts/`, `docker-compose*.yml`, `Caddyfile`, `Makefile` | AGPL-3.0-or-later (`backend/LICENSE`) |
| `packages/crypto/`, `packages/core/` | MIT |
| `app/` | MIT |
| `site/` (the landing page) | MIT |

Why the split: the crypto and client logic are MIT so anyone can audit, reuse and port them. The server is AGPL so a modified hosted copy must publish its changes. The app is MIT because the App Store's terms don't sit well with copyleft.

The name "Ante Mortem" and any logo are not covered by any of these licenses. See `TRADEMARK.md`.

## Third-party data

The production image downloads [IP Geolocation by DB-IP](https://db-ip.com) (the free country database, CC BY 4.0) at build time to enforce the country block in `backend/core/geo.py`. It isn't stored in this repository. Pages that refuse a visitor credit DB-IP.

The landing page bundles Instrument Serif, Newsreader and IBM Plex Mono from npm (`@fontsource`), under the SIL Open Font License 1.1.
