# Architecture

## Layout

```
Caddyfile                 global options + main vhost + imports
routes/                   public path routes, imported in lexical order
apps/                     extra site blocks: 8443 relay, local 9095 relay, update mirror
hub/                      single-file SSR service directory, private shell template, view model,
                          icons + manifest (no app process)
lib/edge/                 stdlib-only collector, view model (view.py), renderer (render.py), backup, CLI
services/builtin.json     built-in service registry
systemd/                  edge-status + edge-backup timers
deploy/install.sh         server-side installer (root)
deploy/update.sh          local uploader: git archive | ssh
deploy/caddy.service.d/   Caddy env-file drop-in
```

Runtime paths:

| Path | Purpose |
| --- | --- |
| `/etc/caddy/Caddyfile` | edge config (owned by this repo) |
| `/etc/caddy/routes/*.caddy` | public routes |
| `/etc/caddy/apps/*.caddy` | extra site blocks |
| `/etc/caddy/edge.env` | `CHX_PUBLIC_IP`, `WMSLINK_TOKEN` (0600) |
| `/etc/edge/services.json` | built-in service registry |
| `/etc/edge/services.d/*.json` | `edge add` registry entries |
| `/var/www/hub/` | rendered `index.html`, private `shell.html` template, schema-5 `status.json`, manifest + icons |
| `/var/lib/edge/` | uptime, stability, restart and tunnel-rate state (0700) |
| `/var/backups/edge/` | config snapshots and daily archives (0700) |

## Hub rendering

The hub is a single self-contained HTML document; no client framework and no second process.

- `hub-src/index.html` is a readable shell with `{{token}}` placeholders and `<!--@list-->` markers.
- `npm run build` minifies `styles.css` + `app.js` with esbuild, inlines both into `hub/shell.html`,
  hashes the icon set, writes `hub/manifest.webmanifest`, generates the CSP hash line in
  `routes/10-hub.caddy`, and renders the deterministic demo `hub/index.html`.
- `lib/edge/view.py` converts the raw collector document into the schema-5 display view model;
  formatting, tones, SVG ring/bars/spark geometry and the date-driven `holiday` flag (Dec 27 – Jan 6,
  UTC+8) all happen there.
- Every timer tick, `edge check --write` writes `/var/www/hub/status.json` and then
  `render.write_page()` atomically replaces `/var/www/hub/index.html` from `shell.html` and the
  same view model. First paint therefore carries live data; the browser never fetches or renders
  status on load and the page works with JavaScript disabled.
- `edge render` re-renders `index.html` from the stored view model (used by the installer right
  after copying the hub); `edge list` reads the stored view model.
- The client runtime only patches changed fields from the next `status.json` sweep (15 s cadence,
  paused while hidden, exponential back-off on failure) and wires theme, search, filters, keyboard
  shortcuts and announcements.

## Routing

`routes/` is imported in lexical order; a new service sorts before the final 404 handler and wins.
The public edge blocks `/healthz`, `/api/health`, `/api/access`, `/api/refresh` and
`/api/version` with 404. Apps keep those endpoints on loopback for their own operations. The hub
path matcher allow-lists `/`, `index.html`, `manifest.webmanifest`, `status.json` and the icon
set only; `shell.html` is never public.

`edge add` checks the name, path and port against reserved prefixes, writes
`routes/<priority>-<name>.caddy` and `services.d/<priority>-<name>.json`, validates and reloads
Caddy, rolls back the new files on failure, then probes the service and refreshes the hub.

Defaults: priority 50, health path `/healthz`, `keepalive 55s`, and `Host: 127.0.0.1:<port>` as the
upstream header. `--preserve-host` passes the public Host; `--no-health` probes the TCP port.

## Local WMS relay

Server-local consumers must not hairpin through the public IP. `apps/15-wmslink-loopback.caddy`
listens on `http://127.0.0.1:9095` and forwards in the same `9090 → 9080` tunnel order as the public
8443 relay. It keeps `Host: 127.0.0.1:9095` and sets `X-Forwarded-Port: 9095`, so the WMS `/login`
redirect stays on the same origin for clients that reject cross-origin redirects.

```sh
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9095/login   # 200
```

The public 8443 site is for browsers, phones and robots only. Yuantian points its primary
`origin_relay` here and keeps public 8443 as a fallback, removing roughly 22k internal TLS/NAT
round trips per day from the edge access log.

## Keepalive

Caddy closes idle upstreams at 55 s, below the apps' 65 s timeout. Upstream keepalive defaults
(2 minutes in Caddy, 5 s in Node, 20 s in Python) could reuse a stale socket; aligning them removes
the window where a request is written to a connection the app has already dropped.

## Design notes

The edge replaced a hand-edited 6.8 KB `/etc/caddy/Caddyfile` that three projects rewrote, with 27
timestamped backups, a `yuantian.health.timer` that re-injected the route every 30 seconds, and the
8443 relay token in a world-readable file. Ownership is now explicit, route files are small and
reviewable, secrets live in a 0600 env file, and every install is validated before it touches
production.

Measured on this box (loopback, before the edge rewrite): CHX `/api/snapshot` 19.6 KB → 3.9 KB
gzip in ~2.6 ms; yuantian workbench JSON 11.2 KB in ~1.5 ms; about 1,500 req/s at concurrency 8–10
with zero errors. The apps were never the bottleneck; this work targets the operational ceiling.
