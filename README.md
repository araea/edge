# Araea Edge

Single-owner TLS edge for a small personal cloud on one Aliyun ECS.

It replaces a hand-edited Caddyfile that three projects used to rewrite, with a
versioned directory of tiny route files, a service directory at `/`, a
30-second health collector and a daily consistent backup. No extra daemon: the
hub is static, and the collector is a systemd timer.

![Araea Edge service hub — dark](docs/hub-dark.png)

The same token system serves the light theme:

![Araea Edge service hub — light](docs/hub-light.png)

The 390 px mobile layout is [here](docs/hub-mobile.png).

```
Internet
   │  :443 (h2/h3)                     :8443 (h2/h3)
   ▼                                     ▼
Caddy ── /              → static hub      Caddy ── wmsk cookie / ?k= → SSH tunnel
      ── /chx/*         → 127.0.0.1:8787         └─ /out/*           → 127.0.0.1:9081
      ── /yuantian/*    → 127.0.0.1:8788
      ── /chx/api/stream → 8787, flush -1

edge-status.timer ── every 30s ── /var/www/hub/status.json
edge-backup.timer ── daily 03:40 ── /var/backups/edge/edge-*.tar.zst
```

## Why this exists

Before:

- One 6.8 KB `/etc/caddy/Caddyfile`; CHX, yuantian and the WMS relay each edited
  or re-injected into it. There were 27 timestamped backups.
- `yuantian.health.timer` rewrote the shared Caddyfile every 30 seconds when it
  thought the route was missing — a self-healing workaround for a config-ownership
  problem.
- The 8443 relay token was in the world-readable Caddyfile.
- Caddy's upstream keepalive defaults to 2 minutes, while Node defaults to 5 s
  and Python to 20 s. A reused upstream socket could be stale.
- No backups, no unified health view, no HTTP/3, no certificate-expiry visibility.

After:

- **One owner**: this repository owns `/etc/caddy`. App deploys only restart
  their own unit. Adding a service is `edge add`.
- **Modular routes**: `routes/05-private.caddy`, `10-hub.caddy`,
  `20-yuantian.caddy`, `30-chx.caddy`, `99-default.caddy`. New services sort
  before the final 404 handler and win.
- **Secrets out of config**: `/etc/caddy/edge.env` (0600), injected by systemd;
  the Caddyfile only contains `{$WMSLINK_TOKEN}`.
- **Browser token cleanup**: a `?k=` navigation plants the cookie and redirects
  to the same URL without `k`. API clients (`GET/HEAD /?k=`) get the cookie from
  a tiny local response, so bootstrap works even while the tunnel is down and
  never creates an anonymous WMS session; other `?k=` requests are proxied
  unchanged (POST is never turned into GET).
- **HTTP/3** with h2 fallback, **zstd/gzip**, filtered journald access logs with
  the relay token removed from every URI.
- **Service hub** at `/`: live status, latency, versions, 24h availability,
  tunnel, certificate, disk/memory/load.
- **Backups**: SQLite `backup()` + tar.zst, 30-day retention, restore hints.
- **Keepalive alignment**: Caddy closes idle upstreams at 55 s, below the apps'
  65 s timeout.

Measured on this box (loopback, before the edge rewrite): CHX `/api/snapshot`
19.6 KB → 3.9 KB gzip in ~2.6 ms; yuantian workbench JSON 11.2 KB in ~1.5 ms;
about 1,500 req/s at concurrency 8–10 with zero errors. The apps were never the
bottleneck. This work targets the operational ceiling, not micro-benchmarks.

## Layout

