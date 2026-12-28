#!/bin/sh
# Install the versioned edge release that contains this script.
#
# Run from /opt/edge/releases/<sha> on the server (deploy/update.sh does this).
# It owns /etc/caddy: the Caddyfile, routes/, apps/, hub/, the edge CLI, the
# status/backup timers and the Caddy systemd drop-in.
set -eu

self=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
case "$self" in
	/opt/edge/releases/*) ;;
	*) echo "install.sh 必须在 /opt/edge/releases/<sha> 下运行" >&2; exit 1 ;;
esac

CADDY_CONF=${CADDY_CONF:-/etc/caddy/Caddyfile}
EDGE_ENV=${EDGE_ENV:-/etc/caddy/edge.env}
PUBLIC_IP=${EDGE_PUBLIC_IP:-}
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP=/var/backups/edge/config-$STAMP
CADDY_BIN=${CADDY_BIN:-/usr/local/bin/caddy}
[ -x "$CADDY_BIN" ] || CADDY_BIN=$(command -v caddy || true)
[ -n "$CADDY_BIN" ] || { echo "找不到 caddy" >&2; exit 1; }

say() { printf '%s\n' "$*"; }
die() { echo "edge install: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "需要 root"

# The hub boot script is inline in <head>. Its CSP hash and the asset
# placeholders are part of the release contract; catch drift before staging.
python3 - "$self" <<'PY'
import base64
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

root = Path(sys.argv[1])
hub = root / "hub"
html = (hub / "index.html").read_text(encoding="utf-8")
route = (root / "routes/10-hub.caddy").read_text(encoding="utf-8")
manifest_text = (hub / "manifest.webmanifest").read_text(encoding="utf-8")

ICONS = [
    "icon.svg", "favicon-32.png", "apple-touch-icon.png", "mask-icon.svg",
    "icon-180.png", "icon-192.png", "icon-512.png",
    "icon-192-maskable.png", "icon-512-maskable.png", "icon-monochrome.png",
]

scripts = [body for body in re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", html, re.S) if body.strip()]
if not scripts:
    raise SystemExit("hub: index.html has no inline boot script")
for body in scripts:
    digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii")
    if f"sha256-{digest}" not in route:
        raise SystemExit(f"hub: CSP hash drift; add sha256-{digest} to routes/10-hub.caddy")

for placeholder in ("__CSS_HASH__", "__JS_HASH__", "__ICON_HASH__", "__MANIFEST_HASH__"):
    if placeholder not in html:
        raise SystemExit(f"hub: missing {placeholder} placeholder")
if "__ICON_HASH__" not in manifest_text:
    raise SystemExit("hub: manifest is missing the __ICON_HASH__ placeholder")

for name in ICONS:
    path = hub / name
    if not path.is_file() or path.stat().st_size == 0:
        raise SystemExit(f"hub: missing icon asset {name}")
    if name.endswith(".png") and path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"hub: {name} is not a PNG")

try:
    manifest = json.loads(manifest_text)
except ValueError as exc:
    raise SystemExit(f"hub: manifest is not valid JSON: {exc}")

hub_path = next((line for line in route.splitlines() if line.strip().startswith("@hub path")), "")
if not hub_path:
    raise SystemExit("hub: routes/10-hub.caddy has no @hub path matcher")
for name in ICONS:
    if f"/{name}" not in hub_path:
        raise SystemExit(f"hub: @hub path matcher is missing /{name}")
def managed_icon_path(value):
    parsed = urlsplit(str(value))
    if parsed.scheme or parsed.netloc or parsed.fragment:
        raise SystemExit(f"hub: icon URL must be same-origin and relative: {value!r}")
    path = parsed.path
    if path.startswith("/"):
        path = path[1:]
    if path.startswith("./"):
        path = path[2:]
    if "/" in path or path not in ICONS:
        raise SystemExit(f"hub: manifest references an unmanaged icon {path!r}")
    return path

entries = list(manifest.get("icons", []))
for shortcut in manifest.get("shortcuts", []):
    entries.extend(shortcut.get("icons", []))
for icon in entries:
    managed_icon_path(icon.get("src", ""))
if len(manifest.get("icons", [])) < 2:
    raise SystemExit("hub: manifest needs at least 192 and 512 icons")
print("hub: CSP, manifest and content-hashed icon contract verified")
PY

# ---------------------------------------------------------------- env + token

if [ -z "$PUBLIC_IP" ] && [ -f "$EDGE_ENV" ]; then
	PUBLIC_IP=$(sed -n 's/^CHX_PUBLIC_IP=//p' "$EDGE_ENV" | head -n1)
fi
if [ -z "$PUBLIC_IP" ] && [ -f /etc/caddy/chx.env ]; then
	PUBLIC_IP=$(sed -n 's/^CHX_PUBLIC_IP=//p' /etc/caddy/chx.env | head -n1)
fi
[ -n "$PUBLIC_IP" ] || die "请设置 EDGE_PUBLIC_IP 或保留 /etc/caddy/chx.env"

extract_token() {
	[ -f "$CADDY_CONF" ] || return 0
	sed -n 's/.*@token query k=\([A-Za-z0-9][A-Za-z0-9_-]\{7,\}\).*/\1/p' "$CADDY_CONF" | head -n1
}

