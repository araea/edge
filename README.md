# Araea Edge

Static-first edge and operations layer for a single cloud server.

[Operations](docs/operations.md) · [Architecture](docs/architecture.md) · [Security](docs/security.md) · [Changelog](CHANGELOG.md)

<p align="center">
  <img src="docs/hub-dark.png" alt="Araea Edge service hub in dark mode" width="920">
</p>
<p align="center">
  <a href="docs/hub-light.png">Light theme</a> ·
  <a href="docs/hub-mobile.png">Mobile layout</a>
</p>

## What it does

- **Edge** — Caddy owns the public routes, TLS, HTTP/3, compression and security headers.
- **Hub** — a static service dashboard at `/`, with live health, latency, availability, host resources and PWA support. It contains no secrets.
- **Health** — 30-second probes, 24-hour history, stale-data detection and guarded service restarts.
- **Relay** — public WMS access on `8443`, plus a loopback relay on `9095` for server-local clients.
- **Backups** — consistent application and configuration archives with 30-day retention.

```text
:443    hub + application routes
:8443   WMS relay
:9095   local relay
```

## Install

Requires Debian 13, Caddy 2.11+, systemd and the SSH alias `bot`.

```sh
sh deploy/update.sh bot HEAD
```

The uploader validates the staged Caddy configuration and hub assets before installing. A failed
check leaves the current release in place.

## Daily commands

```sh
edge add notes --port 8790 --display-name "Notes" --icon globe --unit notes.service
edge status
edge doctor
edge backup
```

See [Operations](docs/operations.md) for route options, status checks, backups and troubleshooting.

## More

- [Hub](docs/hub.md) — dashboard behavior, status schema and PWA assets
- [Hub redesign](docs/hub-redesign.md) — design decisions and measured performance
- [Architecture](docs/architecture.md) — runtime paths and relay flow
- [Security](docs/security.md) — Caddy, cookies, SSH and logging
- [Changelog](CHANGELOG.md) — release history

## License

MIT