```
Caddyfile                 global options + main vhost + imports
routes/                   public path routes, imported in lexical order
apps/                     extra site blocks: 8443 relay, local 9095 relay, update mirror
hub/                      static service directory, icons + manifest (no app process)
lib/edge/                 stdlib-only status/backup/CLI code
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
| `/var/www/hub/` | static hub + `status.json` |
| `/var/lib/edge/` | uptime, stability, restart and tunnel-rate state (0700) |
| `/var/backups/edge/` | config snapshots and daily archives (0700) |

## Install / update

Prerequisites on the server: Debian 13, Caddy 2.11+, `curl`, `openssl`,
`zstd`, Python 3.11+, `systemd`. The SSH alias `bot` is used by the uploader.

```sh
# from a checkout, with a clean committed tree
sh deploy/update.sh bot HEAD
```

The uploader:

1. `git archive`s only committed files to `/opt/edge/releases/<sha>`.
2. Backs up the current Caddyfile/routes/apps/drop-in to
   `/var/backups/edge/config-<stamp>`.
3. Verifies the hub's inline-script CSP hash, manifest JSON, every icon file,
   PNG signatures and the `@hub` path coverage, then validates the staged
   Caddyfile before touching production.
4. Installs the hub with content-hash query strings (CSS, JS, icons, manifest),
   the CLI, timers and Caddy drop-in; reloads Caddy.
5. Checks `/`, the manifest, the two icon entry points, `/chx/`,
   `/yuantian/livez` and the 8443 site; rolls Caddy back on failure.

The old `Caddyfile.bak-*` files are not used. Keep or archive them after the
first successful install.

### First install and the relay token

`/etc/caddy/edge.env` is created from the existing Caddyfile token if present,
otherwise a random token is generated. It is never committed. The same token is
used by yuantian and wmsout, so rotating it requires updating all three:

```sh
sudoedit /etc/caddy/edge.env          # WMSLINK_TOKEN=...
sudo systemctl reload caddy
sudoedit /etc/yuantian/secret.toml    # gateway_key = "..."
sudoedit /etc/wmsout/config.json      # gatewayKey = "..."
sudo systemctl restart yuantian wmsout
```

## Add a service

```sh
# public: https://<ip>/notes/ -> 127.0.0.1:8790
edge add notes --port 8790 --display-name "Notes" \
  --desc "私人笔记" --icon globe --unit notes.service

# private: Basic Auth (argon2id hash stored, never the password)
edge add admin --port 8791 --path /admin/ --auth-user araea \
  --display-name "管理台" --unit admin.service

edge list
edge remove notes
```

`edge add`:

- checks the name/path/port and reserved prefixes;
- writes `routes/<priority>-<name>.caddy` and
  `services.d/<priority>-<name>.json`;
- validates and reloads Caddy, rolling back the new files on failure;
- probes the service and refreshes the hub.

Defaults: priority 50, health path `/healthz`, `keepalive 55s`, and
`Host: 127.0.0.1:<port>` upstream. Use `--preserve-host` if the app needs the
public Host header, and `--no-health` to probe the TCP port instead. Put app-specific routes in
`routes/` only through `edge add`; the final 404 handler is `99-default.caddy`, so keep
custom priorities below 90.

## Local WMS relay

Server-local consumers must not hairpin through the public IP. `apps/15-wmslink-loopback.caddy`
listens on `http://127.0.0.1:9095` and forwards to the same `9090 → 9080` tunnel order as
the public 8443 relay. It keeps `Host: 127.0.0.1:9095` and sets
`X-Forwarded-Port: 9095`, so the WMS's `/login` redirect stays on the same origin for
clients that reject cross-origin redirects.

```sh
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9095/login   # 200
```

The public 8443 site is for browsers, phones and robots only. Yuantian's
`secret.toml` points its primary `origin_relay` here and keeps the public 8443
as a fallback; this removes ~22k internal TLS/NAT round trips per day from the
edge access log.

## Status

```sh
edge status          # one screen
edge status --json   # raw collector output
edge doctor          # validate + all service checks
edge cert            # TLS / cert expiry / Alt-Svc / h3 listener
edge check --write --strict   # systemd-style exit code (0 only when healthy)
```

