# Hub

## Design

The hub is intentionally a static shell: no framework, no web font, no extra process, and no new
dependency. It uses a small Material 3 Expressive token set (tonal surfaces, shape scale,
emphasized motion), Apple HIG-sized controls (44 px icon buttons, 44 px touch filters and 78 px
service rows), and WCAG 2.2 AA contrast/focus/reflow rules. `axe-core` runs clean at 1440, 768, 390
and 320 px.

- **Density without noise**: a five-cell overview, one table-like service list with a shared column
  header, and three compact infrastructure panels. The health ribbon sits directly above the
  service list and reserves its band while status is loading, then becomes a success, warning or
  danger line; it does not push the list when data arrives. When a service needs attention, the
  ribbon offers a locate action that clears filters, focuses and scrolls to that row. The 24h
  strip is a 24-slot timeline with a visible track; the percentage is always text.
- **Information that answers the next question**: the status column shows how long the current
  state has lasted (`稳定 4 天`, `持续 13 分钟`), the latency cell adds a restrained recent-probe
  sparkline (with 24h buckets in the payload), and the overview's availability and latency notes
  name the worst/slowest service. Backup freshness, collector duration, certificate issuer, swap
  and inode use are visible without a separate diagnostics page.
- **Keyboard**: `Ctrl/⌘ K` focuses search, `Alt+R` refreshes, `Esc` clears. Enter opens the only
  remaining result. Filter chips are real toggle buttons with live counts. Service rows are one
  link each; private and API-only services are labelled rather than silently disabled. A visible
  clear button appears in the search field while typing.
- **Resilience**: the last successful `status.json` is cached in `localStorage` and painted before
  the network returns; stale, failed and offline states are distinct. Skeleton rows reserve the list
  geometry so the first load does not jump. New schema fields are optional, so an old cached payload
  still renders. Unchanged ETag/304 responses only refresh the overview and timestamps, so a
  poll never rebuilds the service rows under the user's focus.
- **First paint**: the saved theme is applied by a tiny inline script in `<head>` before CSS
  (`script-src` hash, verified by the installer); the rest of `app.js` is deferred. No
  layout-shifting font or image is loaded; the health band, overview foot and live chip keep their
  geometry when text changes. The theme toggle uses a small circular View Transition.
- **Caching**: `index.html` is revalidated, `styles.css`/`app.js` are served immutable under a
  content-hash `?v=`, and icon/manifest URLs are content-hashed at install. `status.json` is
  `no-cache` with ETag revalidation. `code`/`pre`/numbers use tabular figures; there are no webfont
  downloads.
- **Accessibility**: the visible column header is `aria-hidden` because each row already carries a
  complete `aria-label`; focus is visible on every control; reduced-motion, reduced-transparency,
  increased-contrast, forced-colors and print styles are handled.
- **Server fit**: still served by the same Caddy process and the same 30-second
  `edge-status.timer`; the cache/CSP changes reduce bytes and handshakes without adding a daemon or
  a build step on the server.

## Public data

`/` is public and contains no secrets: service names, paths, versions, latency, availability,
aggregate host resources (no hostname or kernel build), certificate days and tunnel state. Set
`EDGE_HOST_LABEL` if you want a different label in the JSON. Detailed relay diagnostics stay on
8443 `/status?k=...`.

## Status schema

Schema 4 is additive over schema 3:

- `collector.duration_ms` / `collector.probes` — how long the 30-second sweep actually took.
- `services[].state_since` / `state_age_s` — when the current state began, seeded from systemd's
  start time for unit-backed services.
- `services[].latency_buckets` / `latency_24h_ms` — hourly latency history in the same ring as
  availability (old two-field buckets are upgraded in place).
- `services[].latency_recent` — the last 24 probes (about 12 minutes), used for the row sparkline.
- `tunnel.primary_detail` / `backup_detail` — guard port, peer, last receive, not-sent bytes,
  retransmit backoff and WAN counters.
- `tunnel.traffic.primary.rx_bps` / `tx_bps` — rates from adjacent samples (a reconnect resets the
  counters, so a reset becomes `null`, not a spike).
- `services[].latency_p95_ms` — p95 of the recent probe strip.
- `backup.last_result` / `last_exit` — last `edge-backup.service` result.
- `backup.count` / `last_at` / `last_age_s` / `timer_active` — backup freshness without exposing
  archive names.
- `caddy.cert_issuer`, `system.swap_pct`, `system.disk_inode_pct` and `services[].unit_started_at`.

The previous fields (`summary.availability_24h`, `summary.avg_latency_ms`, `uptime_buckets`,
`unit_active`, tunnel state) are unchanged. Stability and latency history live in `/var/lib/edge/`
(0600) and are included in backups.

## Icons and PWA

The site is installable as a standalone PWA. The shell ships:

- a 32 px PNG favicon plus an SVG favicon;
- a 180 px opaque `apple-touch-icon`;
- 192/512 `any` icons, 192/512 full-bleed `maskable` icons with a safe zone, and a 512 monochrome
  layer for Android 13 themed icons;
- a Safari `mask-icon` and a manifest with `id`, scope, two shortcuts and
  `launch_handler: navigate-existing`.

The installer computes one hash over the icon set and one over the generated manifest, then injects
them into `index.html` and the manifest. Old icon content can never be pinned to a new release.

**After an icon change:** Android/Chrome usually updates the WebAPK in the background on a later
launch. If it does not, uninstall and reinstall the app from the browser menu. iOS keeps an existing
Home Screen icon indefinitely; remove the icon and add the page again to pick up the new
`apple-touch-icon`. A browser tab favicon refreshes on the next page load.
