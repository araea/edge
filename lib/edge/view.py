"""View model for the service hub (schema 5).

The collector produces one compact, display-ready document per sweep. Both
the server-side renderer (`render.py`) and the tiny client patcher
(`hub-src/app.js`) consume exactly this structure, so formatting rules live
in one place and the browser never computes labels, tones or SVG geometry.

`build_view(raw)` takes the in-memory collector document (`collect()` in
status.py) and returns the public view model written to /var/www/hub/status.json.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any

VIEW_SCHEMA = 5
TZ = timezone(timedelta(hours=8))

ICONS = {"hub", "chx", "yuantian", "relay", "outbox", "globe"}
STATUS_META = {
    "up": ("在线", "success"),
    "degraded": ("降级", "warning"),
    "down": ("离线", "danger"),
    "unknown": ("未知", "neutral"),
}
TUNNEL_META = {
    "up": ("在线", "success"),
    "degraded": ("备用", "warning"),
    "down": ("中断", "danger"),
    "unknown": ("未知", "neutral"),
}
STATE_TONE = {"up": "success", "degraded": "warning", "down": "danger", "unknown": "neutral"}


# ------------------------------------------------------------------ formatting

def num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def num_text(value: float | int) -> str:
    """Render a ring value without a trailing .0 (100 → '100', 99.4 → '99.4')."""
    return f"{value:g}"


def fmt_clock(ts: float) -> str:
    return datetime.fromtimestamp(ts, TZ).strftime("%H:%M:%S")


def fmt_datetime(ts: float) -> str:
    return datetime.fromtimestamp(ts, TZ).strftime("%m/%d %H:%M")


def fmt_hour(ts: float) -> str:
    return datetime.fromtimestamp(ts, TZ).strftime("%H")


def latency_text(value: Any) -> str:
    ms = num(value)
    if ms is None:
        return "—"
    if ms >= 1000:
        return f"{ms / 1000:.2f} s"
    return f"{ms:.1f} ms"


def pct_text(value: Any) -> str:
    pct = num(value)
    return "—" if pct is None else f"{pct:.1f}%"


def version_text(value: Any) -> str:
    if value is None or value == "":
        return "—"
    text = str(value)
    return f"{text[:17]}…" if len(text) > 18 else text


def full_version(value: Any) -> str:
    return "" if value is None or value == "" else str(value)


def duration(seconds: Any) -> str:
    value = num(seconds)
    if value is None or value < 0:
        return "—"
    days = int(value // 86400)
    hours = int((value % 86400) // 3600)
    minutes = int((value % 3600) // 60)
    if days > 0:
        return f"{days} 天 {hours} 小时"
    if hours > 0:
        return f"{hours} 小时 {minutes} 分"
    return f"{minutes} 分"


def age_text(seconds: Any) -> str:
    value = num(seconds)
    if value is None or value < 0:
        return "—"
    if value < 5:
        return "刚刚"
    if value < 60:
        return f"{round(value)} 秒前"
    if value < 3600:
        return f"{round(value / 60)} 分钟前"
    if value < 86400:
        return f"{value / 3600:.1f} 小时前"
    return f"{value / 86400:.1f} 天前"


def short_age(seconds: Any) -> str:
    value = num(seconds)
    if value is None or value < 0:
        return "—"
    if value < 60:
        return f"{round(value)} 秒"
    if value < 3600:
        return f"{round(value / 60)} 分钟"
    if value < 86400:
        return f"{value / 3600:.1f} 小时"
    return f"{value / 86400:.1f} 天"


def compact_duration(seconds: Any) -> str:
    value = num(seconds)
    if value is None or value < 0:
        return "—"
    if value < 60:
        return "刚刚"
    if value < 3600:
        return f"{max(1, round(value / 60))} 分钟"
    if value < 86400:
        return f"{int(value // 3600)} 小时"
    days = int(value // 86400)
    return f"{days} 天" if days < 100 else f"{days // 30} 个月"


def bytes_text(value: Any) -> str:
    size = num(value)
    if size is None or size <= 0:
        return "—"
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    index = 0
    number = size
    while number >= 1024 and index < len(units) - 1:
        number /= 1024
        index += 1
    return f"{number:.1f} {units[index]}" if index else f"{number:.0f} B"


def rate_text(value: Any) -> str:
    rate = num(value)
    if rate is None or rate < 0:
        return "—"
    if rate < 1024:
        return f"{round(rate)} B/s"
    return f"{bytes_text(rate)}/s"


def tone_for_pct(value: float | None, warn: float, bad: float) -> str:
    if value is None:
        return "neutral"
    if value >= bad:
        return "danger"
    if value >= warn:
        return "warning"
    return "neutral"


def clamp_pct(value: float | None) -> float:
    if value is None:
        return 0.0
    return max(0.0, min(100.0, value))


# ------------------------------------------------------------------ derivation

def overall_state(summary: dict[str, Any], total: int) -> str:
    if total <= 0:
        return "unknown"
    if (num(summary.get("down")) or 0) > 0:
        return "down"
    if (num(summary.get("degraded")) or 0) > 0:
        return "degraded"
    if (num(summary.get("unknown")) or 0) > 0:
        return "unknown"
    return "up" if (num(summary.get("up")) or 0) >= total else "degraded"


def overall_label(state: str, summary: dict[str, Any], total: int) -> str:
    if state == "down":
        return f"{int(num(summary.get('down')) or 0)} 项离线"
    if state == "degraded":
        return f"{int(num(summary.get('degraded')) or 0)} 项降级"
    if state == "unknown":
        unknown = int(num(summary.get("unknown")) or 0)
        return f"{unknown} 项未知" if unknown > 0 else "尚无服务"
    return "全部在线"


def short_name(service: dict[str, Any]) -> str:
    name = str(service.get("name") or service.get("id") or "").strip()
    return name.split("·")[0].strip() or name or "—"


def extreme_service(services: list[dict[str, Any]], key: str, mode: str = "max") -> tuple[dict[str, Any], float] | None:
    best: tuple[dict[str, Any], float] | None = None
    for service in services:
        value = num(service.get(key))
        if value is None:
            continue
        if best is None or (mode == "max" and value > best[1]) or (mode == "min" and value < best[1]):
            best = (service, value)
    return best


def spark_path(buckets: Any) -> str | None:
    if not isinstance(buckets, list) or len(buckets) < 2:
        return None
    values = [num(v) for v in buckets]
    points = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(points) < 2:
        return None
    lows = [v for _, v in points]
    low, high = min(lows), max(lows)
    flat = high == low
    span = (high - low) or 1.0
    last = max(1, len(values) - 1)
    out = []
    for order, (index, value) in enumerate(points):
        x = 1 + (index / last) * 44
        y = 7.5 if flat else 13.5 - ((value - low) / span) * 12
        out.append(f"{'M' if order == 0 else 'L'}{x:.1f} {y:.1f}")
    return " ".join(out)


def bucket_codes(values: Any) -> str:
    """24-slot availability ring as compact level codes: g / w / b / e."""
    raw = values if isinstance(values, list) else []
    codes = []
    for index in range(24):
        value = num(raw[index]) if index < len(raw) else None
        if value is None:
            codes.append("e")
        elif value >= 90:
            codes.append("g")
        elif value >= 60:
            codes.append("w")
        else:
            codes.append("b")
    return "".join(codes)


def state_note(service: dict[str, Any]) -> tuple[str, str]:
    if service.get("unit_active") is False:
        return "unit 未运行", "danger"
    status = str(service.get("status") or "unknown")
    age = num(service.get("state_age_s"))
    if age is not None:
        if status == "up":
            return ("刚刚恢复" if age < 60 else f"稳定 {compact_duration(age)}"), "neutral"
        if status == "degraded":
            return ("刚刚降级" if age < 60 else f"持续 {compact_duration(age)}"), "warning"
        if status == "down":
            return ("刚刚离线" if age < 60 else f"持续 {compact_duration(age)}"), "danger"
        return ("刚刚变化" if age < 60 else f"持续 {compact_duration(age)}"), "neutral"
    if service.get("id") == "hub":
        return "静态页面", "neutral"
    if service.get("unit_active") is True:
        return "unit 运行中", "success"
    if service.get("kind") == "relay":
        return "外部链路", "neutral"
    return "", "neutral"


def note_title(service: dict[str, Any]) -> str:
    unit = service.get("unit")
    if not unit:
        return "外部隧道链路" if service.get("kind") == "relay" else ""
    if service.get("unit_active") is True:
        active = "运行中"
    elif service.get("unit_active") is False:
        active = "未运行"
    else:
        active = "状态未知"
    return f"{unit} · {active}"


def service_action(service: dict[str, Any]) -> str:
    if not service.get("url"):
        return "仅 API"
    if service.get("id") == "hub":
        return "当前页"
    if service.get("auth"):
        return "需登录"
    if service.get("public") is False:
        return "需凭据"
    return "打开"


def service_path_label(service: dict[str, Any]) -> str:
    if service.get("path"):
        return str(service["path"])
    url = service.get("url")
    if url:
        match = re.search(r"^[a-z]+://[^/]+(:[0-9]+)?(/.*)?$", str(url))
        if match:
            if match.group(1):
                return match.group(1)
            if match.group(2) and match.group(2) != "/":
                return match.group(2)
    return "API" if service.get("kind") == "api" else ""


def parse_tunnel_uptime(value: Any) -> float | None:
    if not isinstance(value, str):
        return None
    match = re.search(r"(\d+(?:\.\d+)?)%", value)
    return float(match.group(1)) if match else None


def _iso_clock(value: Any) -> str:
    return str(value) if isinstance(value, str) else ""


def _service_view(service: dict[str, Any], at: float) -> dict[str, Any]:
    state = str(service.get("status") or "unknown")
    label, tone = STATUS_META.get(state, STATUS_META["unknown"])
    name = service.get("name") or service.get("id") or ""
    desc = service.get("desc") or ""
    path = service_path_label(service)
    action = service_action(service)
    version = version_text(service.get("version"))
    latency = latency_text(service.get("latency_ms"))
    uptime = pct_text(service.get("uptime_24h"))
    note, note_tone = state_note(service)
    detail = service.get("detail") if state in ("degraded", "down") else None
    recent = service.get("latency_recent") if isinstance(service.get("latency_recent"), list) else None
    latency_ms = num(service.get("latency_ms"))
    spark_data = None if (state == "down" or latency_ms is None) else (recent if recent and len(recent) >= 2 else service.get("latency_buckets"))
    spark = spark_path(spark_data)
    avg24 = latency_text(service.get("latency_24h_ms"))
    p95 = latency_text(service.get("latency_p95_ms"))
    latency_title = (
        f"最近 {len(recent)} 次探测 · p95 {p95} · 24h 平均 {avg24}"
        if recent and len(recent) >= 2
        else f"p95 {p95} · 24h 平均 {avg24}"
    )
    if latency_ms is None and not recent:
        latency_title = ""
    uptime_24h = num(service.get("uptime_24h"))
    uptime_title = f"过去 24 小时可用率 {uptime}" if uptime_24h is not None else "过去 24 小时暂无完整数据"
    buckets = bucket_codes(service.get("uptime_buckets"))
    label_parts = [name, label]
    if desc:
        label_parts.append(desc.rstrip("。.;；!！"))
    if path:
        label_parts.append(f"路径 {path}")
    if detail:
        label_parts.append(str(detail))
    if note:
        label_parts.append(note)
    if latency != "—":
        label_parts.append(f"延迟 {latency}")
    if uptime != "—":
        label_parts.append(f"24 小时可用率 {uptime}")
    if version != "—":
        label_parts.append(f"版本 {version}")
    label_parts.append("打开链接" if action == "打开" else action)
    raw_version = full_version(service.get("version"))
    icon = service.get("icon") if service.get("icon") in ICONS else "globe"
    return {
        "id": service.get("id"),
        "name": name,
        "desc": desc,
        "path": path,
        "url": service.get("url"),
        "status": state,
        "status_text": label,
        "tone": tone,
        "state_note": note,
        "state_note_tone": note_tone,
        "note_title": note_title(service),
        "latency_text": latency,
        "latency_title": latency_title,
        "spark": spark,
        "uptime_text": uptime,
        "uptime_title": uptime_title,
        "buckets": buckets,
        "version_text": version,
        "version_title": raw_version,
        "action": action,
        "aria_label": "，".join(label_parts),
        "icon": icon,
        "kind": str(service.get("kind") or "web"),
        "is_static": not service.get("url"),
        "current": service.get("id") == "hub" and bool(service.get("url")),
        "detail": str(detail) if detail else None,
    }


def _stats_view(raw: dict[str, Any], services: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summary = raw.get("summary") or {}
    stats: list[dict[str, Any]] = []

    availability = num(summary.get("availability_24h"))
    if availability is None:
        values = [v for v in (num(s.get("uptime_24h")) for s in services) if v is not None]
        availability = sum(values) / len(values) if values else None
    worst = extreme_service(services, "uptime_24h", "min")
    stats.append({
        "key": "availability",
        "label": "24h 可用率",
        "value": pct_text(availability),
        "note": f"最低 {short_name(worst[0])} {pct_text(worst[1])}" if worst else "等待采集",
        "tone": "danger" if availability is not None and availability < 95 else "warning" if availability is not None and availability < 99 else "neutral",
        "title": "过去 24 小时加权可用率",
    })

    latencies = [v for v in (num(s.get("latency_ms")) for s in services) if v is not None]
    average = sum(latencies) / len(latencies) if latencies else None
    slowest = extreme_service(services, "latency_ms", "max")
    stats.append({
        "key": "latency",
        "label": "平均延迟",
        "value": latency_text(average),
        "note": f"最慢 {short_name(slowest[0])} {latency_text(slowest[1])}" if slowest else "等待探测",
        "tone": "danger" if average is not None and average > 500 else "warning" if average is not None and average > 100 else "neutral",
        "title": "本次回环探测的平均延迟",
    })

    tunnel = raw.get("tunnel") or {}
    tunnel_state = str(tunnel.get("state") or "unknown")
    tunnel_label, tunnel_tone = TUNNEL_META.get(tunnel_state, TUNNEL_META["unknown"])
    primary_label = TUNNEL_META.get(str(tunnel.get("primary") or "unknown"), TUNNEL_META["unknown"])[0]
    backup_label = TUNNEL_META.get(str(tunnel.get("backup") or "unknown"), TUNNEL_META["unknown"])[0]
    stats.append({
        "key": "tunnel",
        "label": "主隧道",
        "value": tunnel_label,
        "note": f"主 {primary_label} · 备 {backup_label}",
        "tone": tunnel_tone,
        "title": "WMS 反向隧道状态",
    })

    caddy = raw.get("caddy") or {}
    cert_days = num(caddy.get("cert_days"))
    cert_note = "TLS 探测失败"
    if caddy.get("cert_not_after"):
        try:
            cert_note = f"至 {fmt_datetime(_parse_cert_time(str(caddy['cert_not_after'])))}"
        except (ValueError, OSError):
            cert_note = f"至 {caddy['cert_not_after']}"
    stats.append({
        "key": "cert",
        "label": "证书",
        "value": f"{cert_days:.1f} 天" if cert_days is not None else "—",
        "note": cert_note,
        "tone": "neutral" if cert_days is None else "danger" if cert_days < 2 else "warning" if cert_days < 4 else "success",
        "title": "TLS 证书剩余有效期",
    })

    backup = raw.get("backup") if isinstance(raw.get("backup"), dict) else None
    if not backup:
        stats.append({"key": "backup", "label": "最近备份", "value": "—", "note": "等待采集", "tone": "neutral", "title": ""})
    else:
        backup_age = num(backup.get("last_age_s"))
        count = int(num(backup.get("count")) or 0)
        timer = backup.get("timer_active")
        timer_text = "定时器正常" if timer is True else "定时器停用" if timer is False else "定时器未知"
        tone = "danger" if (timer is False or (backup_age is not None and backup_age > 72 * 3600)) else (
            "warning" if (timer is None or backup_age is None or backup_age > 36 * 3600) else "success"
        )
        last_at = num(backup.get("last_at"))
        stats.append({
            "key": "backup",
            "label": "最近备份",
            "value": "—" if backup_age is None else f"{short_age(backup_age)}前",
            "note": f"{str(count) + ' 份' if count else '尚未创建'} · {timer_text}",
            "tone": tone,
            "title": f"最近备份 {fmt_datetime(last_at)}" if last_at else "尚无备份归档",
        })
    return stats


def _parse_cert_time(text: str) -> float:
    """OpenSSL notAfter format: 'Jan  2 04:20:00 2027 GMT'."""
    from email.utils import parsedate_to_datetime

    try:
        return parsedate_to_datetime(text).timestamp()
    except (TypeError, ValueError):
        return datetime.strptime(text, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc).timestamp()


def _system_view(raw: dict[str, Any]) -> dict[str, Any]:
    system = raw.get("system") or {}
    cpu = num(system.get("cpu"))
    load1 = num(system.get("load1"))
    valid_cpu = cpu is not None and cpu > 0
    load_pct = None if (load1 is None or not valid_cpu) else clamp_pct((load1 / cpu) * 100)
    load_note = f"{num_text(cpu)} 核" if valid_cpu else "核心数未知"
    load_aria = (
        f"1 分钟负载 {load1:.2f}，共 {num_text(cpu)} 核"
        if valid_cpu and load1 is not None
        else "1 分钟负载未知"
    )
    mem_pct = num(system.get("mem_pct"))
    mem_used = bytes_text(system.get("mem_used"))
    mem_total = bytes_text(system.get("mem_total"))
    disk_pct = num(system.get("disk_pct"))
    load5 = num(system.get("load5"))
    load15 = num(system.get("load15"))
    swap_pct = num(system.get("swap_pct"))
    inode_pct = num(system.get("disk_inode_pct"))
    extras = []
    if swap_pct is not None:
        extras.append(f"Swap {round(swap_pct)}%")
    if inode_pct is not None:
        extras.append(f"inode {round(inode_pct)}%")
    foot = (
        f"L5 {load5:.2f} · L15 {load15:.2f} · "
        + (" · ".join(extras) + " · " if extras else "")
        + f"已运行 {duration(system.get('uptime_s'))}"
    )
    return {
        "host": system.get("host") or "—",
        "meters": [
            {
                "key": "load",
                "label": "负载",
                "value": "—" if load1 is None else f"{load1:.2f}",
                "note": load_note,
                "pct": round(load_pct, 1) if load_pct is not None else 0.0,
                "tone": tone_for_pct(load_pct, 70, 90),
                "aria": load_aria,
            },
            {
                "key": "mem",
                "label": "内存",
                "value": "—" if mem_pct is None else f"{round(mem_pct)}%",
                "note": f"{mem_used} 已用" if mem_pct is not None else "—",
                "pct": round(clamp_pct(mem_pct), 1),
                "tone": tone_for_pct(mem_pct, 80, 92),
                "aria": f"内存使用率 {'未知' if mem_pct is None else f'{mem_pct:.1f}%'}，已用 {mem_used} / {mem_total}",
            },
            {
                "key": "disk",
                "label": "磁盘",
                "value": "—" if disk_pct is None else f"{round(disk_pct)}%",
                "note": f"{bytes_text(system.get('disk_free'))} 可用",
                "pct": round(clamp_pct(disk_pct), 1),
                "tone": tone_for_pct(disk_pct, 80, 90),
                "aria": f"磁盘使用率 {'未知' if disk_pct is None else f'{disk_pct:.1f}%'}",
            },
        ],
        "foot": foot,
        "foot_title": "",
    }


def _link_view(raw: dict[str, Any], at: float) -> dict[str, Any]:
    tunnel = raw.get("tunnel") or {}
    state = str(tunnel.get("state") or "unknown")
    label, _ = TUNNEL_META.get(state, TUNNEL_META["unknown"])
    primary = TUNNEL_META.get(str(tunnel.get("primary") or "unknown"), TUNNEL_META["unknown"])
    backup = TUNNEL_META.get(str(tunnel.get("backup") or "unknown"), TUNNEL_META["unknown"])
    report_age = tunnel.get("client_last_report_age_s")
    uptime = parse_tunnel_uptime(tunnel.get("uptime_24h"))
    traffic = (tunnel.get("traffic") or {}).get("primary") or {}
    rx = num(traffic.get("rx_bps"))
    tx = num(traffic.get("tx_bps"))
    rate_value = "—" if (rx is None and tx is None) else f"{rate_text(rx)} ↓ · {rate_text(tx)} ↑"
    rate_title_parts = []
    if num(traffic.get("rx_bytes")) is not None:
        rate_title_parts.append(f"本轮累计下行 {bytes_text(traffic.get('rx_bytes'))}")
    if num(traffic.get("tx_bytes")) is not None:
        rate_title_parts.append(f"上行 {bytes_text(traffic.get('tx_bytes'))}")
    sampled_at = num((tunnel.get("traffic") or {}).get("sampled_at"))
    if sampled_at:
        rate_title_parts.append(f"采样 {fmt_clock(sampled_at)}")
    foot_title = " · ".join(str(part) for part in (tunnel.get("verdict"), tunnel.get("intranet"), tunnel.get("checked_at")) if part)
    rows = [
        {"key": "primary", "label": "主隧道", "value": primary[0], "tone": primary[1], "title": ""},
        {"key": "backup", "label": "备用出站", "value": backup[0], "tone": backup[1], "title": ""},
        {"key": "client", "label": "客户端", "value": str(tunnel.get("client_version") or "—"), "tone": "neutral", "title": ""},
        {"key": "report", "label": "最后上报", "value": "—" if report_age is None else age_text(report_age), "tone": "neutral", "title": ""},
        {"key": "uptime", "label": "24h 可用率", "value": "—" if uptime is None else f"{uptime:.1f}%", "tone": "neutral", "title": str(tunnel.get("uptime_24h") or "")},
        {"key": "rate", "label": "隧道吞吐", "value": rate_value, "tone": "neutral", "title": " · ".join(rate_title_parts)},
    ]
    return {
        "state": state,
        "state_text": label,
        "rows": rows,
        "foot": str(tunnel.get("intranet") or tunnel.get("verdict") or "等待隧道状态"),
        "foot_title": foot_title,
    }


def _security_view(raw: dict[str, Any]) -> dict[str, Any]:
    caddy = raw.get("caddy") or {}
    status = caddy.get("status")
    state = "up" if status == "up" else "degraded" if status == "degraded" else "down"
    state_text = "正常" if state == "up" else "注意" if state == "degraded" else "异常"
    days = num(caddy.get("cert_days"))
    tone = "neutral" if days is None else "danger" if days < 2 else "warning" if days < 4 else "success"
    cert_note = "证书信息不可用"
    if caddy.get("cert_not_after"):
        try:
            cert_note = f"至 {fmt_datetime(_parse_cert_time(str(caddy['cert_not_after'])))}"
        except (ValueError, OSError):
            cert_note = str(caddy["cert_not_after"])
    pct = 0.0 if days is None else (100.0 if days >= 7 else round(days / 7 * 100, 1))
    h3 = "已启用" if caddy.get("h3_listener") and caddy.get("alt_svc") else "监听中" if caddy.get("h3_listener") else "未启用"
    probe_ms = num(caddy.get("probe_ms"))
    if caddy.get("cert_not_after"):
        try:
            foot = f"{fmt_datetime(_parse_cert_time(str(caddy['cert_not_after'])))} · {caddy.get('cipher') or '—'} · {'—' if probe_ms is None else f'{probe_ms:.1f} ms'}"
        except (ValueError, OSError):
            foot = str(caddy["cert_not_after"])
    else:
        foot = str(caddy.get("error") or "TLS 探测失败")
    rows = [
        {"key": "tls", "label": "TLS", "value": str(caddy.get("tls") or "—"), "tone": "neutral", "title": str(caddy.get("cipher") or "")},
        {"key": "h3", "label": "HTTP/3", "value": h3, "tone": "success" if caddy.get("h3_listener") else "warning", "title": str(caddy.get("alt_svc") or "")},
        {"key": "caddy", "label": "Caddy", "value": str(caddy.get("version") or "—"), "tone": "neutral", "title": ""},
        {"key": "issuer", "label": "签发", "value": str(caddy.get("cert_issuer") or "—"), "tone": "neutral", "title": str(caddy.get("cert_issuer") or "")},
    ]
    return {
        "state": state,
        "state_text": state_text,
        "cert": {
            "value": "—" if days is None else f"{days:.1f}",
            "note": cert_note,
            "pct": pct,
            "tone": tone,
            "aria": f"证书剩余 {'未知' if days is None else f'{days:.1f} 天'}",
        },
        "rows": rows,
        "foot": foot,
        "foot_title": "",
    }



def holiday_view(at: float) -> dict[str, Any]:
    """Seasonal layer (currently 元旦 / New Year): active Dec 27 – Jan 6 (UTC+8).

    The page carries the layer in the markup and reveals it with a body data
    attribute, so the collector switches the festive accents on and off
    without a deploy; off-season renders are byte-identical minus the attribute.
    """
    moment = datetime.fromtimestamp(at, TZ)
    active = (moment.month == 12 and moment.day >= 27) or (moment.month == 1 and moment.day <= 6)
    year = moment.year + 1 if moment.month == 12 else moment.year
    return {
        "active": active,
        "attr": ' data-holiday="newyear"' if active else "",
        "label": f"{year} 元旦" if active else "",
        "greeting": f"{year} · 新年快乐" if active else "",
        "year": year,
    }

def build_view(raw: dict[str, Any]) -> dict[str, Any]:
    """Convert the collector document into the schema-5 public view model."""
    at = num(raw.get("generated_at")) or 0.0
    services_raw = raw.get("services") if isinstance(raw.get("services"), list) else []
    summary = raw.get("summary") if isinstance(raw.get("summary"), dict) else {}
    total = int(num(summary.get("total")) if num(summary.get("total")) is not None else len(services_raw))
    up = int(num(summary.get("up")) or 0)
    degraded = int(num(summary.get("degraded")) or 0)
    down = int(num(summary.get("down")) or 0)
    unknown = int(num(summary.get("unknown")) or 0)
    state = overall_state(summary, total)
    label = overall_label(state, summary, total)
    services = [_service_view(service, at) for service in services_raw]
    warnings_raw = [str(item).strip() for item in (raw.get("warnings") or []) if str(item).strip()]
    caddy_status = (raw.get("caddy") or {}).get("status")
    warn_tone = "danger" if down > 0 or caddy_status == "down" else "warning"
    if warnings_raw:
        target = next((s for s in services if s["status"] == "down"), None) or next((s for s in services if s["status"] != "up"), None)
        warnings = {
            "tone": warn_tone,
            "title": "需要注意",
            "icon": "i-alert",
            "items": warnings_raw,
            "count": len(warnings_raw),
            "locate": target["id"] if target else "",
            "locate_label": f"定位到{target['name']}" if target else "",
        }
    else:
        success_title = "尚无服务" if total == 0 else "运行正常"
        warnings = {
            "tone": "neutral" if total == 0 else "success",
            "title": success_title,
            "icon": "i-check",
            "items": [],
            "count": 0,
            "locate": "",
            "locate_label": "",
        }
    edge = raw.get("edge") or {}
    version = str(edge.get("version") or "")
    collector = raw.get("collector") if isinstance(raw.get("collector"), dict) else {}
    duration_ms = num(collector.get("duration_ms"))
    probes = int(num(collector.get("probes")) or len(services_raw))
    collector_text = "—" if duration_ms is None else f"{probes} 项 · {round(duration_ms)} ms"
    if warnings_raw:
        meta_tail = f"{len(warnings_raw)} 项需注意"
    elif total == 0:
        meta_tail = "用 edge add 添加第一个服务"
    else:
        meta_tail = "无告警"
    meta = f"{total} 项服务 · 采集于 {fmt_clock(at)} · {meta_tail}"
    title_prefix = f"({down}) " if down > 0 else f"({degraded}) " if degraded > 0 else ""
    sig = "|".join(
        f"{s['id']}:{'a' if s.get('url') else 'd'}:{int(bool(s.get('public', True)))}:{int(bool(s.get('auth')))}:{s.get('icon')}"
        for s in services_raw
    )
    return {
        "v": VIEW_SCHEMA,
        "at": int(at),
        "sig": sig,
        "doc_title": f"{title_prefix}Araea · 服务台",
        "clock": fmt_clock(at),
        "holiday": holiday_view(at),
        "edge": {"version": f"v{version.lstrip('vV')}" if version else "—", "host": str(edge.get("host") or "—")},
        "overall": {
            "state": state,
            "label": label,
            "tone": STATE_TONE.get(state, "neutral"),
            "icon": "i-check" if state == "up" else "i-alert",
            "up": up,
            "total": total,
            "meta": meta,
            "updated": f"更新 {fmt_clock(at)}",
            "generated": f"采集 {fmt_clock(at)}",
            "collector": collector_text,
            "tones": [service["tone"] for service in services],
        },
        "stats": _stats_view(raw, services_raw),
        "counts": {"all": total, "up": up, "attention": degraded + unknown, "down": down},
        "warnings": warnings,
        "services": services,
        "system": _system_view(raw),
        "link": _link_view(raw, at),
        "security": _security_view(raw),
    }