The timer writes `/var/www/hub/status.json` every 30 s. It probes services in
parallel, keeps a 24-hour hourly availability ring, and restarts a unit after 3
consecutive liveness failures (5-minute cooldown). Health endpoints are used
for display; liveness endpoints are used for restart decisions, so a stale data
source does not restart a healthy process. `edge check --write` returns 0 when
the status file was written, even if a service is down: an outage is data, not
a collector failure. Use `--strict` when a script needs the old health exit
code.

`/` is public and contains no secrets: service names, paths, versions,
latency, availability, aggregate host resources (no hostname or kernel build),
certificate days and tunnel state. Set `EDGE_HOST_LABEL` if you want a different
label in the JSON. Detailed relay diagnostics stay on 8443 `/status?k=...`.

Schema 4 is additive over schema 3. It adds:

- `collector.duration_ms` / `collector.probes` — how long the 30-second sweep
  actually took, so a slow probe is visible rather than silent;
- `services[].state_since` / `state_age_s` — when the current state began,
  seeded from systemd's start time for unit-backed services;
- `services[].latency_buckets` / `latency_24h_ms` — hourly latency history in
  the same ring as availability (old two-field buckets are upgraded in place);
- `services[].latency_recent` — the last 24 probes (about 12 minutes), used for
  the row sparkline so the trend is useful immediately after a deploy;
- `tunnel.primary_detail` / `backup_detail` — guard port, peer, last receive,
  not-sent bytes, retransmit backoff and WAN counters;
- `tunnel.traffic.primary.rx_bps` / `tx_bps` — rates from adjacent samples
  (a reconnect resets the counters, so a reset becomes `null`, not a spike);
- `services[].latency_p95_ms` — p95 of the recent probe strip;
- `backup.last_result` / `last_exit` — last `edge-backup.service` result, so a
  failed nightly run is visible before the old archive crosses the 48-hour
  warning;
- `backup.count` / `last_at` / `last_age_s` / `timer_active` — backup freshness
  without exposing archive names;
- `caddy.cert_issuer`, `system.swap_pct`, `system.disk_inode_pct` and
  `services[].unit_started_at`.

The previous fields (`summary.availability_24h`, `summary.avg_latency_ms`,
`uptime_buckets`, `unit_active`, tunnel state) are unchanged. Stability and
latency history live in `/var/lib/edge/` (0600) and are included in backups.

## Hub design

The hub is intentionally a static shell: no framework, no web font, no extra
process, and no new dependency. It uses a small Material 3 Expressive token set
(tonal surfaces, shape scale, emphasized motion), Apple HIG-sized controls
(44 px icon buttons, 44 px touch filters and 78 px service rows), and WCAG 2.2
AA contrast/focus/reflow rules. `axe-core` runs clean at 1440, 768, 390 and
320 px.

- **Density without noise**: a five-cell overview, one table-like service list
  with a shared column header, and three compact infrastructure panels. The
  health ribbon sits directly above the service list and reserves its band
  while status is loading, then becomes a success, warning or danger line; it
  does not push the list when data arrives. The 24h strip is a 24-slot timeline
  with a visible track; the percentage is always text.
- **Information that answers the next question**: the status column shows how
  long the current state has lasted (`稳定 4 天`, `持续 13 分钟`), the latency
  cell adds a restrained recent-probe sparkline (with 24h buckets in the
  payload), and the overview's availability and
  latency notes name the worst/slowest service. Backup freshness, collector
  duration, certificate issuer, swap and inode use are visible without a
  separate diagnostics page.
- **Keyboard**: `/` focuses search, `r` refreshes, `Esc` clears. Filter chips
  are real toggle buttons with live counts. Service rows are one link each;
  private and API-only services are labelled rather than silently disabled. A
  visible clear button appears in the search field while typing.
