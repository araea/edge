"""Deterministic raw collector document used to render the checked-in demo page.

`npm run build` renders hub/index.html from this snapshot so the build output is
reproducible and the committed page always exercises every UI component. The
server replaces it with live data on the first collector tick (and install.sh
runs a render immediately after copying the hub).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

AT = int(datetime(2026, 12, 28, 22, 0, 2, tzinfo=timezone(timedelta(hours=8))).timestamp())
REPORT_AT = "2026-12-28 21:58:10"
VERDICT = "隧道在线（正在传输数据：下行 +8172208/轮，本轮跳过探测）"


def _buckets(*overrides: tuple[int, int | float]) -> list[int]:
    values: list[int] = [100] * 24
    for index, value in overrides:
        values[index] = value
    return values


def _recent(values: list[float]) -> list[float]:
    return (values * (24 // len(values) + 1))[:24]


def demo_status(version: str = "3.0.0") -> dict:
    return {
        "schema": 4,
        "ok": True,
        "generated_at": AT,
        "generated_at_iso": "2026-12-28T22:00:02+0800",
        "collector": {"duration_ms": 116.2, "probes": 5, "schema": 4},
        "edge": {"version": version, "public_ip": "120.26.241.127", "host": "Araea ECS", "config": "/etc/caddy/edge.env"},
        "summary": {"total": 5, "up": 5, "degraded": 0, "down": 0, "unknown": 0, "availability_24h": 99.9, "avg_latency_ms": 3.3},
        "backup": {"count": 26, "last_at": AT - 65520, "last_age_s": 65520, "last_size": 5242880, "timer_active": True, "last_result": "success", "last_exit": 0},
        "services": [
            {
                "id": "hub", "name": "服务台", "desc": "服务目录、链路与系统状态，一页看完。", "url": "/", "path": "/",
                "kind": "directory", "icon": "hub", "unit": None, "restart": False, "public": True, "auth": False,
                "checked": True, "status": "up", "code": 200, "latency_ms": 0.0, "version": version, "detail": "静态目录",
                "live": True, "unit_active": None, "unit_started_at": None, "state_since": AT - 17 * 86400,
                "state_age_s": 17 * 86400, "uptime_buckets": _buckets(), "uptime_24h": 100.0,
                "latency_buckets": [0.0] * 24, "latency_24h_ms": 0.0, "latency_recent": [0.0] * 24,
                "latency_p95_ms": 0.0, "uptime_reference_at": AT,
            },
            {
                "id": "chx", "name": "CHX · 总装驾驶舱", "desc": "实时班次产量、白夜班对比、车型投产与运营预警。",
                "url": "/chx/", "path": "/chx/", "kind": "web", "icon": "chx", "unit": "chx-cockpit.service",
                "restart": True, "public": True, "auth": False, "checked": True, "status": "up", "code": 200,
                "latency_ms": 5.2, "version": "18.0.0", "detail": "ok", "live": True, "unit_active": True,
                "unit_started_at": AT - 23 * 3600, "state_since": AT - 23 * 3600, "state_age_s": 23 * 3600,
                "uptime_buckets": _buckets(), "uptime_24h": 100.0,
                "latency_buckets": [5.1] * 24, "latency_24h_ms": 5.1,
                "latency_recent": _recent([4.8, 5.1, 5.4, 5.0, 5.6, 4.9, 5.3, 5.2]), "latency_p95_ms": 5.8,
                "uptime_reference_at": AT,
            },
            {
                "id": "yuantian", "name": "远天 · 排序台", "desc": "生产日 → 周期 → 部位 → 序 → 看板，现场核对与纸单导出。",
                "url": "/yuantian/", "path": "/yuantian/", "kind": "web", "icon": "yuantian",
                "unit": "yuantian.service", "restart": True, "public": True, "auth": False, "checked": True,
                "status": "up", "code": 200, "latency_ms": 5.1, "version": "02df351e", "detail": "ok", "live": True,
                "unit_active": True, "unit_started_at": AT - 54 * 60, "state_since": AT - 54 * 60,
                "state_age_s": 54 * 60, "uptime_buckets": _buckets((11, 99)), "uptime_24h": 99.9,
                "latency_buckets": [4.9] * 24, "latency_24h_ms": 4.9,
                "latency_recent": _recent([5.4, 4.7, 5.0, 5.5, 4.8, 5.2, 4.9, 5.1]), "latency_p95_ms": 5.6,
                "uptime_reference_at": AT,
            },
            {
                "id": "wmslink", "name": "WMS · 内网转接", "desc": "仓库内网看板与出库单，经 SSH 反向隧道转出。",
                "url": "https://120.26.241.127:8443/", "path": None, "kind": "relay", "icon": "relay", "unit": None,
                "restart": False, "public": False, "auth": False, "checked": True, "status": "up", "code": None,
                "latency_ms": None, "version": None, "detail": VERDICT, "live": True, "unit_active": None,
                "unit_started_at": None, "state_since": AT - 20 * 60, "state_age_s": 20 * 60,
                "uptime_buckets": _buckets((3, 98), (12, 99), (13, 99), (14, 99)), "uptime_24h": 99.4,
                "latency_buckets": [None] * 24, "latency_24h_ms": None, "latency_recent": [],
                "latency_p95_ms": None, "uptime_reference_at": AT, "age_s": 41,
            },
            {
                "id": "wmsout", "name": "WMS · 直连出库", "desc": "Go 出库服务，复用同一条内网隧道，供机器人与脚本调用。",
                "url": None, "path": None, "kind": "api", "icon": "outbox", "unit": "wmsout.service",
                "restart": True, "public": False, "auth": False, "checked": True, "status": "up", "code": 200,
                "latency_ms": 2.8, "version": "v1.8.0", "detail": "监听正常", "live": True, "unit_active": True,
                "unit_started_at": AT - 20 * 86400, "state_since": AT - 20 * 86400, "state_age_s": 20 * 86400,
                "uptime_buckets": _buckets(), "uptime_24h": 100.0,
                "latency_buckets": [2.9] * 24, "latency_24h_ms": 2.9,
                "latency_recent": _recent([2.6, 3.0, 2.7, 2.9, 2.5, 2.8, 3.1, 2.8]), "latency_p95_ms": 3.1,
                "uptime_reference_at": AT,
            },
        ],
        "caddy": {
            "active": True, "version": "v2.11.9", "status": "up", "h3_listener": True, "tls": "TLSv1.3",
            "cipher": "TLS_AES_128_GCM_SHA256", "alt_svc": 'h3=":443"; ma=2592000', "cert_not_after": "Jan  2 04:20:00 2027 GMT",
            "cert_days": 4.3, "cert_issuer": "Let's Encrypt", "probe_ms": 67.4, "error": None,
        },
        "system": {
            "host": "Araea ECS", "cpu": 2, "load1": 0.56, "load5": 0.27, "load15": 0.13,
            "uptime_s": 22 * 86400 + 6 * 3600, "mem_total": 1830682624, "mem_used": 544325632, "mem_pct": 30.0,
            "swap_total": 0, "swap_used": 0, "swap_pct": 0.0, "disk_total": 42000000000,
            "disk_used": 4000000000, "disk_free": 32641751244, "disk_pct": 18.0, "disk_inode_total": 6553600,
            "disk_inode_used": 196608, "disk_inode_pct": 3.0,
        },
        "tunnel": {
            "state": "up", "primary": "up", "backup": "up", "age_s": 41, "verdict": VERDICT, "intranet": VERDICT,
            "client_version": "v1.5.8", "client_last_report_age_s": 120, "uptime_24h": "100.0%",
            "checked_at": REPORT_AT, "primary_detail": {"port": 9090, "state": "up"},
            "backup_detail": {"port": 9080, "state": "up"},
            "traffic": {
                "primary": {"rx_bps": 17817.6, "tx_bps": 458.0, "rx_bytes": 8172208, "tx_bytes": 214016},
                "backup": {"rx_bps": None, "tx_bps": None, "rx_bytes": None, "tx_bytes": None},
                "sampled_at": AT,
            },
        },
        "warnings": [],
    }
