"""Health collector for the Araea Edge.

Runs as a systemd oneshot every 30s, probes every service in parallel, writes
/var/www/hub/status.json atomically and keeps a compact 24h availability ring.
It is deliberately stdlib-only: the edge must not depend on the apps it watches.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .common import (
    BACKUP_DIR,
    CADDY_BIN,
    ENV_FILE,
    HUB_DIR,
    STATE_DIR,
    SYSTEMCTL,
    VERSION,
    atomic_write,
    load_json,
    load_services,
    log,
    now_iso,
    public_ip,
    write_json,
)

HTTP_TIMEOUT = 2.5
TLS_TIMEOUT = 3.5
UPTIME_HOURS = 24
RESTART_AFTER = 3
RESTART_COOLDOWN = 300
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _json_body(body: bytes) -> Any:
    if not body:
        return None
    head = body[:1]
    if head not in (b"{", b"["):
        return None
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return None


def probe_http(url: str | None, *, accept_any: bool = False, timeout: float = HTTP_TIMEOUT) -> dict[str, Any]:
    """Return reached/ok/status/latency/data. Never raises."""
    if not url:
        return {"url": None, "reached": False, "ok": False, "code": None, "ms": None, "data": None, "error": "未配置"}
    started = time.perf_counter()
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"edge-status/{VERSION}",
            "Accept": "application/json, text/plain, */*",
            "Cache-Control": "no-cache",
        },
    )
    code = None
    body = b""
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            code = response.status
            body = response.read(65536)
    except urllib.error.HTTPError as exc:
        code = exc.code
        try:
            body = exc.read(65536)
        except OSError:
            body = b""
    except Exception as exc:  # http.client.RemoteDisconnected/BadStatusLine included
        return {
            "url": url,
            "reached": False,
            "ok": False,
            "code": None,
            "ms": round((time.perf_counter() - started) * 1000, 1),
            "data": None,
            "error": f"{type(exc).__name__}: {exc}",
        }
    ms = round((time.perf_counter() - started) * 1000, 1)
    data = _json_body(body)
    ok = 200 <= code < 400
    if accept_any and 200 <= code < 500:
        ok = True
    return {"url": url, "reached": True, "ok": ok, "code": code, "ms": ms, "data": data, "error": None}


def probe_tcp(port: int | None, timeout: float = 1.5) -> dict[str, Any]:
    """Plain TCP liveness for services that have no HTTP health endpoint."""
    if not port:
        return {"reached": False, "ok": False, "ms": None, "error": "未配置端口"}
    started = time.perf_counter()
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return {"reached": True, "ok": True, "ms": round((time.perf_counter() - started) * 1000, 1), "error": None}
    except OSError as exc:
        return {
            "reached": False,
            "ok": False,
            "ms": round((time.perf_counter() - started) * 1000, 1),
            "error": f"{type(exc).__name__}: {exc}",
        }


def unit_snapshot(units: list[str]) -> dict[str, dict[str, str]]:
    """Read all service, proxy and backup properties in a single D-Bus client."""
    properties = "Id,Names,ActiveState,ActiveEnterTimestampMonotonic,Result,ExecMainStatus"
    try:
        result = subprocess.run(
            [SYSTEMCTL, "show", "-p", properties, "--", *dict.fromkeys(units)],
            timeout=4, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    # systemctl separates units by a blank line. An unknown unit can give
    # a nonzero exit status alongside valid results for the other units.
    records = {}
    for block in result.stdout.decode("utf-8", "replace").split("\n\n"):
        fields = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        if fields.get("Id"):
            records[fields["Id"]] = fields
            for alias in fields.get("Names", "").split():
                records[alias] = fields
    return records


def unit_active(fields: dict[str, str]) -> bool | None:
    state = fields.get("ActiveState")
    return state == "active" if state else None


def unit_started(fields: dict[str, str]) -> int | None:
    raw = fields.get("ActiveEnterTimestampMonotonic", "")
    if unit_active(fields) and raw.isdigit() and int(raw) > 0:
        return int(time.time() - max(0.0, time.monotonic() - int(raw) / 1_000_000))
    return None


def systemctl_restart(unit: str) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            [SYSTEMCTL, "restart", unit],
            timeout=30,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        error = result.stderr.decode("utf-8", "replace").strip()
        return result.returncode == 0, error
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"{type(exc).__name__}: {exc}"


def caddy_version() -> str | None:
    # Avoid starting the Go binary on every timer tick.
    # Follow symlink swaps and in-place replacements without a fixed TTL.
    path = STATE_DIR / "caddy-version.json"
    identity = None
    try:
        binary = shutil.which(CADDY_BIN)
        if binary:
            st = os.stat(binary)
            # Multiple in-place writes in one filesystem tick can share both
            # timestamps. Do not cache or trust metadata during that interval.
            if time.time_ns() - st.st_ctime_ns >= 1_000_000_000:
                identity = [st.st_dev, st.st_ino, st.st_size, st.st_ctime_ns, st.st_mtime_ns]
                cached = load_json(path)
                if isinstance(cached, dict) and cached.get("identity") == identity and cached.get("version"):
                    return cached["version"]
    except OSError:
        pass
    try:
        result = subprocess.run([CADDY_BIN, "version"], timeout=4, check=True,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        first = result.stdout.decode("utf-8", "replace").split()
    except (OSError, subprocess.SubprocessError):
        return None
    if not first:
        return None
    if identity:
        try:
            write_json(path, {"identity": identity, "version": first[0]}, mode=0o600)
        except OSError:
            pass
    return first[0]


def h3_listener() -> bool:
    try:
        result = subprocess.run(["ss", "-lunp"], timeout=4, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        text = result.stdout.decode("utf-8", "replace")
        # With CapabilityBoundingSet= the kernel hides socket owners from ss,
        # so only assert the UDP listener itself. Alt-Svc comes from the TLS probe.
        return ":443" in text
    except (OSError, subprocess.SubprocessError):
        return False


def probe_tls(ip: str) -> dict[str, Any]:
    """Fetch / through Caddy's real TLS listener and decode the served cert."""
    started = time.perf_counter()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection(("127.0.0.1", 443), timeout=TLS_TIMEOUT) as raw:
            with context.wrap_socket(raw, server_hostname=ip) as tls:
                der = tls.getpeercert(binary_form=True)
                version = tls.version()
                cipher = tls.cipher()
                request = (
                    f"GET / HTTP/1.1\r\nHost: {ip}\r\n"
                    f"User-Agent: edge-status/{VERSION}\r\nAccept: text/html\r\n"
                    "Connection: close\r\n\r\n"
                )
                tls.settimeout(TLS_TIMEOUT)
                tls.sendall(request.encode("ascii"))
                data = b""
                while len(data) < 65536:
                    chunk = tls.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                    if b"\r\n\r\n" in data and len(data) > 2048:
                        break
    except (OSError, ssl.SSLError, ValueError) as exc:
        return {
            "ok": False,
            "ms": round((time.perf_counter() - started) * 1000, 1),
            "error": f"{type(exc).__name__}: {exc}",
        }

    head, _, _body = data.partition(b"\r\n\r\n")
    lines = head.split(b"\r\n")
    code = None
    if lines and lines[0].startswith(b"HTTP/"):
        try:
            code = int(lines[0].split()[1])
        except (IndexError, ValueError):
            code = None
    headers: dict[str, str] = {}
    for line in lines[1:]:
        key, sep, value = line.partition(b":")
        if sep:
            headers[key.decode("ascii", "replace").strip().lower()] = value.decode("latin-1", "replace").strip()

    not_after = None
    cert_days = None
    cert_issuer = None
    if der:
        try:
            result = subprocess.run(
                ["openssl", "x509", "-inform", "DER", "-noout", "-enddate", "-issuer"],
                input=der,
                timeout=4,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            text = result.stdout.decode("ascii", "replace").strip()
            for line in text.splitlines():
                key, sep, value = line.partition("=")
                if not sep:
                    continue
                if key.strip() == "notAfter":
                    not_after = value.strip()
                    cert_days = round((ssl.cert_time_to_seconds(not_after) - time.time()) / 86400, 1)
                elif key.strip() == "issuer":
                    cert_issuer = _issuer_label(value.strip())
        except (OSError, ValueError, subprocess.SubprocessError):
            pass

    return {
        "ok": code is not None and 200 <= code < 400,
        "code": code,
        "ms": round((time.perf_counter() - started) * 1000, 1),
        "tls": version,
        "cipher": cipher[0] if cipher else None,
        "alt_svc": headers.get("alt-svc"),
        "cert_not_after": not_after,
        "cert_days": cert_days,
        "cert_issuer": cert_issuer,
        "error": None if code and 200 <= code < 400 else f"HTTP {code}",
    }


def _issuer_label(raw: str | None) -> str | None:
    """Turn OpenSSL's RDN string into the short label the hub shows."""
    if not raw:
        return None
    org = re.search(r"(?:^|,)\s*O\s*=\s*([^,]+)", raw)
    if org and "let's encrypt" in org.group(1).lower():
        return "Let's Encrypt"
    cn = re.search(r"(?:^|,)\s*CN\s*=\s*([^,]+)", raw)
    if cn:
        return cn.group(1).strip()
    if org:
        return org.group(1).strip()
    return raw.split(",")[0].strip() or None


def _detail_from(data: Any) -> str | None:
    if not isinstance(data, dict):
        return None
    for key in ("label", "issue", "status", "detail", "message"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if data.get("alive") is False:
        return "进程无响应"
    return None


def _version_from(data: Any) -> str | None:
    if not isinstance(data, dict):
        return None
    version = data.get("version")
    revision = data.get("revision")
    text = str(version).strip() if isinstance(version, (str, int)) else ""
    if text and re.fullmatch(r"[0-9a-fA-F]{12,}", text):
        fallback = str(revision).strip() if isinstance(revision, (str, int)) else text
        return fallback[:8]
    if text:
        return text
    if isinstance(revision, (str, int)) and str(revision).strip():
        return str(revision).strip()[:8]
    return None


def probe_service(service: dict[str, Any], units: dict[str, dict[str, str]]) -> dict[str, Any]:
    sid = service["id"]
    health = service.get("health")
    health_file = service.get("health_file")
    accept_any = bool(service.get("accept_any_http"))
    result: dict[str, Any] = {
        "id": sid,
        "name": service.get("name", sid),
        "desc": service.get("desc", ""),
        "url": service.get("url"),
        "path": service.get("path"),
        "kind": service.get("kind", "web"),
        "icon": service.get("icon", "globe"),
        "unit": service.get("unit"),
        "restart": bool(service.get("restart")),
        "public": bool(service.get("public", True)),
        "auth": bool(service.get("auth")),
        "checked": True,
        "status": "unknown",
        "code": None,
        "latency_ms": None,
        "version": None,
        "detail": None,
        "live": False,
        "unit_active": None,
        "unit_started_at": None,
    }
    unit = service.get("unit")
    fields = (units.get(unit) or units.get(f"{unit}.service", {})) if unit else {}
    result["unit_active"] = unit_active(fields)
    result["unit_started_at"] = unit_started(fields)

    if health == "self":
        result.update(status="up", code=200, latency_ms=0.0, version=VERSION, detail="静态目录", live=True)
        return result

    if health_file:
        data = load_json(Path(health_file), {}) or {}
        state = str(data.get("state", "unknown")).lower()
        checked = data.get("epoch")
        age = int(time.time() - checked) if isinstance(checked, (int, float)) else None
        verdict = data.get("verdict") or data.get("intranet") or ""
        result["detail"] = verdict or None
        result["version"] = data.get("client_version")
        result["code"] = None
        if state == "up" and age is not None and age <= 120:
            result["status"] = "up"
            result["live"] = True
        elif state == "up":
            result["status"] = "degraded"
            result["detail"] = f"状态文件 {age or '?'} 秒未更新"
        elif state == "unknown":
            result["status"] = "unknown"
        else:
            result["status"] = "down"
        result["age_s"] = age
        return result

    health_probe = probe_http(health, accept_any=accept_any) if health else {}
    liveness_url = service.get("liveness") or health
    # `edge add` writes the same URL for health and liveness, and wmsout used
    # to. Probing it twice added a request every 30s and doubled the log
    # noise for a service that was already answering.
    if liveness_url and liveness_url == health:
        live_probe = health_probe
    elif liveness_url:
        live_probe = probe_http(liveness_url, accept_any=accept_any)
    else:
        live_probe = health_probe

    if not health and not liveness_url:
        tcp = probe_tcp(service.get("port"))
        result["live"] = bool(tcp.get("reached"))
        result["latency_ms"] = tcp.get("ms")
        result["status"] = "up" if tcp.get("reached") else "down"
        result["detail"] = "TCP 端口可连接" if tcp.get("reached") else tcp.get("error")
        return result

    live_ok = bool(live_probe.get("reached") and (live_probe.get("code") or 0) < 500)
    healthy = bool(health_probe.get("ok"))
    if accept_any and health_probe.get("reached") and (health_probe.get("code") or 0) < 500:
        healthy = True

    result["live"] = live_ok
    result["code"] = health_probe.get("code") or live_probe.get("code")
    result["latency_ms"] = health_probe.get("ms") if health_probe.get("ms") is not None else live_probe.get("ms")

    if not live_ok:
        result["status"] = "down"
        result["detail"] = live_probe.get("error") or health_probe.get("error") or "不可达"
    elif healthy:
        result["status"] = "up"
        health_data = health_probe.get("data")
        detail = _detail_from(health_data)
        if accept_any and result["code"] == 404:
            detail = "监听正常"
        # A source-dashboard share can disappear without the app being unhealthy:
        # users cannot fix it and the app already hides the affected content.
        # Keep compatibility with older CHX builds that still report shareIssue.
        share_only = (
            isinstance(health_data, dict)
            and bool(health_data.get("shareIssue"))
            and not health_data.get("failures")
        )
        if share_only:
            result["detail"] = None
        elif isinstance(health_data, dict):
            flag = str(health_data.get("status", "")).lower()
            if health_data.get("ok") is False or health_data.get("alive") is False or flag in ("partial", "degraded", "offline"):
                result["status"] = "degraded"
            result["detail"] = detail
        else:
            result["detail"] = detail
    else:
        result["status"] = "degraded"
        result["detail"] = (
            _detail_from(health_probe.get("data"))
            or health_probe.get("error")
            or (f"HTTP {health_probe.get('code')}" if health_probe.get("code") else "健康检查未通过")
        )

    version_url = service.get("version_url")
    version_data = None
    if version_url:
        if version_url == liveness_url:
            version_data = live_probe.get("data")
        elif version_url == health:
            version_data = health_probe.get("data")
        else:
            version_probe = probe_http(version_url, accept_any=True)
            version_data = version_probe.get("data")
    result["version"] = _version_from(version_data)
    return result


def system_snapshot() -> dict[str, Any]:
    mem_total = mem_available = swap_total = swap_free = 0
    try:
        with open("/proc/meminfo", encoding="ascii") as handle:
            for line in handle:
                key, _, rest = line.partition(":")
                fields = rest.split()
                if not fields:
                    continue
                try:
                    value = int(fields[0]) * 1024
                except ValueError:
                    continue
                if key == "MemTotal":
                    mem_total = value
                elif key == "MemAvailable":
                    mem_available = value
                elif key == "SwapTotal":
                    swap_total = value
                elif key == "SwapFree":
                    swap_free = value
    except (OSError, ValueError):
        pass
    used = max(0, mem_total - mem_available)
    swap_used = max(0, swap_total - swap_free)
    disk = shutil.disk_usage("/")
    inode_total = inode_free = 0
    try:
        statvfs = os.statvfs("/")
        inode_total = statvfs.f_files
        inode_free = statvfs.f_ffree
    except (OSError, ValueError):
        pass
    if inode_total <= 0 or inode_free < 0:
        inode_total = inode_free = 0
    inode_used = max(0, inode_total - inode_free)
    try:
        load = os.getloadavg() if hasattr(os, "getloadavg") else (0.0, 0.0, 0.0)
    except OSError:
        load = (0.0, 0.0, 0.0)
    try:
        uptime = float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError):
        uptime = 0.0
    return {
        # The status file is public: keep a friendly label, not the ECS hostname
        # or kernel build. Use EDGE_HOST_LABEL to override.
        "host": os.environ.get("EDGE_HOST_LABEL", "Araea ECS"),
        "cpu": os.cpu_count() or 1,
        "load1": round(load[0], 2),
        "load5": round(load[1], 2),
        "load15": round(load[2], 2),
        "uptime_s": int(uptime),
        "mem_total": mem_total,
        "mem_used": used,
        "mem_pct": round(100 * used / mem_total, 1) if mem_total else None,
        "swap_total": swap_total,
        "swap_used": swap_used,
        "swap_pct": round(100 * swap_used / swap_total, 1) if swap_total else None,
        "disk_total": disk.total,
        "disk_used": disk.used,
        "disk_free": disk.free,
        "disk_pct": round(100 * disk.used / disk.total, 1) if disk.total else None,
        "disk_inode_total": inode_total,
        "disk_inode_used": inode_used,
        "disk_inode_pct": round(100 * inode_used / inode_total, 1) if inode_total else None,
    }


def _percentile(values: list[float], fraction: float) -> float | None:
    """Nearest-rank percentile; enough for a 24-sample latency strip."""
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return round(ordered[index], 1)


# The guard's WAN counters are cumulative for the current SSH session. A
# reconnect resets them; keep the previous sample outside the public status
# document so a reset never turns into a huge negative rate.
TUNNEL_RATE_FILE = STATE_DIR / "tunnel-rate.json"


def _tunnel_detail(item: dict[str, Any], now: float) -> dict[str, Any]:
    """Keep only the guard fields that are useful to an operator."""
    def integer(key: str) -> int | None:
        value = item.get(key)
        return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    checked = item.get("epoch")
    return {
        "port": integer("port"),
        "state": str(item.get("state", "unknown")).lower(),
        "verdict": item.get("verdict") or None,
        "lastrcv_ms": integer("lastrcv_ms"),
        "notsent": integer("notsent"),
        "backoff_exp": integer("backoff_exp"),
        "wan_rx_bytes": integer("wan_rx_bytes"),
        "wan_acked_bytes": integer("wan_acked_bytes"),
        "checked_at": item.get("checked_at") or None,
        "age_s": max(0, int(now - checked)) if isinstance(checked, (int, float)) else None,
    }


def _tunnel_rates(primary: dict[str, Any], backup: dict[str, Any], now: float) -> dict[str, Any]:
    """Byte rates from adjacent 30-second collector samples."""
    state = load_json(TUNNEL_RATE_FILE, {}) or {}
    next_state: dict[str, Any] = {}
    result: dict[str, Any] = {}

    for name, item in (("primary", primary), ("backup", backup)):
        rx = item.get("wan_rx_bytes")
        ack = item.get("wan_acked_bytes")
        if not isinstance(rx, (int, float)) or isinstance(rx, bool):
            rx = None
        if not isinstance(ack, (int, float)) or isinstance(ack, bool):
            ack = None
        previous = state.get(name) if isinstance(state.get(name), dict) else None
        rx_bps = tx_bps = None
        if previous and rx is not None and ack is not None:
            dt = now - float(previous.get("t") or 0)
            if 1.0 <= dt <= 300.0:
                prev_rx = previous.get("rx")
                prev_ack = previous.get("ack")
                if isinstance(prev_rx, (int, float)) and rx >= prev_rx:
                    rx_bps = round((rx - prev_rx) / dt, 1)
                if isinstance(prev_ack, (int, float)) and ack >= prev_ack:
                    tx_bps = round((ack - prev_ack) / dt, 1)
        if rx is not None and ack is not None:
            next_state[name] = {"t": round(now, 1), "rx": rx, "ack": ack}
        result[name] = {
            "rx_bps": rx_bps,
            "tx_bps": tx_bps,
            "rx_bytes": rx,
            "tx_bytes": ack,
        }

    if next_state:
        write_json(TUNNEL_RATE_FILE, next_state, mode=0o600)
    return result


def tunnel_snapshot() -> dict[str, Any]:
    primary = load_json(Path("/var/lib/wmslink/status.json"), {}) or {}
    backup = load_json(Path("/var/lib/wmslink/relay-backup.json"), {}) or {}
    now = time.time()
    primary_state = str(primary.get("state", "unknown")).lower()
    backup_state = str(backup.get("state", "unknown")).lower()
    checked = primary.get("epoch")
    age = int(now - checked) if isinstance(checked, (int, float)) else None
    if primary_state == "up" and (age is None or age <= 120):
        state = "up"
    elif primary_state == "up":
        state = "degraded"
    elif backup_state == "up":
        state = "degraded"
    elif primary_state == "unknown" and backup_state == "unknown":
        state = "unknown"
    else:
        state = "down"
    primary_detail = _tunnel_detail(primary, now)
    backup_detail = _tunnel_detail(backup, now)
    rates = _tunnel_rates(primary, backup, now)
    return {
        "state": state,
        "primary": primary_state,
        "backup": backup_state,
        "age_s": age,
        "verdict": primary.get("verdict") or ("状态文件超过 120 秒未更新" if state == "degraded" and primary_state == "up" else None),
        "intranet": primary.get("intranet") or None,
        # The Windows backup still polls the update mirror, so it is the
        # only side that carries a fleet version. Show it when the primary
        # (SFT1200) has no client manifest of its own.
        "client_version": primary.get("client_version") or backup.get("client_version") or None,
        "client_last_report_age_s": (
            primary.get("client_last_report_age_s")
            if primary.get("client_last_report_age_s") is not None
            else backup.get("client_last_report_age_s")
        ),
        "uptime_24h": primary.get("uptime_24h") or None,
        "checked_at": primary.get("checked_at") or None,
        "primary_detail": primary_detail,
        "backup_detail": backup_detail,
        "traffic": {
            "primary": rates["primary"],
            "backup": rates["backup"],
            "sampled_at": int(now),
        },
    }


def update_uptime(results: list[dict[str, Any]], now: float) -> tuple[int, int]:
    state_path = STATE_DIR / "uptime.json"
    state = load_json(state_path, {"hours": {}}) or {"hours": {}}
    hours = state.setdefault("hours", {})
    recent = state.setdefault("recent", {})
    hour = int(now // 3600)
    for key in list(hours):
        try:
            if int(key) < hour - (UPTIME_HOURS - 1):
                del hours[key]
        except ValueError:
            del hours[key]

    for service in results:
        sid = service["id"]
        bucket = hours.setdefault(str(hour), {}).setdefault(sid, [0, 0, 0.0, 0])
        if not isinstance(bucket, list) or len(bucket) < 2:
            bucket = [0, 0, 0.0, 0]
            hours[str(hour)][sid] = bucket
        elif len(bucket) < 4:
            bucket.extend([0] * (4 - len(bucket)))
        bucket[1] += 1
        if service.get("status") in ("up", "degraded"):
            bucket[0] += 1
        latency = service.get("latency_ms")
        if isinstance(latency, (int, float)) and not isinstance(latency, bool):
            bucket[2] += float(latency)
            bucket[3] += 1
        samples = recent.get(sid)
        if not isinstance(samples, list):
            samples = []
        if isinstance(latency, (int, float)) and not isinstance(latency, bool):
            samples.append(round(float(latency), 1))
        recent[sid] = samples[-24:]

    aggregate_up = aggregate_total = 0
    for service in results:
        sid = service["id"]
        buckets: list[int | None] = []
        latency_buckets: list[float | None] = []
        total_up = total = 0
        latency_sum = 0.0
        latency_count = 0
        for h in range(hour - (UPTIME_HOURS - 1), hour + 1):
            entry = hours.get(str(h), {})
            item = entry.get(sid) if isinstance(entry, dict) else None
            if isinstance(item, list) and len(item) >= 2 and item[1]:
                buckets.append(round(100 * item[0] / item[1]))
                total_up += item[0]
                total += item[1]
            else:
                buckets.append(None)
            if isinstance(item, list) and len(item) >= 4 and item[3]:
                latency_buckets.append(round(item[2] / item[3], 1))
                latency_sum += float(item[2])
                latency_count += int(item[3])
            else:
                latency_buckets.append(None)
        service["uptime_buckets"] = buckets
        service["uptime_24h"] = round(100 * total_up / total, 1) if total else None
        service["latency_buckets"] = latency_buckets
        service["latency_24h_ms"] = round(latency_sum / latency_count, 1) if latency_count else None
        samples = [float(value) for value in (recent.get(sid) or []) if isinstance(value, (int, float))]
        service["latency_recent"] = samples[-24:]
        service["latency_p95_ms"] = _percentile(samples, 0.95) if samples else None
        service["uptime_reference_at"] = int(now)
        aggregate_up += total_up
        aggregate_total += total
    live_ids = {str(service["id"]) for service in results}
    for sid in list(recent):
        if sid not in live_ids:
            del recent[sid]
    write_json(state_path, state, mode=0o600)
    return aggregate_up, aggregate_total


def update_stability(results: list[dict[str, Any]], now: float) -> None:
    """Remember when each service last changed state.

    The ring already answers "how available was it"; this answers "how long
    has it been like this", which is the more useful next question for an
    operator. State lives outside the public document and is pruned when a
    service is removed.
    """
    state_path = STATE_DIR / "stability.json"
    state = load_json(state_path, {"services": {}}) or {"services": {}}
    services = state.setdefault("services", {})
    changed = False
    for service in results:
        sid = service["id"]
        status = str(service.get("status") or "unknown")
        item = services.get(sid)
        if not isinstance(item, dict) or item.get("status") != status:
            started_at = service.get("unit_started_at")
            since = int(started_at) if isinstance(started_at, (int, float)) and started_at <= now else int(now)
            item = {"status": status, "since": since}
            services[sid] = item
            changed = True
        since = int(item.get("since") or now)
        service["state_since"] = since
        service["state_age_s"] = max(0, int(now) - since)
    live_ids = {str(service["id"]) for service in results}
    for sid in list(services):
        if sid not in live_ids:
            del services[sid]
            changed = True
    if changed or not state_path.exists():
        write_json(state_path, state, mode=0o600)


def backup_snapshot(units: dict[str, dict[str, str]]) -> dict[str, Any]:
    """Expose freshness, never archive names, to the public status file."""
    timer_active = unit_active(units.get("edge-backup.timer", {}))
    fields = units.get("edge-backup.service", {})
    last_result = fields.get("Result") or None
    raw_exit = fields.get("ExecMainStatus", "")
    last_exit = int(raw_exit) if raw_exit.isdigit() else None
    archives: list[Path] = []
    try:
        archives = sorted(BACKUP_DIR.glob("edge-*.tar.zst"), key=lambda path: path.stat().st_mtime, reverse=True)
    except OSError:
        pass
    last_at = None
    last_size = None
    last_age_s = None
    if archives:
        try:
            stat = archives[0].stat()
            last_at = int(stat.st_mtime)
            last_size = stat.st_size
            last_age_s = max(0, int(time.time() - stat.st_mtime))
        except OSError:
            pass
    return {
        "count": len(archives),
        "last_at": last_at,
        "last_age_s": last_age_s,
        "last_size": last_size,
        "timer_active": timer_active,
        "last_result": last_result,
        "last_exit": last_exit,
    }


def handle_restarts(results: list[dict[str, Any]], now: float) -> None:
    state_path = STATE_DIR / "restart.json"
    state = load_json(state_path, {"failures": {}, "last": {}}) or {"failures": {}, "last": {}}
    failures = state.setdefault("failures", {})
    last = state.setdefault("last", {})
    changed = False
    for service in results:
        sid = service["id"]
        if service.get("live"):
            if failures.get(sid):
                failures[sid] = 0
                changed = True
            continue
        if not service.get("restart") or not service.get("unit"):
            continue
        failures[sid] = int(failures.get(sid, 0)) + 1
        changed = True
        if failures[sid] >= RESTART_AFTER and now - float(last.get(sid, 0)) > RESTART_COOLDOWN:
            unit = service["unit"]
            ok, error = systemctl_restart(unit)
            last[sid] = now
            failures[sid] = 0
            service["restarted_at"] = now_iso(now)
            service["restart_error"] = error or None
            log(f"restart {unit}: {'ok' if ok else 'failed'} {error}".strip())
    if changed:
        write_json(state_path, state, mode=0o600)


def collect(*, write: bool = False, restart: bool = False) -> dict[str, Any]:
    started = time.perf_counter()
    now = time.time()
    services = load_services()
    names = [s["unit"] for s in services if s.get("unit")]
    units = unit_snapshot([*names, "caddy.service", "edge-backup.timer", "edge-backup.service"])
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(services)))) as pool:
        results = list(pool.map(lambda service: probe_service(service, units), services))

    uptime_up, uptime_total = update_uptime(results, now)
    update_stability(results, now)
    if restart:
        handle_restarts(results, now)

    ip = public_ip()
    for service in results:
        url = service.get("url")
        if isinstance(url, str):
            service["url"] = url.replace("{public_ip}", ip)

    caddy_active = unit_active(units.get("caddy.service", {}))
    tls = probe_tls(ip)
    caddy = {
        "active": caddy_active,
        "version": caddy_version(),
        "status": "up" if caddy_active and tls.get("ok") else ("degraded" if caddy_active else "down"),
        "h3_listener": h3_listener(),
        "tls": tls.get("tls"),
        "cipher": tls.get("cipher"),
        "alt_svc": tls.get("alt_svc"),
        "cert_not_after": tls.get("cert_not_after"),
        "cert_days": tls.get("cert_days"),
        "cert_issuer": tls.get("cert_issuer"),
        "probe_ms": tls.get("ms"),
        "error": tls.get("error"),
    }
    system = system_snapshot()
    tunnel = tunnel_snapshot()
    backup = backup_snapshot(units)
    latencies = [item["latency_ms"] for item in results if isinstance(item.get("latency_ms"), (int, float))]

    counts = {"up": 0, "degraded": 0, "down": 0, "unknown": 0}
    warnings: list[str] = []
    for service in results:
        counts[service.get("status", "unknown")] = counts.get(service.get("status", "unknown"), 0) + 1
        if service.get("status") == "down":
            warnings.append(f"{service['name']} 不可达")
        elif service.get("status") == "degraded":
            warnings.append(f"{service['name']} 降级：{service.get('detail') or '健康检查未通过'}")
    if caddy.get("status") != "up":
        warnings.append(f"Caddy {caddy.get('status')}：{caddy.get('error') or 'TLS 探测失败'}")
    if caddy.get("cert_days") is not None:
        # This deployment uses a 6-day short-lived IP certificate; a 14-day
        # threshold would warn permanently. Only flag a real renewal failure.
        threshold = 2 if caddy["cert_days"] <= 7 else 14
        if caddy["cert_days"] < threshold:
            warnings.append(f"证书仅剩 {caddy['cert_days']:.1f} 天，自动续期可能未生效")
    if system.get("disk_pct") is not None and system["disk_pct"] >= 85:
        warnings.append(f"磁盘使用率 {system['disk_pct']}%")
    if system.get("mem_pct") is not None and system["mem_pct"] >= 92:
        warnings.append(f"内存使用率 {system['mem_pct']}%")
    if tunnel.get("state") == "down":
        warnings.append("WMS 主备隧道都离线")
    if backup.get("last_result") not in (None, "success"):
        warnings.append(f"最近一次备份失败（{backup.get('last_result')}，退出码 {backup.get('last_exit')}）")
    elif backup.get("timer_active") is False:
        warnings.append("备份定时器未启用")
    elif backup.get("last_age_s") is None:
        warnings.append("尚无备份归档")
    elif backup["last_age_s"] > 48 * 3600:
        warnings.append(f"最近备份已 {backup['last_age_s'] // 3600} 小时前")

    status = {
        "schema": 4,
        "ok": caddy.get("status") == "up" and counts.get("down", 0) == 0,
        "generated_at": int(now),
        "generated_at_iso": now_iso(now),
        "collector": {
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "probes": len(results),
            "schema": 4,
        },
        "edge": {
            "version": VERSION,
            "public_ip": ip,
            "host": system.get("host"),
            "config": str(ENV_FILE),
        },
        "summary": {
            "total": len(results),
            "up": counts.get("up", 0),
            "degraded": counts.get("degraded", 0),
            "down": counts.get("down", 0),
            "unknown": counts.get("unknown", 0),
            "availability_24h": round(100 * uptime_up / uptime_total, 1) if uptime_total else None,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        },
        "backup": backup,
        "services": results,
        "caddy": caddy,
        "system": system,
        "tunnel": tunnel,
        "warnings": warnings,
    }
    if write:
        from . import render, view

        HUB_DIR.mkdir(parents=True, exist_ok=True)
        public = view.build_view(status)
        atomic_write(HUB_DIR / "status.json", json.dumps(public, ensure_ascii=False, separators=(",", ":")) + "\n", mode=0o644)
        # Render the single-file page from the same document so first paint
        # already carries live data. A missing shell (unit tests, dev trees)
        # must never break status collection.
        try:
            render.write_page(HUB_DIR, public)
        except Exception as exc:  # noqa: BLE001 - keep the collector resilient
            log(f"hub render skipped: {type(exc).__name__}: {exc}")
    return status