- **Resilience**: the last successful `status.json` is cached in
  `localStorage` and painted before the network returns; stale, failed and
  offline states are distinct. Skeleton rows reserve the list geometry so the
  first load does not jump. New schema fields are optional, so an old cached
  payload still renders.
- **First paint**: the saved theme is applied by a tiny inline script in
  `<head>` before CSS (`script-src` hash, verified by the installer); the rest
  of `app.js` is deferred. No layout-shifting font or image is loaded; the
  health band, overview foot and live chip keep their geometry when their text
  changes, so data arrival does not move the page. The remaining live
  cold-load shift comes from the stylesheet arriving after the initial HTML;
  warm-cache visits are stable. The theme toggle uses a small circular View
  Transition from the button.
- **Caching**: `index.html` is revalidated, `styles.css`/`app.js` are served
  immutable under a content-hash `?v=`, and icon/manifest URLs are also
  content-hashed at install. `status.json` is `no-cache` with ETag
  revalidation. `code`/`pre`/numbers use tabular figures; there are no webfont
  downloads.
- **Accessibility**: the visible column header is `aria-hidden` because each
  row already carries a complete `aria-label`; focus is visible on every
  control; reduced-motion, reduced-transparency, increased-contrast,
  forced-colors and print styles are handled.
- **Server fit**: still served by the same Caddy process and the same 30-second
  `edge-status.timer`; the cache/CSP changes reduce bytes and handshakes without
  adding a daemon or a build step on the server.

## Icons and PWA

The site is installable as a standalone PWA. The shell ships:

- a 32 px PNG favicon plus an SVG favicon;
- a 180 px opaque `apple-touch-icon`;
- 192/512 `any` icons, 192/512 full-bleed `maskable` icons with a safe zone,
  and a 512 monochrome layer for Android 13 themed icons;
- a Safari `mask-icon` and a manifest with `id`, scope, two shortcuts and
  `launch_handler: navigate-existing`.

The installer computes one hash over the icon set and one over the generated
manifest, then injects them into `index.html` and the manifest. Old icon
content can never be pinned to a new release: the URL changes whenever the art
changes. The manifest itself is revalidated daily; the icon files are immutable.

**After an icon change:** Android/Chrome usually updates the WebAPK in the
background on a later launch. If it does not, uninstall and reinstall the app
from the browser menu. iOS keeps an existing Home Screen icon indefinitely;
remove the icon and add the page again to pick up the new `apple-touch-icon`.
A browser tab favicon refreshes on the next page load because the URL is
content-hashed.

## Backups

```sh
edge backup                 # create now
edge backup --list
edge backup --hint          # restore steps for the newest archive
```

Daily at 03:40 (±20 min, persistent). The archive contains:

- CHX state (`history.json`, `model-ledger.ndjson`, `shift-history.json`,
  `specs.json`);
- a **consistent** SQLite copy of yuantian (SQLite `backup()` API, not a raw
  copy of a live WAL);
- `/etc/caddy` config and `edge.env`, `/etc/edge`, app unit files;
- yuantian/wmsout secrets and SSH relay config;
- `/var/lib/edge` (uptime, stability, restart state);
- WMS relay status snapshots and the tunnel guard.

PDF caches and release artifacts are excluded. Archives are `0600` under
`/var/backups/edge` (0700), 30-day retention. To restore, stop the apps, unpack
to a temp dir, copy the SQLite file with the original owner/mode, remove stale
`-wal`/`-shm`, then start the apps and reload Caddy. `edge backup --hint` prints
the exact commands.

## Security model

- App backends bind loopback only: CHX 8787, yuantian 8788, wmsout 9081.
- Caddy is the only public listener: 443 (both sites), 8443 (relay), plus SSH
  on 22/80/2222/22022 for the relay's restricted tunnel user. Caddy itself runs
  with `ProtectSystem=strict`, no new privileges, a bounded capability set and
  write access only to `/var/lib/caddy`.
