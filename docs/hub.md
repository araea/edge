# Hub

## Design

The hub is still an intentionally static shell: no framework, no web font, no extra process, and no
runtime dependency. v2.1 extends the **shadcn/ui v4 token contract** (OKLCH semantic
colours, `--radius` scale, `data-slot` / `data-state` conventions, paired light/dark tokens) in an
adaptive signal-surface layout: warm paper light mode, obsidian dark mode, 1240 px measure, 1 px
hairlines, tabular figures and 9–10 px mono micro labels. Readable sources live in `hub-src/`;
`npm run build` minifies them into `hub/` with esbuild + html-minifier-terser. The server still
serves plain static files. WCAG 2.2 AA contrast, focus, reflow and reduced-motion / transparency /
contrast / forced-colors handling are built in.

- **Monogram**: a petrol-to-obsidian signal tile with a mint geometric A and a single node. One 512 px SVG master is used for the header, browser favicon, Apple Touch icon and PWA derivatives. The maskable variant keeps the mark inside the adaptive-icon safe zone, while monochrome and Safari mask variants carry only the mark.
- **Density without noise**: a compact title + 5/5 score hero, one five-cell statistics strip with
  hairline separators, a slim health ribbon, one table-like service list with a shared column header
  and three understated infrastructure panels. 1440×1000 shows the complete overview and service
  table, while the full page is about 1293 px. The health ribbon becomes success / warning / danger
  in place, and its locate action
  clears filters, focuses and scrolls to the first service needing attention. The 24h strip is a
  24-slot timeline; the percentage is always text.
- **Information that answers the next question**: the status column shows how long the current
  state has lasted (`稳定 4 天`, `持续 13 分钟`), latency adds a restrained recent-probe sparkline,
  and the overview notes name the worst / slowest service. Backup freshness, collector duration,
  certificate issuer, swap and inode use are visible without a separate diagnostics page.
- **Keyboard**: `/` and `Ctrl/⌘ K` focus search, `Alt+R` refreshes, `Esc` clears, Enter opens the only
  remaining result. Filters are real toggle buttons with live counts; service rows are one link
  each; private and API-only services are labelled rather than silently disabled. A clear button
  appears in the search field while typing.
- **Resilience**: the last successful `status.json` is cached in `localStorage` and painted before
  the network returns; stale, failed and offline states are distinct. Skeleton rows reserve list
  geometry. Unchanged ETag/304 responses only refresh the overview and timestamps, so a poll never
  rebuilds rows under focus. A visible-page scheduler replaces the old repeating timer, and hidden
  pages stop both the clock and network refresh. Network errors back off to 30 and 60 seconds, then
  return to the normal 15-second cadence after recovery.
- **First paint**: the saved theme is applied by a tiny inline script in `<head>` before CSS
  (`script-src` hash verified by the installer); the deferred script touches each node only when a
  value changes. No layout-shifting font or image is loaded. Theme toggle uses a circular View
  Transition with graceful fallback.
- **Caching**: `index.html` is revalidated, `styles.css` / `app.js` are immutable under a
  content-hash `?v=`, icons / manifest are content-hashed at install, `status.json` is `no-cache`
  with ETag revalidation. No webfont downloads; `code` / `pre` / numbers use tabular figures.
- **Accessibility**: the visible column header is `aria-hidden` because each row carries a complete
  `aria-label`; focus is visible on every control; reduced-motion, reduced-transparency,
  increased-contrast, forced-colors and print styles are handled. Automated contrast audit passes
  with zero failures in both themes.
- **Measured** (local headless Chrome): compared with 2.0.1, the 2.1.0 shell reduced DCL from 115.6
  to 88.1 ms, FCP from 372 to 356 ms and CLS from 0.00210 to 0.00059. The asset budget remains
  below 18 KB HTML, 34 KB CSS and 32 KB JavaScript before transfer compression. Still served by
  the same Caddy process and 30-second `edge-status.timer`; no daemon or server-side build step was
  added.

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
- a Safari `mask-icon` and a manifest with relative `id`, `start_url`, scope, two shortcuts and
  `launch_handler: navigate-existing`.

All icon masters live in `hub-src/` and `npm run icons` renders the checked-in PNG derivatives with
`rsvg-convert` (ImageMagick `convert` is the fallback). The any and Apple Touch variants are
opaque, so transparent corners cannot turn white during RGB conversion. The maskable mark is
scaled to the 80% adaptive-icon safe zone. `npm run verify` checks the SVG/PNG set, manifest
purposes and relative icon URLs before a release.

The icon decision was replayed at 16, 32, 192 and 512 px, including an adaptive-mask preview.
The previous white-and-blue mark had the strongest large-size silhouette but exposed white
corners after RGB rasterization. A flat blue revision matched the page accent and lost separation
from other Araea tools at tab size. The adopted petrol-to-mint mark kept a clear A and signal node
at 16 px, retained contrast on dark launchers and gave the maskable safe-zone preview the most
stable silhouette.

The installer computes one hash over the icon set and one over the generated manifest, then injects
them into `index.html` and the manifest. Old icon content can never be pinned to a new release.

**After an icon change:** Android/Chrome usually updates the WebAPK in the background on a later
launch. If it does not, uninstall and reinstall the app from the browser menu. iOS keeps an existing
Home Screen icon indefinitely; remove the icon and add the page again to pick up the new
`apple-touch-icon`. A browser tab favicon refreshes on the next page load.
