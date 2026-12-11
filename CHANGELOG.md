# Changelog

## 1.1.0 — 2026-12-11

- **Root is the service hub**: `/` serves the directory, `/status.json` and the
  hub shell; `/hub/*` 308s to `/`. `/chx/*` is the cockpit, `/yuantian/*` stays.
- **CHX moved to `/chx/`**: `routes/30-chx.caddy` strips the prefix; the app
  injects `<base href="/chx/">`, and its manifest, Service Worker, API/SSE and
  CSV links are base-path aware. Old root-scoped CHX workers/caches are cleaned.
- **Explicit 404**: `routes/99-default.caddy` replaces the old CHX catch-all;
  unknown paths no longer render the cockpit SPA.
- **Diagnostics**: `/chx/healthz` and `/chx/api/{health,access,refresh,version}`
  are blocked at the edge alongside the root equivalents.
- **Status**: the TLS probe now fetches `/`; installer health checks `/`,
  `/chx/` and `/yuantian/livez`; `edge add` reserves `/chx/`.

## 1.0.0 — 2026-12-11

First release of the consolidated edge.

- Single-owner `/etc/caddy` layout: global Caddyfile + `routes/` + `apps/`.
- Static service hub at `/hub/` with live status, latency, versions, 24h
  availability, tunnel, certificate and host resource panels.
- `edge` CLI: `validate`, `reload`, `add`, `remove`, `list`, `status`, `check`,
  `doctor`, `cert`, `backup`, `logs`.
- `edge-status.timer`: 30 s parallel probes, 24h hourly ring, 3-failure restart
  with 5-minute cooldown.
- `edge-backup.timer`: daily consistent SQLite + config + secret archive,
  30-day retention, restore hints.
- 8443 relay token moved to `/etc/caddy/edge.env` (0600); browser `?k=`
  navigation is redirected to a clean URL after planting the cookie; API
  clients are unchanged.
- HTTP/3 (h1/h2/h3), baseline security headers, journald access log with the
  relay token filtered.
- Upstream keepalive set to 55 s (below the Node/Python 65 s idle timeout).
- Installer validates before touching production, backs up config, health-checks
  all public routes and rolls Caddy back on failure.
- Hardening: Caddy sandbox (exposure score 8.8 → 3.4), SSH key-only baseline,
  journald 500 MB cap, hostname/kernel removed from the public status file.
- Correctness fixes found by end-to-end tests: private diagnostics must be a
  `handle` before the CHX catch-all; argon2id `basic_auth` needs its algorithm;
  `.webmanifest` needs an explicit content type; backup needs
  `CAP_DAC_READ_SEARCH` to read 0700 app state; the installer's health check
  must not roll back Caddy just because an app is unhealthy.
- `edge add` defaults to `Host: 127.0.0.1:<port>`; `--preserve-host` keeps the
  original Host. Auth is the only private mode; no misleading `--private`.
- Managed route/app pruning (`.edge-managed`) keeps removed built-ins from
  lingering while preserving user routes added by `edge add`.

## 1.0.1 — 2026-12-11

- **8443 relay compression**: zstd/gzip on the warehouse uplink; the uplink is
  the scarce path. PDFs and already-encoded bodies are left alone. Verified
  status JSON 672 B → 465 B gzip.
- Docs: hub screenshot and final hardening notes.