- The public edge blocks `/healthz`, `/api/health`, `/api/access`, `/api/refresh`
  and `/api/version` with 404.
- `/etc/caddy/edge.env` is 0600; the Caddyfile is safe to read.
- Caddy redacts cookies/Authorization in logs; `?k=` is deleted from the URI
  field. The 8443 site has its own filtered access log. journald is capped at
  500 MB / 30 days.
- A browser carrying `?k=` gets the `Secure; HttpOnly; SameSite=Lax` cookie and
  a 303 to the cleaned URL. An API client calling `GET /?k=` gets the same
  cookie plus `{"ok":true}`; any other `?k=` request is proxied and also gets
  the cookie. `wmsk` is always added with `+Set-Cookie`, so `SESSION-GLES`
  survives.
- Baseline HSTS, nosniff, frame-deny, referrer, Permissions-Policy and COOP are
  defaulted with `?`, so app-specific stricter values win.

### SSH

`bot` runs key-only root login; password and keyboard-interactive auth are off,
X11/agent forwarding and tun devices are disabled, and the restricted relay keys
keep their `permitlisten`/`permitopen` constraints. The baseline lives in
`deploy/sshd/00-edge-hardening.conf`; it is applied on this host and included in
backups. SSH listens on 22/80/2222/22022 intentionally: port 80 is the relay
fallback for networks that only allow web ports. Keep those ports in the
security group only if the relay needs them.

## HTTP/3

`servers { protocols h1 h2 h3 }` is enabled. Caddy listens on UDP 443/8443, and
sends `Alt-Svc`. For clients outside the host, add an Aliyun security-group rule:
**inbound UDP 443 (and UDP 8443 if you use QUIC on the relay)**. Browsers fall
back to h2 automatically if UDP is blocked; `edge cert` shows whether Alt-Svc is
present and whether the listener exists.

## Troubleshooting

```sh
systemctl status caddy edge-status.timer edge-backup.timer
journalctl -u caddy -n 80 --no-pager
journalctl -u edge-status -n 40 --no-pager
edge doctor
edge logs -n 80
```

- **Caddy won't reload**: run `caddy validate --config /etc/caddy/Caddyfile
  --adapter caddyfile` with `/etc/caddy/edge.env` sourced. The installer already
  does this and restores the previous config on failure.
- **Hub shows stale**: check `systemctl status edge-status.timer` and
  `/var/www/hub/status.json`; the page flags a status file older than 90 s.
- **Old icon on the phone**: the tab favicon should refresh on reload. For an
  installed app, Android may need a reinstall if the launcher kept the old
  WebAPK; iOS requires removing and re-adding the Home Screen icon. Verify the
  served manifest at `/manifest.webmanifest` contains the new content hash.
- **8443 returns 404**: expected without a token/cookie. Check
  `/status?k=$WMSLINK_TOKEN`; if that also 404s, verify `WMSLINK_TOKEN` in
  `/etc/caddy/edge.env` matches the URL and that yuantian/wmsout still use it.
- **App says “公网 WMS 鉴权失败” but /status works**: check the API exchange
  directly:

  ```sh
  TOKEN=$(sed -n 's/^WMSLINK_TOKEN=//p' /etc/caddy/edge.env)
  curl -sk --resolve 120.26.241.127:8443:127.0.0.1 -D- -o /dev/null \
    -H 'Accept: application/json, text/plain, */*' \
    -H 'X-Requested-With: XMLHttpRequest' \
    "https://120.26.241.127:8443/?k=$TOKEN" | grep -i '^set-cookie:'
  ```

  It must print both `wmsk=…` and (when the WMS is up) `SESSION-GLES=…`. Only
  `SESSION-GLES` means the local auth handler is missing; none means the token
  is wrong.
- **Tunnel offline**: `systemctl status wmslink-tunnel-guard.timer`; the Caddy
  site intentionally serves the offline page instead of a bare 502.

## License

MIT
