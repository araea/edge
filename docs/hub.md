# Hub

## Design — v3 "Porcelain & Abyss"

The service directory is a single static document produced by the collector itself; there is still
no framework, no web font, no extra daemon and no runtime dependency. v3 merges the strongest parts
of the 2026–2027 design systems that fit an operations console:

| Reference | What the hub takes from it |
| --- | --- |
| shadcn/ui v4 | OKLCH semantic token contract, radius scale, `data-tone` / `data-state` conventions, "own the source" |
| Material 3 Expressive | Tonal hero surface, spring motion token (`linear()`), emphasized display type, pill segmented filter, state-coloured pulse ring |
| Apple HIG / Liquid Glass | Clarity-first hierarchy, Liquid Glass confined to the functional sticky header (never the content layer), 44 px-friendly controls, Reduce Transparency / Motion / Contrast paths |
| Carbon / Spectrum | Tabular figures, data-dense telemetry rail, 24-slot signal strip, sparkline, SVG ring dial, status never conveyed by colour alone |
| GOV.UK / React Aria / Base UI | Plain-language verdict, visible focus, live-region announcements, real toggle buttons, keyboard shortcuts |
| Vercel / Geist restraint | Quiet chrome, mono micro-labels, generous negative space |

The page answers three questions top to bottom:

1. **Is everything okay?** — a 74 px title, a coloured verdict line (`全部在线` / `N 项降级` /
   `N 项离线`), and a five-arc SVG pulse ring showing one arc per service with `5/5` in the centre.
2. **What does the telemetry say?** — a five-cell rail (24h availability, mean latency, primary
   tunnel, certificate, latest backup) with tone-coloured values, followed by the update /
   collect / sweep-duration / cadence micro row.
3. **Where do I go and what is beneath it?** — the service table (icon tile, name + path chip +
   description, status pill + stability note, latency + sparkline, 24h uptime + 24-slot strip,
   version, entry action) and three instrument panels (system meters, link rows, certificate dial).

A warning ribbon appears **only** when there is a warning, with a locate action that clears filters
and focuses the offending service; a healthy system does not spend a row saying "all good" twice.
The service table collapses from six columns to four below 900 px and to a two-line card row below
760 px; the smallest supported width is 320 px.

- **Themes**: daylight porcelain (cool mineral paper) and abyss (deep petrol ink) share one OKLCH
  token set. The theme is applied by a 374-byte inline boot script before first paint; the toggle
  uses a circular View Transition with a plain fallback.
- **Motion**: transform-only entrance, live-dot ping, meter/dial transitions and spring panel
  hover; everything collapses to instant under `prefers-reduced-motion`.
- **元旦节日层（自动）**: the view model carries a `holiday` flag that is active from Dec 27 to
  Jan 6 (UTC+8). While active, `body[data-holiday="newyear"]` reveals a restrained New Year
  layer: a fine-line gold firework burst with six twinkling four-point stars around the pulse ring
  (desktop only; hidden ≤ 900 px), a champagne-gold `✦ 2027 元旦` eyebrow badge, a
  `✦ 2027 · 新年快乐` footer greeting, and a faint warm-gold aurora in the bottom-left background.
  It changes no functional region or layout, respects reduced motion, is hidden in print, and
  sleeps automatically off-season with no deploy.
- **Typography**: system font stack with CJK fallbacks, tabular numerals, monospace micro labels,
  and a display scale that stays legible from 320 px to 1440 px.
- **Icons and data graphics are inline SVG** (sprite + geometry presentation attributes), so no
  inline `style` attributes are needed anywhere; charts are `aria-hidden` or labelled `role="img"`.
  The refresh glyph is the official Lucide `rotate-cw` path (MIT) with its source comment kept in
  the shell; rows without a latency probe keep an invisible sparkline slot so every column stays
  aligned at all widths, and on compact two-line rows the "—" is centred under the service icon
  above it.

## Architecture — server-rendered single file

v3 removes client-side rendering from the critical path entirely. The pieces:

