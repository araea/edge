# Operations

## Install / update

Prerequisites on the server: Debian 13, Caddy 2.11+, `curl`, `openssl`, `zstd`, Python 3.11+,
`systemd`. The SSH alias `bot` is used by the uploader.

```sh
# from a checkout, with a clean committed tree
sh deploy/update.sh bot HEAD
```

The uploader:

1. `git archive`s only committed files to `/opt/edge/releases/<sha>`.
2. Backs up the current Caddyfile/routes/apps/drop-in to `/var/backups/edge/config-<stamp>`
   (the installer keeps the latest 12).
3. Verifies the single-file hub contract: inline `<style>` and `<script>` CSP hashes against
   `routes/10-hub.caddy`, SSR markers/tokens, icon hash chain (SVG masters → opaque PNG/ICO →
   manifest → shell), relative manifest URLs and purposes, and the `@hub` allow-list (which must
   not expose `shell.html`); then validates the staged Caddyfile before touching production.
4. Installs the hub (`shell.html`, rendered `index.html`, hashed icons, manifest; `status.json`
   survives), immediately re-renders `index.html` from the stored view model via `edge render`,
   installs the CLI, timers and drop-in, and reloads Caddy.
5. Checks `/`, the manifest, the icon entry points (`apple-touch-icon.png`, `favicon-32.png`,
   `favicon.svg`, `favicon.ico`, `icon.svg`), `/chx/`, `/yuantian/livez` and the 8443 site; rolls
   Caddy back on failure.

## First install and the relay token

`/etc/caddy/edge.env` is created from the existing Caddyfile token if present, otherwise a random
token is generated. It is never committed. The same token is used by yuantian and wmsout, so
rotating it requires updating all three:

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

`edge add` writes the route and registry entry, validates and reloads Caddy, rolls back on failure,
then probes the service and refreshes the hub. Use `--preserve-host` if the app needs the public
Host header, and `--no-health` to probe the TCP port instead. Keep priorities below 90;
`99-default.caddy` is the final 404 handler.

## Status

```sh
edge status          # one screen
edge status --json   # raw collector output
edge list            # services from the stored view model
edge render          # re-render /var/www/hub/index.html from the stored view model
edge doctor          # validate + all service checks
edge cert            # TLS / cert expiry / Alt-Svc / h3 listener
edge check --write --strict   # systemd-style exit code (0 only when healthy)
```

The timer runs `edge check --write --restart` every 30 s. It probes services in parallel, keeps a
24-hour hourly availability ring, and restarts a unit after 3 consecutive liveness failures
(5-minute cooldown). Health endpoints are used for display; liveness endpoints are used for restart
decisions, so a stale data source does not restart a healthy process. `edge check --write` writes
`/var/www/hub/status.json` (schema-5 display view model) and then atomically re-renders
`/var/www/hub/index.html` from `/var/www/hub/shell.html`, so the page arrives with live data and no
client fetch. It returns 0 when the status file was written, even if a service is down: an outage
is data, not a collector failure. Use `--strict` when a script needs the old health exit code.

## Backups

```sh
edge backup                 # create now
edge backup --list
edge backup --hint          # restore steps for the newest archive
```

Daily at 03:40 (±20 min, persistent). The archive contains:

- CHX state (`history.json`, `model-ledger.ndjson`, `shift-history.json`, `specs.json`);
- a **consistent** SQLite copy of yuantian (SQLite `backup()` API, not a raw copy of a live WAL);
- `/etc/caddy` config and `edge.env`, `/etc/edge`, app unit files;
- yuantian/wmsout secrets and SSH relay config;
- `/var/lib/edge` (uptime, stability, restart state);
- WMS relay status snapshots and the tunnel guard.

PDF caches and release artifacts are excluded. Archives are `0600` under `/var/backups/edge`
(0700), 30-day retention. To restore, stop the apps, unpack to a temp dir, copy the SQLite file with
the original owner/mode, remove stale `-wal`/`-shm`, then start the apps and reload Caddy.
`edge backup --hint` prints the exact commands.

## HTTP/3

`servers { protocols h1 h2 h3 }` is enabled. Caddy listens on UDP 443/8443 and sends `Alt-Svc`.
For clients outside the host, add an Aliyun security-group rule: **inbound UDP 443 (and UDP 8443
if you use QUIC on the relay)**. Browsers fall back to h2 automatically if UDP is blocked;
`edge cert` shows whether Alt-Svc is present and whether the listener exists.

## Troubleshooting

```sh
systemctl status caddy edge-status.timer edge-backup.timer
journalctl -u caddy -n 80 --no-pager
journalctl -u edge-status -n 40 --no-pager
edge doctor
edge logs -n 80
```

- **Caddy won't reload**: run `caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile`
  with `/etc/caddy/edge.env` sourced. The installer already does this and restores the previous
  config on failure.
- **Hub shows stale**: check `systemctl status edge-status.timer`,
  `/var/www/hub/status.json` and the timestamp of `/var/www/hub/index.html`. The page flags a data
  set older than 90 s. `edge render` re-renders from the stored view model without probing;
  `edge check --write` collects fresh data and re-renders.
- **Hub page shows the demo snapshot**: `/var/www/hub/index.html` was not re-rendered after an
  install (service always reads `3.0.0` and time `22:00:02`). Run `edge render`.
- **Old icon on the phone**: the tab favicon should refresh on reload. For an installed app,
  Android may need a reinstall if the launcher kept the old WebAPK; iOS requires removing and
  re-adding the Home Screen icon. Verify the served manifest contains the new content hash and
  that its icon URLs resolve under the manifest directory.
- **8443 returns 404**: expected without a token/cookie. Check `/status?k=$WMSLINK_TOKEN`; if that
  also 404s, verify `WMSLINK_TOKEN` in `/etc/caddy/edge.env` matches the URL and that
  yuantian/wmsout still use it.
- **App says “公网 WMS 鉴权失败” but /status works**: check the API exchange directly.

  ```sh
  TOKEN=$(sed -n 's/^WMSLINK_TOKEN=//p' /etc/caddy/edge.env)
  curl -sk --resolve 120.26.241.127:8443:127.0.0.1 -D- -o /dev/null \
    -H 'Accept: application/json, text/plain, */*' \
    -H 'X-Requested-With: XMLHttpRequest' \
    "https://120.26.241.127:8443/?k=$TOKEN" | grep -i '^set-cookie:'
  ```

  It must print both `wmsk=…` and (when the WMS is up) `SESSION-GLES=…`. Only `SESSION-GLES` means
  the local auth handler is missing; none means the token is wrong.
- **Tunnel offline**: `systemctl status wmslink-tunnel-guard.timer`; the Caddy site intentionally
  serves the offline page instead of a bare 502.
