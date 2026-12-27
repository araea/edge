# Araea Edge

TLS edge and operations layer for a small personal cloud on one Aliyun ECS: a single owner for
`/etc/caddy`, a static service hub, a 30-second health collector and daily consistent backups.
The hub is static; the collector is a systemd timer. No extra daemon and no build step on the server.

![Araea Edge service hub — dark](docs/hub-dark.png)

[Light theme](docs/hub-light.png) · [390 px mobile](docs/hub-mobile.png)

## What it does

- **One owner for the edge.** This repository owns `/etc/caddy`. Apps restart their own unit;
  adding a service is `edge add`. Route files are versioned and imported in lexical order.
- **Browser token exchange.** `?k=` plants the `wmsk` cookie and redirects to a clean URL;
  API clients get the cookie from a local response, so bootstrap works while the tunnel is down.
  The token lives in `/etc/caddy/edge.env` (0600), never in the Caddyfile.
- **Service hub at `/`.** Editorial instrument redesign on shadcn/ui v4 OKLCH tokens: live status,
  latency sparkline, 24h availability, tunnel state, certificate expiry, host resources, theme
  toggle and PWA in a compact 1160 px page. Public and secret-free.
- **Health collector.** Probes every 30 seconds, keeps an hourly ring, restarts a unit after three
  consecutive liveness failures, and distinguishes a stale data source from a dead process.
- **Backups.** Daily at 03:40: a consistent SQLite copy via `backup()`, config, secrets, unit files
  and edge state into a `tar.zst`, 30-day retention, with restore hints.
- **Transport.** HTTP/3 with h2 fallback, zstd/gzip, journald access logs with the relay token
  removed from every URI, and upstream keepalive below the apps' timeout.
- **Two relay paths.** A public 8443 site for browsers and robots, and a loopback `9095` site for
  server-local consumers so they do not hairpin through the public IP.

```
Internet
  :443  ── Caddy ── /             → static hub
                 ├─ /chx/*        → 127.0.0.1:8787
                 └─ /yuantian/*   → 127.0.0.1:8788
  :8443 ── Caddy ── wmsk / ?k=    → SSH tunnel (9090 primary, 9080 backup)
                 └─ /out/*        → 127.0.0.1:9081
```

## Install

Server: Debian 13, Caddy 2.11+, `curl`, `openssl`, `zstd`, Python 3.11+, systemd. The uploader
uses the SSH alias `bot`.

```sh
sh deploy/update.sh bot HEAD
```

The uploader archives only committed files, snapshots the current config, verifies the hub's CSP
hash, manifest, icons, PNG signatures and route coverage, validates the staged Caddyfile, then
installs and reloads. A failed check rolls Caddy back.

## Commands

```sh
edge add notes --port 8790 --display-name "Notes" --icon globe --unit notes.service
edge add admin --port 8791 --path /admin/ --auth-user araea --display-name "管理台"
edge list
edge status            # one screen
edge doctor            # validate + all service checks
edge cert              # TLS / expiry / Alt-Svc / h3 listener
edge backup            # create now; --list, --hint
```

Defaults: priority 50, health path `/healthz`, `keepalive 55s`, upstream `Host: 127.0.0.1:<port>`.
Add `--preserve-host` if the app needs the public Host header; `--no-health` probes the TCP port.
Keep custom priorities below 90 — `99-default.caddy` is the final 404 handler.

## Docs

| Document | Contents |
| --- | --- |
| [Operations](docs/operations.md) | Install/update, add a service, status, backups, HTTP/3, troubleshooting |
| [Architecture](docs/architecture.md) | Layout, runtime paths, routing, local relay, design notes |
| [Hub](docs/hub.md) | Hub design, status schema, icons, PWA, caching |
| [Hub redesign](docs/hub-redesign.md) | Design-system selection, visual alternatives and measured performance |
| [Security](docs/security.md) | Security model, SSH, token rotation, logging |
| [Changelog](CHANGELOG.md) | Version history |

## License

MIT