| File | Role |
| --- | --- |
| `hub-src/index.html` | Readable shell template with `{{path.to.value}}` tokens and `<!--@list-->` SSR markers |
| `hub-src/styles.css` | Design-system tokens and layout (minified and inlined into the shell) |
| `hub-src/app.js` | Tiny client runtime for incremental patching and interactions |
| `hub-src/manifest.webmanifest` | Manifest template (`__ICON_HASH__` injected at build) |
| `hub-src/*.svg` | Five icon masters (see below) |
| `lib/edge/view.py` | Builds the schema-5 display view model from the collector document |
| `lib/edge/render.py` | Fills the shell from a view model (`render_shell`, `write_page`, CLI `--demo` / `--vm`) |
| `lib/edge/demo.py` | Deterministic demo snapshot used to render the checked-in `hub/index.html` |
| `hub/shell.html` | Built single-file template (inline CSS + boot script + client runtime, hashed icons & manifest, SSR markers) — **not public** |
| `hub/index.html` | Built demo page; on the server the collector atomically replaces it every 30 s |
| `hub/status.json` | Schema-5 view model, atomically replaced every 30 s |

Pipeline:

1. `npm run icons` renders and validates the raster icon set from the SVG masters.
2. `npm run build` minifies CSS and JS with esbuild, inlines them with a 374-byte theme boot script
   into `hub/shell.html`, hashes the icon set, emits `hub/manifest.webmanifest`, computes the CSP
   `sha256` hashes for the inline `<style>` and both `<script>` blocks and writes the CSP line in
   `routes/10-hub.caddy` (generated, never hand-edited), then renders `hub/index.html` from the demo
   snapshot so build output is deterministic and exercises every state.
3. Every 30 s `edge check --write --restart` (systemd timer) collects raw status, calls
   `view.build_view()` and writes `status.json`, then `render.write_page()` replaces
   `/var/www/hub/index.html` atomically from `/var/www/hub/shell.html` and the same view model.
   The first byte of the document already carries live status: **no client fetch, no hydration, no
   skeleton, no layout shift**, and the page is fully readable with JavaScript disabled.
4. `edge render` re-renders `index.html` from the stored view model; `deploy/install.sh` runs it
   right after copying the hub so production never serves the demo snapshot beyond a few milliseconds.
5. On the browser side the client runtime only patches fields from the *next* sweep (first poll
   15 s after load, paused when hidden, 15/30/60 s back-off on failure, resumes by data age on
   visibility). Unchanged text nodes are never written; a row-count or signature mismatch triggers
   a full reload. A `304 Not Modified` only refreshes the update timestamp.

Formatting, label text, tones, uptime-ring geometry and sparkline paths are computed once in
Python (`view.py`) and shared by both renderers. The browser never formats numbers or builds SVG.

### Client runtime

`hub-src/app.js` (13.8 KB minified / 5.5 KB gzip, single inline block):

- theme toggle + system-scheme following, View Transition reveal, cookie-free `localStorage` key;
- search (`/`, `Ctrl/⌘ K`, `Esc` clear, `Enter` opens the only remaining link) driven by the
  rendered DOM, so it works before any network round trip; filters are real `aria-pressed` toggle
  buttons with live counts; the `aria-live` announcer reports changes;
- refresh (`Alt+R` or button) and incremental patching, offline/error banners, stale-state detection
  after 90 s without a new sweep, and cleanup of the legacy root Service Worker.

### Caching and CSP

| Resource | Policy |
| --- | --- |
| `/`, `/index.html` | `no-cache` + ETag revalidation; regenerated every 30 s |
| `/status.json` | `no-cache` + ETag; polled with `?`-less conditional requests |
| `/manifest.webmanifest?v=<hash>` | `max-age=86400`, hash changes with the icon set |
| Icons (`?v=<icon_hash>`) | `public, max-age=31536000, immutable` |
| `/shell.html` | not exposed by the `@hub` path matcher |

The CSP is hash-pinned: `style-src 'self' 'sha256-…'`, `script-src 'self' 'sha256-…' 'sha256-…'`,
`style-src-attr 'none'`, `script-src-attr 'none'`, plus the existing `default-src 'self'` baseline.
`scripts/build-hub.mjs` writes the policy, `scripts/verify-hub-assets.mjs` and
`deploy/install.sh` recompute every hash from `hub/shell.html` and refuse to ship drift.

## Performance

Budgets enforced by `npm run verify`: `shell.html` ≤ 57 KB, `index.html` ≤ 72 KB,
gzip(`index.html`) ≤ 20 KB. Current build (3.1.0, seasonal layer included): shell 56.2 KB,
index 70.5 KB, gzip 19.7 KB, zstd 18.7 KB.

