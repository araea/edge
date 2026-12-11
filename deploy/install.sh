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
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
html = (root / "hub/index.html").read_text(encoding="utf-8")
route = (root / "routes/10-hub.caddy").read_text(encoding="utf-8")
scripts = [body for body in re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", html, re.S) if body.strip()]
if not scripts:
    raise SystemExit("hub: index.html has no inline boot script")
for body in scripts:
    digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii")
    if f"sha256-{digest}" not in route:
        raise SystemExit(f"hub: CSP hash drift; add sha256-{digest} to routes/10-hub.caddy")
if "__CSS_HASH__" not in html or "__JS_HASH__" not in html:
    raise SystemExit("hub: missing __CSS_HASH__/__JS_HASH__ placeholders")
print("hub: CSP hash and asset placeholders verified")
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
css_hash=$(sha256sum "$self/hub/styles.css" | cut -c1-12)
js_hash=$(sha256sum "$self/hub/app.js" | cut -c1-12)
hub_index=/var/www/hub/.index.$$
sed -e "s/__CSS_HASH__/$css_hash/g" -e "s/__JS_HASH__/$js_hash/g" "$self/hub/index.html" >"$hub_index"
chmod 0644 "$hub_index"
mv -f "$hub_index" /var/www/hub/index.html
if grep -q '__CSS_HASH__\|__JS_HASH__' /var/www/hub/index.html; then
	die "hub: asset hash injection failed"
fi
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
code=$(curl -s -k --noproxy '*' --max-time 5 -o /dev/null -w '%{http_code}' --resolve "$resolve_host:8443:127.0.0.1" "https://$resolve_host:8443/" 2>/dev/null || true)
case "$code" in 404|502|503) ;; *) say "健康检查：8443 返回 $code"; ok=0 ;; esac

if [ "$ok" -eq 0 ]; then
	restore
	die "健康检查未通过，已回滚 Caddy 配置"
fi

systemctl enable edge-status.timer edge-backup.timer >/dev/null 2>&1 || true
systemctl start edge-status.timer >/dev/null 2>&1 || true
systemctl start edge-backup.timer >/dev/null 2>&1 || true
"$self/bin/edge" check --write >/dev/null 2>&1 || true

say "Edge $(cat "$self/VERSION" 2>/dev/null || echo dev) 已安装"
say "  服务台  https://$CHX_PUBLIC_IP/"
say "  配置备份 $BACKUP"