umask 077
if [ ! -f "$EDGE_ENV" ]; then
	token=$(extract_token)
	[ -n "$token" ] || token=$(openssl rand -hex 16)
	{
		echo "CHX_PUBLIC_IP=$PUBLIC_IP"
		echo "WMSLINK_TOKEN=$token"
	} >"$EDGE_ENV"
	chmod 0600 "$EDGE_ENV"
	say "已创建 $EDGE_ENV（token 已保留）"
else
	chmod 0600 "$EDGE_ENV"
	if ! grep -q '^CHX_PUBLIC_IP=' "$EDGE_ENV"; then
		echo "CHX_PUBLIC_IP=$PUBLIC_IP" >>"$EDGE_ENV"
	fi
	if ! grep -q '^WMSLINK_TOKEN=' "$EDGE_ENV"; then
		token=$(extract_token)
		[ -n "$token" ] || token=$(openssl rand -hex 16)
		echo "WMSLINK_TOKEN=$token" >>"$EDGE_ENV"
		say "已补写 WMSLINK_TOKEN"
	fi
fi
set -a
# shellcheck disable=SC1090
. "$EDGE_ENV"
set +a
[ -n "${CHX_PUBLIC_IP:-}" ] || die "$EDGE_ENV 缺少 CHX_PUBLIC_IP"
[ -n "${WMSLINK_TOKEN:-}" ] || die "$EDGE_ENV 缺少 WMSLINK_TOKEN"

# ---------------------------------------------------------------- stage + validate