Lab medians (local headless Chromium, same synthetic status data; mobile = 390×844, CPU 4×,
100 ms RTT, 2 Mbps):

| Metric | 2.2.0 | 3.1.0 | Change |
| --- | ---: | ---: | --- |
| Critical requests before data is on screen | 4 (HTML, CSS, JS, status.json) | **1** (HTML) | −75% |
| Critical transfer (zstd) | 24.4 KB | **18.7 KB** | −23% |
| Page-data ready, desktop | 342 ms | **186 ms** | 1.8× faster |
| Page-data ready, mobile slow | 613 ms | **198 ms** | 3.1× faster |
| First Contentful Paint, desktop | 376 ms | **276 ms** | 1.4× faster |
| First Contentful Paint, mobile slow | 632 ms | **468 ms** | 1.35× faster |
| Cumulative Layout Shift | 0.000–0.050 | **0** | eliminated |
| DOM nodes | 578 | **497** | −14% |
| JS heap after load | 1193 KB | **932 KB** | −22% |
| JavaScript (min / gzip) | 31.3 / 10.8 KB | **13.8 / 5.5 KB** | −56% / −49% |
| CSS (min / gzip) | 33.5 / 7.4 KB | **29.1 / 7.0 KB** | −13% / −5% |
| Icon set on disk | 203 KB | **111 KB** | −45% |
| First paint without JavaScript | not possible | **complete live page** | — |

What changed structurally: the client no longer fetches `status.json`, parses a raw schema and
constructs ~120 DOM nodes on load — that work happens once per 30 s in Python (~1–2 ms) and the
result is the HTML itself. All chart geometry and display strings are pre-computed; the remaining
script only patches diffs.

## Accessibility

- **axe-core 4.10.2** (WCAG 2.0 / 2.1 / 2.2 A + AA): **0 violations** on the live page in dark,
  light and 390 px mobile layouts, and on the warning/outage states. The decorative gradient
  pseudo-layers appear as `incomplete` (axe cannot resolve translucent gradient backgrounds); a
  flat-background replay that lets axe resolve every computed colour also reports 0 violations
  (only the short `·` separators remain "too short to determine", which is expected).
- Contrast: all text pairs use the OKLCH token scale and pass 4.5:1 (normal) / 3:1 (large); the
  light success colour was darkened to `oklch(.465 .125 158)` so the header live chip passes.
- Keyboard: `/` or `Ctrl/⌘ K` focuses search, `Alt+R` refreshes, `Esc` clears, `Enter` opens the
  single remaining result; filter buttons expose `aria-pressed`; the locate action moves focus to
  the offending row; a skip link precedes the header; every icon-only button has `aria-label` and
  `title`.
- Screen readers: status changes are announced via live regions; the pulse ring, strips, sparks and
  meter tracks expose `aria-hidden` or `role="img"` with text labels; table rows carry a complete
  `aria-label`; the health ribbon uses `role="status"`.
- Preferences: `prefers-reduced-motion`, `prefers-reduced-transparency`, `prefers-contrast: more`,
  `forced-colors`, and `print` are all handled.

## Status schema 5

`/status.json` is a display-ready view model (also consumed by `edge render` and the client patch):

- `v` (5), `at` (epoch seconds), `sig` (service structure signature), `doc_title`, `clock`;
- `holiday { active, attr, label, greeting, year }` — seasonal layer (Dec 27 – Jan 6, UTC+8);
  `attr` is a renderer-only structural attribute (` data-holiday="newyear"` or empty);
- `edge { version, host }`;
- `overall { state, label, tone, icon, up, total, meta, updated, generated, collector, tones[] }`;
- `stats[5] { key, label, value, note, tone, title }` — `availability`, `latency`, `tunnel`, `cert`,
  `backup`;
- `counts { all, up, attention, down }`;
- `warnings { tone, title, icon, items[], count, locate, locate_label }`;
- `services[] { id, name, desc, path, url, status, status_text, tone, state_note, state_note_tone,
  note_title, latency_text, latency_title, spark, uptime_text, uptime_title, buckets, version_text,
  version_title, action, aria_label, icon, kind, is_static, current, detail }`;
