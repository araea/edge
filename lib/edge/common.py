"""Shared paths and small helpers for the edge CLI."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

# lib/edge/common.py -> repository / release root
ROOT = Path(__file__).resolve().parents[2]
try:
    VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip() or "dev"
except OSError:
    VERSION = "dev"

CADDYFILE = Path(os.environ.get("EDGE_CADDYFILE", "/etc/caddy/Caddyfile"))
ENV_FILE = Path(os.environ.get("EDGE_ENV_FILE", "/etc/caddy/edge.env"))
ROUTES_DIR = Path(os.environ.get("EDGE_ROUTES_DIR", "/etc/caddy/routes"))
APPS_DIR = Path(os.environ.get("EDGE_APPS_DIR", "/etc/caddy/apps"))
SERVICES_FILE = Path(os.environ.get("EDGE_SERVICES_FILE", "/etc/edge/services.json"))
SERVICES_DIR = Path(os.environ.get("EDGE_SERVICES_DIR", "/etc/edge/services.d"))
STATE_DIR = Path(os.environ.get("EDGE_STATE_DIR", "/var/lib/edge"))
HUB_DIR = Path(os.environ.get("EDGE_HUB_DIR", "/var/www/hub"))
BACKUP_DIR = Path(os.environ.get("EDGE_BACKUP_DIR", "/var/backups/edge"))
CADDY_BIN = os.environ.get("EDGE_CADDY_BIN", "caddy")
SYSTEMCTL = os.environ.get("EDGE_SYSTEMCTL", "systemctl")

BUILTIN_SERVICES = ROOT / "services" / "builtin.json"


def read_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    """Read KEY=VALUE lines without shell evaluation."""
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key:
            values[key] = value.strip().strip('"').strip("'")
    return values


def public_ip() -> str:
    for key in ("EDGE_PUBLIC_IP", "CHX_PUBLIC_IP"):
        if os.environ.get(key):
            return os.environ[key].strip()
    for path in (ENV_FILE, Path("/etc/caddy/chx.env")):
        values = read_env_file(path)
        if values.get("CHX_PUBLIC_IP"):
            return values["CHX_PUBLIC_IP"]
    raise SystemExit("找不到公网 IPv4：请设置 EDGE_PUBLIC_IP 或 /etc/caddy/edge.env")


def caddy_env() -> dict[str, str]:
    """Environment used for caddy validate/reload, including edge secrets."""
    env = os.environ.copy()
    env.update(read_env_file(ENV_FILE))
    if not env.get("CHX_PUBLIC_IP"):
        env["CHX_PUBLIC_IP"] = public_ip()
    return env


def run(cmd: list[str], *, check: bool = True, timeout: float = 20, env: dict[str, str] | None = None,
        input_data: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        check=check,
        timeout=timeout,
        env=env,
        input=input_data,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def atomic_write(path: Path, data: bytes | str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = data.encode("utf-8") if isinstance(data, str) else data
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def write_json(path: Path, value: Any, mode: int = 0o600) -> None:
    atomic_write(path, json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", mode=mode)


def load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def load_services() -> list[dict[str, Any]]:
    """Built-in services plus /etc/edge/services.d/*.json, de-duplicated by id."""
    merged: dict[str, dict[str, Any]] = {}
    builtin = load_json(SERVICES_FILE)
    if not builtin:
        builtin = load_json(BUILTIN_SERVICES) or []
    if isinstance(builtin, dict):
        builtin = builtin.get("services", [])
    for item in builtin or []:
        if isinstance(item, dict) and item.get("id"):
            merged[item["id"]] = dict(item)

    if SERVICES_DIR.is_dir():
        for path in sorted(SERVICES_DIR.glob("*.json")):
            item = load_json(path)
            if isinstance(item, dict) and item.get("id"):
                merged[item["id"]] = dict(item)
    services = list(merged.values())
    services.sort(key=lambda item: (int(item.get("priority", 50)), str(item.get("path", "")), item["id"]))
    return services


def now_iso(ts: float | None = None) -> str:
    ts = time.time() if ts is None else ts
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(ts))


def human_bytes(value: float | int | None) -> str:
    if not value:
        return "0 B"
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    index = 0
    number = float(value)
    while number >= 1024 and index < len(units) - 1:
        number /= 1024
        index += 1
    return f"{number:.1f} {units[index]}" if index else f"{int(number)} B"


def log(message: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}", flush=True)