stage=$(mktemp -d /tmp/edge-install.XXXXXX)
trap 'rm -rf "$stage"' EXIT HUP INT TERM
install -m 0644 "$self/Caddyfile" "$stage/Caddyfile"
install -d -m 0755 "$stage/routes" "$stage/apps"
for file in "$self"/routes/*.caddy; do install -m 0644 "$file" "$stage/routes/"; done
for file in "$self"/apps/*.caddy; do install -m 0640 "$file" "$stage/apps/"; done
"$CADDY_BIN" fmt --overwrite "$stage/Caddyfile" >/dev/null 2>&1 || true
if ! "$CADDY_BIN" validate --config "$stage/Caddyfile" --adapter caddyfile >/tmp/edge-validate.$$ 2>&1; then
	cat /tmp/edge-validate.$$ >&2
	rm -f /tmp/edge-validate.$$
	die "Caddy 配置校验失败，未改动线上配置"
fi
rm -f /tmp/edge-validate.$$
say "Caddy 配置校验通过"

# ---------------------------------------------------------------- backup + install

install -d -m 0700 "$BACKUP"
if [ -f "$CADDY_CONF" ]; then cp -a "$CADDY_CONF" "$BACKUP/Caddyfile"; fi
if [ -d /etc/caddy/routes ]; then cp -a /etc/caddy/routes "$BACKUP/routes"; fi
if [ -d /etc/caddy/apps ]; then cp -a /etc/caddy/apps "$BACKUP/apps"; fi
if [ -d /etc/systemd/system/caddy.service.d ]; then cp -a /etc/systemd/system/caddy.service.d "$BACKUP/caddy.service.d"; fi
say "已备份到 $BACKUP"
# Keep the recent config snapshots; daily archives have their own 30-day
# retention. Without this, every deploy leaves a full copy under
# /var/backups/edge forever.
find /var/backups/edge -mindepth 1 -maxdepth 1 -type d -name 'config-*' -printf '%T@ %p\n' 2>/dev/null \
	| sort -nr | tail -n +13 | cut -d' ' -f2- \
	| while read -r old; do
		[ "$old" = "$BACKUP" ] && continue
		rm -rf -- "$old"
	  done

restore() {
	set +e
	if [ -f "$BACKUP/Caddyfile" ]; then
		install -m 0644 "$BACKUP/Caddyfile" "$CADDY_CONF"
	else
		rm -f "$CADDY_CONF"
	fi
	rm -rf /etc/caddy/routes /etc/caddy/apps
	[ -d "$BACKUP/routes" ] && cp -a "$BACKUP/routes" /etc/caddy/routes
	[ -d "$BACKUP/apps" ] && cp -a "$BACKUP/apps" /etc/caddy/apps
	if [ -d "$BACKUP/caddy.service.d" ]; then
		rm -rf /etc/systemd/system/caddy.service.d
		cp -a "$BACKUP/caddy.service.d" /etc/systemd/system/caddy.service.d
	fi
	systemctl daemon-reload
	systemctl reload caddy >/dev/null 2>&1 || systemctl restart caddy >/dev/null 2>&1
	say "已恢复上一份 Caddy 配置"
}

install -d -m 0755 /etc/caddy/routes /etc/caddy/apps /var/www/hub /opt/edge /etc/edge /etc/edge/services.d
install -m 0644 "$self/services/builtin.json" /etc/edge/services.json

# Remove built-in route/app files that this release no longer ships, while
# preserving user routes created by `edge add` (they are not in .edge-managed).
if [ -f /etc/caddy/routes/.edge-managed ]; then
	while IFS= read -r name; do
		[ -n "$name" ] || continue
		[ -f "$stage/routes/$name" ] || rm -f "/etc/caddy/routes/$name"
	done </etc/caddy/routes/.edge-managed
fi
if [ -f /etc/caddy/apps/.edge-managed ]; then
	while IFS= read -r name; do
		[ -n "$name" ] || continue
		[ -f "$stage/apps/$name" ] || rm -f "/etc/caddy/apps/$name"
	done </etc/caddy/apps/.edge-managed
fi

install -m 0644 "$stage/Caddyfile" "$CADDY_CONF"
: >"$stage/routes/.edge-managed"
for file in "$stage"/routes/*.caddy; do
	install -m 0644 "$file" /etc/caddy/routes/
	printf '%s\n' "${file##*/}" >>"$stage/routes/.edge-managed"
done
install -m 0644 "$stage/routes/.edge-managed" /etc/caddy/routes/.edge-managed
: >"$stage/apps/.edge-managed"
for file in "$stage"/apps/*.caddy; do
	if getent group caddy >/dev/null; then
		install -m 0640 -o root -g caddy "$file" /etc/caddy/apps/
	else
		install -m 0644 "$file" /etc/caddy/apps/
	fi
	printf '%s\n' "${file##*/}" >>"$stage/apps/.edge-managed"
done
install -m 0644 "$stage/apps/.edge-managed" /etc/caddy/apps/.edge-managed

cp -a "$self/hub/." /var/www/hub/
# All shell assets and icons are content-addressed. The manifest is generated
# first because its hash is part of the HTML, and it references the icon hash.
python3 - "$self" /var/www/hub <<'PY'
import hashlib
import json
import os
import sys
from pathlib import Path

root = Path(sys.argv[1])
hub = root / "hub"
dst = Path(sys.argv[2])
ICONS = [
    "icon.svg", "favicon-32.png", "apple-touch-icon.png", "mask-icon.svg",
    "icon-180.png", "icon-192.png", "icon-512.png",
    "icon-192-maskable.png", "icon-512-maskable.png", "icon-monochrome.png",
]
def short(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]
icon_hash = hashlib.sha256(b"".join((hub / name).read_bytes() for name in ICONS)).hexdigest()[:12]
manifest = (hub / "manifest.webmanifest").read_text(encoding="utf-8").replace("__ICON_HASH__", icon_hash)
json.loads(manifest)
manifest_hash = hashlib.sha256(manifest.encode("utf-8")).hexdigest()[:12]
html = (hub / "index.html").read_text(encoding="utf-8")
replacements = {
    "__CSS_HASH__": short(hub / "styles.css"),
    "__JS_HASH__": short(hub / "app.js"),
    "__ICON_HASH__": icon_hash,
    "__MANIFEST_HASH__": manifest_hash,
}
for key, value in replacements.items():
    html = html.replace(key, value)