- `system { host, meters[3] { key, label, value, note, pct, tone, aria }, foot, foot_title }`;
- `link { state, state_text, rows[6] { key, label, value, tone, title }, foot, foot_title }`;
- `security { state, state_text, cert { value, note, pct, tone, aria }, rows[4], foot, foot_title }`.

Collector history stays private in `/var/lib/edge/` (uptime rings, stability, restart, tunnel-rate,
Caddy version cache). `edge check --json` / `edge status --json` still print the raw collector
document; `edge list` reads the stored view model and falls back to a live sweep.

## Icons and PWA

The site is installable as a standalone PWA. Since 3.1.0 the logo is the **Aurora Starlight A**:
a deep night tile (ink-blue gradient, mint aurora top-left, violet aurora top-right, a faint warm
glow at the bottom, 1 px specular rim) carrying a mint → ice-blue → lilac geometric A and a gold
four-point star as the signal node. All masters live in `hub-src/`:

| Master | Purpose |
| --- | --- |
| `icon.svg` | 512 px full-bleed night tile + gradient A + gold star (mark scaled 0.78 for breathing room; header renders it at 28 px). |
| `favicon.svg` | 32-unit grid re-draw with a slightly bolder A and a larger star so 16 px browser tabs stay crisp. |
| `icon-maskable.svg` | Full-bleed tile and auroras; the mark block is wrapped in `<!--mark:start-->…<!--mark:end-->` and scaled 0.66 so installed adaptive icons show a comfortably padded glyph (~74 % of the visible radius). `generate-icons.py` renders the same master with that block removed and diffs it against the full render, asserting every mark pixel lies inside the 40 % safe-zone circle (measured max radius 32.1 % ≤ 40 %; negative controls at 0.95 / 1.0 fail as expected). |
| `icon-monochrome.svg` | White A + four-point star silhouette on transparency (same 0.66 scaling) for Android 13+ themed icons. |
| `mask-icon.svg` | Safari pinned-tab silhouette. |

`npm run icons` renders and validates the derivatives in `hub/`:

- `favicon-32.png` (RGB), `favicon.ico` (16 + 32 + 48 frames), `apple-touch-icon.png` 180 (opaque),
  `icon-192.png` / `icon-512.png` (full-bleed, opaque RGB palette PNG), `icon-192-maskable.png` /
  `icon-512-maskable.png` (opaque, safe-zone asserted), `icon-monochrome.png` 512 (RGBA silhouette).
  Opaque icons are flattened (fully-opaque alpha asserted) and quantized to a 256-colour palette
  — no alpha channel, so launchers can never show white corners or transparency artifacts.
- The shell links `favicon.ico` (`sizes=any`), `favicon.svg`, `favicon-32.png`,
  `apple-touch-icon.png`, `mask-icon.svg` (`color="#7cd8f5"`) and the manifest, all with `?v=<hash>`.
- `manifest.webmanifest`: relative `id` / `start_url` / `scope` (`./`), `display: standalone` with
  `minimal-ui` / `browser` fallback, `background_color` and `theme_color` `#081120` (the night tile
  base, so splash and task switcher match the logo), separate `any` (192/512), `maskable`
  (192/512) and `monochrome` (512) icons, shortcuts to CHX and 远天,
  `launch_handler: navigate-existing`.
- Hash chain: icons → `icon_hash` → manifest URLs and shell links → `manifest_hash` → shell; the
  installer and `npm run verify` recompute both hashes and reject stale or partial sets.
- Icon set on disk: 111 KB (203 KB in 2.2.0).

**After an icon change:** the manifest and icon URLs carry fresh content hashes, so browser caches
and the WebAPK refresh on the next launch. Android may update a Home Screen WebAPK in the
background — if the launcher keeps the old icon, remove and reinstall the app. iOS keeps an existing
Home Screen icon until it is removed and re-added. A browser tab favicon refreshes on the next page
load. `icon-180.png` (≤ 2.2.0) is gone; `apple-touch-icon.png` is the single 180 px asset.

## Public data

`/` and `/status.json` are public and contain no secrets: service names, paths, versions, latency,
availability, aggregate host resources (no hostname or kernel build), certificate days and tunnel
state/throughput. Detailed relay diagnostics stay on 8443 `/status?k=...`. Set `EDGE_HOST_LABEL` to
change the public host label.
