"""`edge` command line: validate, reload, add/remove services, status, backup."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import backup as backup_mod
from . import render as render_mod
from . import status as status_mod
from . import view as view_mod
from .common import (
    CADDY_BIN,
    CADDYFILE,
    HUB_DIR,
    ROUTES_DIR,
    SERVICES_DIR,
    SYSTEMCTL,
    VERSION,
    atomic_write,
    caddy_env,
    load_json,
    load_services,
    public_ip,
    run,
)

NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
RESERVED_PATHS = {"/", "/hub/", "/chx/", "/yuantian/", "/out/", "/api/", "/healthz"}
BUILTIN_IDS = {"hub", "chx", "yuantian", "wmslink", "wmsout"}


class EdgeError(RuntimeError):
    pass


def require_root() -> None:
    if os.geteuid() != 0:
        raise EdgeError("需要 root：请通过 ssh bot 或 sudo 运行")


def caddy(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    try:
        return run([CADDY_BIN, *args], check=check, timeout=60, env=caddy_env())
    except FileNotFoundError as exc:
        raise EdgeError(f"找不到 caddy 可执行文件：{CADDY_BIN}") from exc


def validate() -> None:
    result = caddy(["validate", "--config", str(CADDYFILE), "--adapter", "caddyfile"], check=False)
    output = (result.stdout + result.stderr).decode("utf-8", "replace").strip()
    if result.returncode != 0:
        raise EdgeError(output or "Caddy 配置校验失败")


def reload_caddy() -> None:
    validate()
    try:
        result = run([SYSTEMCTL, "reload", "caddy"], check=False, timeout=45)
    except (OSError, subprocess.SubprocessError) as exc:
        raise EdgeError(f"systemctl reload caddy 失败：{exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).decode("utf-8", "replace").strip()
        raise EdgeError(f"caddy reload 失败：{detail or result.returncode}")


def summarize(status: dict[str, Any]) -> str:
    summary = status.get("summary", {})
    caddy = status.get("caddy", {})
    availability = summary.get("availability_24h")
    avg_latency = summary.get("avg_latency_ms")
    collector = status.get("collector") or {}
    backup = status.get("backup") or {}
    backup_age = backup.get("last_age_s")
    if backup.get("timer_active") is True:
        backup_state = "定时器开"
    elif backup.get("timer_active") is False:
        backup_state = "定时器关"
    else:
        backup_state = "定时器未知"
    backup_age_text = "—" if backup_age is None else f"{backup_age // 3600} 小时前"
    lines = [
        f"Edge {status.get('edge', {}).get('version', VERSION)} · {status.get('generated_at_iso', '')}"
        f" · 采集 {collector.get('duration_ms', '?')} ms",
        f"服务 {summary.get('up', 0)} 在线 / {summary.get('degraded', 0)} 降级 / {summary.get('down', 0)} 离线"
        f"（共 {summary.get('total', 0)}） · 24h 可用率 {availability if availability is not None else '?'}%"
        f" · 平均延迟 {avg_latency if avg_latency is not None else '?'} ms",
        f"Caddy {caddy.get('version') or '?'} · {caddy.get('status')} · TLS {caddy.get('tls') or '?'}"
        f" · 证书 {caddy.get('cert_days') if caddy.get('cert_days') is not None else '?'} 天"
        f" · HTTP/3 {'开' if caddy.get('h3_listener') else '关'}",
        f"备份 {backup.get('count', 0)} 份 · 最近 {backup_age_text} · {backup_state}",
    ]
    for service in status.get("services", []):
        ms = service.get("latency_ms")
        latency = f"{ms:.1f}ms" if isinstance(ms, (int, float)) else "—"
        lines.append(
            f"  {service.get('status', '?'):8} {service.get('name', service.get('id')):22}"
            f" {latency:>8}  {service.get('version') or '—':12} {service.get('detail') or ''}".rstrip()
        )
    warnings = status.get("warnings") or []
    if warnings:
        lines.append("警告：")
        lines.extend(f"  - {item}" for item in warnings)
    return "\n".join(lines)


def cmd_validate(args: argparse.Namespace) -> int:
    validate()
    print("Caddyfile 校验通过")
    return 0


def cmd_reload(args: argparse.Namespace) -> int:
    require_root()
    reload_caddy()
    status = status_mod.collect(write=True)
    print("Caddy 已重载")
    print(summarize(status))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    status = status_mod.collect(write=args.write, restart=args.restart)
    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print(summarize(status))
    if args.write:
        print(f"已写入 {HUB_DIR / 'status.json'}")
    # The systemd collector must succeed when it successfully recorded an
    # outage. A degraded service is data, not a collector failure; `--strict`
    # is for scripts that want a health exit code.
    if args.write and not args.strict:
        return 0
    return 0 if status.get("ok") else 1


def cmd_status(args: argparse.Namespace) -> int:
    # Always probe live: reading /var/www/hub/status.json can be up to 30 s
    # stale and is especially confusing right after a deploy.
    status = status_mod.collect(write=False)
    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print(summarize(status))
    return 0 if status.get("ok") else 1


def _auth_hash(user: str, password: str) -> str:
    try:
        result = subprocess.run(
            [CADDY_BIN, "hash-password", "--algorithm", "argon2id"],
            input=password.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise EdgeError(f"生成密码哈希失败：{exc}") from exc
    if result.returncode != 0:
        raise EdgeError(result.stderr.decode("utf-8", "replace").strip() or "生成密码哈希失败")
    return result.stdout.decode("utf-8", "replace").strip()


def _service_paths(name: str, priority: int) -> tuple[Path, Path]:
    stem = f"{priority:02d}-{name}"
    return ROUTES_DIR / f"{stem}.caddy", SERVICES_DIR / f"{stem}.json"


def _check_path(path: str) -> str:
    if not path.startswith("/") or not path.endswith("/") or len(path) < 3:
        raise EdgeError("路径必须形如 /name/（以 / 开头和结尾）")
    if "//" in path or ".." in path or "?" in path or "#" in path:
        raise EdgeError("路径不能包含 //、..、? 或 #")
    if path in RESERVED_PATHS or path.startswith("/api/"):
        raise EdgeError(f"路径 {path} 是保留路径")
    return path


def cmd_add(args: argparse.Namespace) -> int:
    require_root()
    name = args.name.strip()
    if not NAME_RE.match(name):
        raise EdgeError("服务名只能是小写字母、数字、连字符，且以字母开头（2–31 字符）")
    path = _check_path(args.path or f"/{name}/")
    port = int(args.port)
    if not 1024 <= port <= 65535:
        raise EdgeError("端口必须在 1024–65535 之间")
    priority = int(args.priority)
    if not 10 <= priority <= 89:
        raise EdgeError("优先级必须在 10–89 之间（90 保留给默认站点）")

    services = load_services()
    for service in services:
        if service.get("id") == name:
            raise EdgeError(f"服务 {name} 已存在")
        if service.get("path") == path:
            raise EdgeError(f"路径 {path} 已被 {service.get('id')} 占用")

    route_path, service_path = _service_paths(name, priority)
    if route_path.exists() or service_path.exists():
        raise EdgeError(f"{route_path.name} 或 {service_path.name} 已存在")

    health = "" if args.no_health else (args.health or "/healthz")
    auth_block = ""
    if args.auth_user:
        password = os.environ.get("EDGE_AUTH_PASSWORD") or ""
        if not password:
            if sys.stdin.isatty():
                password = getpass.getpass(f"{args.auth_user} 的密码：")
            else:
                password = sys.stdin.readline().rstrip("\n")
        if not password:
            raise EdgeError("密码为空")
        digest = _auth_hash(args.auth_user, password)
        auth_block = f"\tbasic_auth argon2id {{\n\t\t{args.auth_user} {digest}\n\t}}\n"

    host_block = "" if args.preserve_host else "\t\theader_up Host {upstream_hostport}\n"
    health_block = ""
    if health:
        health_block = (
            f"\t\thealth_uri {health}\n"
            "\t\thealth_interval 15s\n"
            "\t\thealth_timeout 3s\n"
        )

    route = (
        f"# Managed by `edge add` (id: {name}, port: {port}). Remove with `edge remove {name}`.\n"
        f"redir {path.rstrip('/')} {path} 308\n\n"
        f"handle_path {path}* {{\n"
        f"{auth_block}"
        f"\treverse_proxy 127.0.0.1:{port} {{\n"
        f"{host_block}"
        f"{health_block}"
        "\t\ttransport http {\n"
        "\t\t\tkeepalive 55s\n"
        "\t\t}\n"
        "\t}\n"
        "}\n"
    )
    service = {
        "id": name,
        "name": args.display_name or name,
        "desc": args.desc or "",
        "url": path,
        "path": path,
        "health": f"http://127.0.0.1:{port}{health}" if health else None,
        "liveness": f"http://127.0.0.1:{port}{health}" if health else None,
        "port": port,
        "unit": args.unit or None,
        "restart": bool(args.unit),
        "public": not bool(args.auth_user),
        "auth": bool(args.auth_user),
        "icon": args.icon or "globe",
        "kind": args.kind or "web",
        "priority": priority,
        "preserve_host": bool(args.preserve_host),
    }
    if not args.unit:
        service.pop("liveness", None)

    if args.dry_run:
        print(f"# {route_path}")
        print(route)
        print(f"# {service_path}")
        print(json.dumps(service, ensure_ascii=False, indent=2))
        return 0

    ROUTES_DIR.mkdir(parents=True, exist_ok=True)
    SERVICES_DIR.mkdir(parents=True, exist_ok=True)
    try:
        atomic_write(route_path, route, mode=0o640 if args.auth_user else 0o644)
        if args.auth_user:
            try:
                shutil.chown(route_path, user="root", group="caddy")
            except (LookupError, PermissionError, OSError):
                os.chmod(route_path, 0o644)
        atomic_write(service_path, json.dumps(service, ensure_ascii=False, indent=2) + "\n", mode=0o644)
        reload_caddy()
    except Exception:
        route_path.unlink(missing_ok=True)
        service_path.unlink(missing_ok=True)
        try:
            reload_caddy()
        except Exception:
            pass
        raise

    status = status_mod.collect(write=True)
    print(f"已添加 {name} → {path}（127.0.0.1:{port}）")
    if args.auth_user:
        print(f"访问用户：{args.auth_user}（密码哈希已写入，不保存明文）")
    print(f"打开：https://{public_ip()}{path}")
    linked = next((item for item in status.get("services", []) if item.get("id") == name), None)
    if linked:
        print(f"状态：{linked.get('status')} · {linked.get('detail') or ''}")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    require_root()
    name = args.name.strip()
    if name in BUILTIN_IDS:
        raise EdgeError(f"{name} 是内置服务，不能通过 edge remove 删除")
    service_path = None
    for path in sorted(SERVICES_DIR.glob("*.json")):
        item = load_json(path, {}) or {}
        if item.get("id") == name:
            service_path = path
            break
    if service_path is None:
        raise EdgeError(f"找不到自定义服务 {name}")
    route_path = ROUTES_DIR / f"{service_path.stem}.caddy"
    if args.dry_run:
        print(f"remove {service_path}")
        print(f"remove {route_path}")
        return 0
    route_data = route_path.read_bytes() if route_path.exists() else None
    service_data = service_path.read_bytes()
    route_path.unlink(missing_ok=True)
    service_path.unlink(missing_ok=True)
    try:
        reload_caddy()
    except Exception:
        if route_data is not None:
            atomic_write(route_path, route_data, mode=0o644)
        atomic_write(service_path, service_data, mode=0o644)
        try:
            reload_caddy()
        except Exception:
            pass
        raise
    status_mod.collect(write=True)
    print(f"已移除 {name}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    stored = load_json(HUB_DIR / "status.json", None)
    if not isinstance(stored, dict) or stored.get("v") != view_mod.VIEW_SCHEMA:
        stored = view_mod.build_view(status_mod.collect(write=False))
    for service in stored.get("services", []):
        print(
            f"{service.get('status', '?'):8} {service.get('id', ''):12} "
            f"{service.get('name', ''):24} {service.get('path') or '—':20} "
            f"{service.get('latency_text') or '—':>8} {service.get('uptime_text') or '—':>7}"
        )
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    """Re-render /var/www/hub/index.html from the stored status view model."""
    stored = load_json(HUB_DIR / "status.json", None)
    if isinstance(stored, dict) and stored.get("v") == view_mod.VIEW_SCHEMA and "overall" in stored:
        public = stored
    else:
        public = view_mod.build_view(status_mod.collect(write=False))
        atomic_write(HUB_DIR / "status.json", json.dumps(public, ensure_ascii=False, separators=(",", ":")) + "\n", mode=0o644)
    if not render_mod.write_page(HUB_DIR, public):
        raise EdgeError(f"找不到 {HUB_DIR / 'shell.html'}，无法渲染服务台")
    print(f"已渲染 {HUB_DIR / 'index.html'}")
    return 0


def cmd_backup(args: argparse.Namespace) -> int:
    require_root()
    if args.list:
        rows = backup_mod.list_backups()
        if not rows:
            print("还没有备份")
            return 0
        for row in rows:
            print(f"{row['mtime_iso']}  {row['bytes'] / 1024 / 1024:8.1f} MiB  {row['path']}")
        return 0
    if args.hint:
        rows = backup_mod.list_backups()
        if not rows:
            raise EdgeError("还没有备份")
        print(backup_mod.restore_hint(str(rows[0]["path"])))
        return 0
    archive = backup_mod.create_backup(keep=args.keep)
    print(archive)
    return 0


def cmd_cert(args: argparse.Namespace) -> int:
    status = status_mod.collect(write=False)
    caddy = status.get("caddy", {})
    print(f"TLS {caddy.get('tls') or '?'} · {caddy.get('cipher') or '?'}")
    print(f"到期 {caddy.get('cert_not_after') or '?'}（剩 {caddy.get('cert_days') if caddy.get('cert_days') is not None else '?'} 天）")
    print(f"Alt-Svc {caddy.get('alt_svc') or '—'}")
    print(f"HTTP/3 监听 {'是' if caddy.get('h3_listener') else '否'}")
    return 0


def cmd_logs(args: argparse.Namespace) -> int:
    cmd = ["journalctl", "-u", "caddy", "-n", str(args.lines), "--no-pager", "-o", "short-iso"]
    if args.follow:
        cmd.append("-f")
    os.execvp(cmd[0], cmd)
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    validate()
    status = status_mod.collect(write=False)
    print(summarize(status))
    if status.get("warnings"):
        return 1
    print("检查通过")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="edge", description="Araea Edge control plane")
    parser.add_argument("--version", action="version", version=f"edge {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate", help="只校验 Caddyfile")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("reload", help="校验并重载 Caddy，然后刷新状态")
    p.set_defaults(func=cmd_reload)

    p = sub.add_parser("check", help="采集状态（systemd 定时器调用）")
    p.add_argument("--write", action="store_true", help="写入 /var/www/hub/status.json")
    p.add_argument("--restart", action="store_true", help="连续失败时重启对应 unit")
    p.add_argument("--strict", action="store_true", help="服务降级/离线时也返回非 0（脚本用）")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("status", help="查看当前状态")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("list", help="列出服务")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("render", help="用已存状态重新渲染服务台页面")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("add", help="添加一个路径前缀服务")
    p.add_argument("name")
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--path", help="公开路径，默认 /<name>/")
    p.add_argument("--health", help="健康检查路径，默认 /healthz")
    p.add_argument("--no-health", action="store_true")
    p.add_argument("--unit", help="对应的 systemd unit（用于自动重启）")
    p.add_argument("--display-name", dest="display_name")
    p.add_argument("--desc", default="")
    p.add_argument("--icon", default="globe")
    p.add_argument("--kind", default="web")
    p.add_argument("--priority", type=int, default=50)
    p.add_argument("--auth-user", help="启用 Basic Auth 的用户名")
    p.add_argument("--preserve-host", action="store_true", help="保留原始 Host（默认改为回环 upstream host）")
    p.add_argument("--dry-run", action="store_true", help="只打印将写入的文件")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("remove", help="移除自定义服务")
    p.add_argument("name")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_remove)

    p = sub.add_parser("backup", help="创建/列出备份")
    p.add_argument("--list", action="store_true")
    p.add_argument("--hint", action="store_true", help="打印最近备份的恢复步骤")
    p.add_argument("--keep", type=int, default=30)
    p.set_defaults(func=cmd_backup)

    p = sub.add_parser("cert", help="查看证书与 HTTP/3")
    p.set_defaults(func=cmd_cert)

    p = sub.add_parser("logs", help="查看 Caddy 日志")
    p.add_argument("-n", "--lines", type=int, default=50)
    p.add_argument("-f", "--follow", action="store_true")
    p.set_defaults(func=cmd_logs)

    p = sub.add_parser("doctor", help="校验配置并检查全部服务")
    p.set_defaults(func=cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except EdgeError as exc:
        print(f"edge: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