if any(key in html for key in replacements):
    raise SystemExit("hub: asset hash injection failed")
if "__ICON_HASH__" in manifest:
    raise SystemExit("hub: manifest icon hash injection failed")
for name, text in (("manifest.webmanifest", manifest), ("index.html", html)):
    tmp = dst / f".{name}.tmp.$$"
    tmp.write_text(text, encoding="utf-8")
    os.chmod(tmp, 0o644)
    os.replace(tmp, dst / name)
print(f"hub: assets css={replacements['__CSS_HASH__']} js={replacements['__JS_HASH__']} icons={icon_hash} manifest={manifest_hash}")
PY
find /var/www/hub -type f -exec chmod 0644 {} +
find /var/www/hub -type d -exec chmod 0755 {} +

ln -sfn "$self" /opt/edge/current
chmod 0755 "$self/bin/edge"
ln -sfn /opt/edge/current/bin/edge /usr/local/bin/edge

install -d -m 0755 /etc/systemd/system/caddy.service.d
caddy_restart=0
old_dropin=$(sha256sum /etc/systemd/system/caddy.service.d/edge.conf 2>/dev/null | cut -d' ' -f1 || true)
install -m 0644 "$self/deploy/caddy.service.d/edge.conf" /etc/systemd/system/caddy.service.d/edge.conf
new_dropin=$(sha256sum /etc/systemd/system/caddy.service.d/edge.conf | cut -d' ' -f1)
[ "$old_dropin" = "$new_dropin" ] || caddy_restart=1
rm -f /etc/systemd/system/caddy.service.d/chx.conf
install -m 0644 "$self/systemd/edge-status.service" /etc/systemd/system/edge-status.service
install -m 0644 "$self/systemd/edge-status.timer" /etc/systemd/system/edge-status.timer
install -m 0644 "$self/systemd/edge-backup.service" /etc/systemd/system/edge-backup.service
install -m 0644 "$self/systemd/edge-backup.timer" /etc/systemd/system/edge-backup.timer
install -d -m 0755 /etc/systemd/journald.conf.d
old_journal=$(sha256sum /etc/systemd/journald.conf.d/00-edge.conf 2>/dev/null | cut -d' ' -f1 || true)
install -m 0644 "$self/deploy/journald/00-edge.conf" /etc/systemd/journald.conf.d/00-edge.conf
new_journal=$(sha256sum /etc/systemd/journald.conf.d/00-edge.conf | cut -d' ' -f1)
[ "$old_journal" = "$new_journal" ] || systemctl restart systemd-journald >/dev/null 2>&1 || true
systemctl daemon-reload

# Host tuning: only values that are safe on this 2-vCPU ECS and directly
# relevant to the relay. The file is idempotent and can be re-applied.
if [ -f "$self/deploy/sysctl/90-edge.conf" ]; then
	install -d -m 0755 /etc/sysctl.d
	install -m 0644 "$self/deploy/sysctl/90-edge.conf" /etc/sysctl.d/90-edge.conf
	sysctl --system >/dev/null 2>&1 || true
fi

if [ "$caddy_restart" -eq 1 ]; then
	if ! systemctl restart caddy; then
		restore
		die "Caddy 重启失败"
	fi
else
	if ! systemctl reload caddy; then
		restore
		die "Caddy reload 失败"
	fi
fi

# ---------------------------------------------------------------- verify

sleep 1
ok=1
resolve_host=$CHX_PUBLIC_IP

