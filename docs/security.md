# Security

- App backends bind loopback only: CHX 8787, yuantian 8788, wmsout 9081.
- Caddy is the only public listener: 443 (both sites), 8443 (relay), plus SSH on 22/80/2222/22022
  for the relay's restricted tunnel user. Caddy runs with `ProtectSystem=strict`, no new privileges,
  a bounded capability set and write access only to `/var/lib/caddy`.
- The public edge blocks `/healthz`, `/api/health`, `/api/access`, `/api/refresh` and
  `/api/version` with 404.
- `/etc/caddy/edge.env` is 0600; the Caddyfile is safe to read.
- Caddy redacts cookies/Authorization in logs; `?k=` is deleted from the URI field. The 8443 site
  has its own filtered access log. journald is capped at 500 MB / 30 days.
- A browser carrying `?k=` gets the `Secure; HttpOnly; SameSite=Lax` cookie and a 303 to the
  cleaned URL. An API client calling `GET /?k=` gets the same cookie plus `{"ok":true}`; any other
  `?k=` request is proxied and also gets the cookie. `wmsk` is always added with `+Set-Cookie`, so
  `SESSION-GLES` survives.
- Baseline HSTS, nosniff, frame-deny, referrer, Permissions-Policy and COOP are defaulted with `?`,
  so app-specific stricter values win.
- The hub CSP hash-pins the one inline `<style>` and both inline `<script>` blocks
  (`style-src 'self' 'sha256-…'`, `script-src 'self' 'sha256-…' 'sha256-…'`) and sets both
  `style-src-attr 'none'` and `script-src-attr 'none'` — the page uses no inline style attributes.
  `scripts/build-hub.mjs` generates the policy in `routes/10-hub.caddy`; `npm run verify` and
  `deploy/install.sh` recompute every hash from `hub/shell.html` and refuse drift. `/shell.html` is
  excluded from the public path matcher.

## SSH

`bot` runs key-only root login; password and keyboard-interactive auth are off, X11/agent forwarding
and tun devices are disabled, and the restricted relay keys keep their `permitlisten`/`permitopen`
constraints. The baseline lives in `deploy/sshd/00-edge-hardening.conf`; it is applied on this host
and included in backups. SSH listens on 22/80/2222/22022 intentionally: port 80 is the relay
fallback for networks that only allow web ports. Keep those ports in the security group only if the
relay needs them.