code=$(curl -s -k --noproxy '*' --max-time 5 -o /dev/null -w '%{http_code}' --resolve "$resolve_host:443:127.0.0.1" "https://$resolve_host/chx/" 2>/dev/null || true)
case "$code" in 200|502|503) ;; *) say "健康检查：/chx/ 返回 $code"; ok=0 ;; esac
if systemctl is-active --quiet yuantian.service; then
	yt_tmp=$(mktemp /tmp/edge-yt.XXXXXX)
	yt_code=$(curl -s -k --noproxy '*' --max-time 5 --resolve "$resolve_host:443:127.0.0.1" -o "$yt_tmp" -w '%{http_code}' "https://$resolve_host/yuantian/livez" 2>/dev/null || true)
	case "$yt_code" in
	200) grep -q '"app":"yuantian"' "$yt_tmp" || { say "健康检查：/yuantian/livez 路由错误"; ok=0; } ;;
	502|503) ;; # Caddy route works; the app itself is unhealthy
	*) say "健康检查：/yuantian/livez 返回 $yt_code"; ok=0 ;;
	esac
	rm -f "$yt_tmp"
fi
code=$(curl -s -k --noproxy '*' --max-time 5 -o /dev/null -w '%{http_code}' --resolve "$resolve_host:443:127.0.0.1" "https://$resolve_host/" 2>/dev/null || true)
case "$code" in 200|502|503) ;; *) say "健康检查：/ 返回 $code"; ok=0 ;; esac
for asset in /manifest.webmanifest /apple-touch-icon.png /favicon-32.png; do
	code=$(curl -s -k --noproxy '*' --max-time 5 -o /dev/null -w '%{http_code}' --resolve "$resolve_host:443:127.0.0.1" "https://$resolve_host$asset" 2>/dev/null || true)
	case "$code" in 200) ;; *) say "健康检查：$asset 返回 $code"; ok=0 ;; esac
done
code=$(curl -s -k --noproxy '*' --max-time 5 -o /dev/null -w '%{http_code}' --resolve "$resolve_host:8443:127.0.0.1" "https://$resolve_host:8443/" 2>/dev/null || true)
case "$code" in 404|502|503) ;; *) say "健康检查：8443 返回 $code"; ok=0 ;; esac

# Server-local relay used by yuantian. A dead tunnel may return 502/503,
# but a 000 means the Caddy listener or route is missing.
code=$(curl -s --noproxy '*' --max-time 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:9095/login" 2>/dev/null || true)
case "$code" in 200|302|303|401|404|502|503|504) ;; *) say "健康检查：本机 9095 返回 $code"; ok=0 ;; esac

# Regression guard for the exact failure this release fixes: API clients must
# receive the wmsk cookie from the local auth exchange, without needing the
# tunnel. Browser navigation must still get a 303 that removes k from the URL.
auth_headers=$(mktemp /tmp/edge-wmsk.XXXXXX)
curl -s -k --noproxy '*' --max-time 5 --resolve "$resolve_host:8443:127.0.0.1" \
	-D "$auth_headers" -o /dev/null \
	-H 'Accept: application/json, text/plain, */*' \
	-H 'X-Requested-With: XMLHttpRequest' \
	"https://$resolve_host:8443/?k=$WMSLINK_TOKEN" 2>/dev/null || true
if ! grep -qi '^set-cookie:.*wmsk=' "$auth_headers"; then
	say "健康检查：8443 API 换 Cookie 没有返回 wmsk"
	ok=0
fi
rm -f "$auth_headers"

code=$(curl -s -k --noproxy '*' --max-time 5 -o /dev/null -w '%{http_code}' --resolve "$resolve_host:8443:127.0.0.1" \
	-H 'Accept: text/html,application/xhtml+xml' "https://$resolve_host:8443/?k=$WMSLINK_TOKEN" 2>/dev/null || true)
case "$code" in 303) ;; *) say "健康检查：8443 浏览器换 Cookie 返回 $code（应为 303）"; ok=0 ;; esac

if [ "$ok" -eq 0 ]; then
	restore
	die "健康检查未通过，已回滚 Caddy 配置"
fi

systemctl enable edge-status.timer edge-backup.timer >/dev/null 2>&1 || true
systemctl start edge-status.timer >/dev/null 2>&1 || true
systemctl start edge-backup.timer >/dev/null 2>&1 || true
"$self/bin/edge" check --write >/dev/null 2>&1 || true

say "Edge $(cat "$self/VERSION" 2>/dev/null || echo dev) 已安装（8443 API 换 Cookie 已校验）"
say "  服务台  https://$CHX_PUBLIC_IP/"
say "  配置备份 $BACKUP"
