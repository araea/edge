"""Server-side renderer for the single-file service hub.

`hub/shell.html` is a minified template with two kinds of holes:

* `{{path.to.value}}` tokens filled from the schema-5 view model;
* `<!--@name-->` comment markers replaced by generated list markup.

The collector renders once per sweep and writes `index.html` atomically, so the
first byte of the document already carries live status — no client fetch, no
hydration, no layout shift. The browser script only patches changed fields.
"""

from __future__ import annotations

import argparse
import html
import math
import re
import sys
from pathlib import Path
from typing import Any, Callable

_TOKEN = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")
_MARK = re.compile(r"<!--@([a-z-]+)-->")
_PULSE_RADIUS = 64.0
# Structural attributes (leading space + name="value") inserted unescaped; the
# view model builds them from fixed literals only.
_RAW_ATTR_TOKENS = {"holiday.attr"}


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return "" if value is None else str(value)


def lookup(vm: dict[str, Any], path: str) -> Any:
    if path == "warnings.hidden":
        return " hidden" if not vm["warnings"]["items"] else ""
    if path == "warnings.count_hidden":
        return "" if vm["warnings"]["items"] else " hidden"
    if path == "warnings.locate_hidden":
        return "" if (vm["warnings"]["items"] and vm["warnings"]["locate"]) else " hidden"
    if path == "empty.hidden":
        return " hidden" if vm["services"] else ""
    if path == "empty.text":
        return "没有匹配的服务。" if vm["services"] else "还没有服务。用 edge add 添加第一个服务。"
    if path == "security.cert.dash":
        pct = float(vm["security"]["cert"].get("pct") or 0.0)
        circumference = 2 * math.pi * 22
        return f"{(circumference * pct / 100):.2f} {circumference:.2f}"
    current: Any = vm
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            raise KeyError(f"render: unknown token {path}")
    return current


# ------------------------------------------------------------------ fragments

def _segments(vm: dict[str, Any]) -> str:
    tones = vm["overall"].get("tones") or []
    count = len(tones)
    if count == 0:
        return (
            f'<circle class="seg" data-tone="neutral" cx="80" cy="80" r="{_PULSE_RADIUS:g}" '
            f'stroke-dasharray="{2 * math.pi * _PULSE_RADIUS:.2f} 0" stroke-dashoffset="0"/>'
        )
    circumference = 2 * math.pi * _PULSE_RADIUS
    slot = circumference / count
    gap = slot * 0.15
    dash = slot - gap
    parts = []
    for index, tone in enumerate(tones):
        parts.append(
            f'<circle class="seg" data-tone="{esc(tone)}" cx="80" cy="80" r="{_PULSE_RADIUS:g}" '
            f'stroke-dasharray="{dash:.2f} {circumference - dash:.2f}" stroke-dashoffset="{-index * slot:.2f}"/>'
        )
    return "".join(parts)


def _stats(vm: dict[str, Any]) -> str:
    parts = []
    for stat in vm["stats"]:
        title = f' title="{esc(stat["title"])}"' if stat.get("title") else ""
        parts.append(
            f'<div class="stat" data-stat="{esc(stat["key"])}" data-tone="{esc(stat["tone"])}">'
            f'<dt>{esc(stat["label"])}</dt>'
            f'<dd><span data-f="value">{esc(stat["value"])}</span>'
            f'<small data-f="note"{title}>{esc(stat["note"])}</small></dd></div>'
        )
    return "".join(parts)


def _warnings(vm: dict[str, Any]) -> str:
    return "".join(f"<li>{esc(item)}</li>" for item in vm["warnings"]["items"])


def _rows(rows: list[dict[str, Any]]) -> str:
    parts = []
    for row in rows:
        title = f' title="{esc(row["title"])}"' if row.get("title") else ""
        parts.append(
            f'<div class="mrow" data-row="{esc(row["key"])}">'
            f'<dt>{esc(row["label"])}</dt>'
            f'<dd data-tone="{esc(row["tone"])}"{title}>{esc(row["value"])}</dd></div>'
        )
    return "".join(parts)


def _meters(vm: dict[str, Any]) -> str:
    parts = []
    for meter in vm["system"]["meters"]:
        pct = max(0.0, min(100.0, float(meter.get("pct") or 0.0)))
        parts.append(
            f'<div class="meter" data-meter="{esc(meter["key"])}" data-tone="{esc(meter["tone"])}">'
            f'<span class="mlabel">{esc(meter["label"])}</span>'
            f'<span class="mval">{esc(meter["value"])}</span>'
            f'<svg class="mtrack" viewBox="0 0 100 4" preserveAspectRatio="none" role="img" '
            f'aria-label="{esc(meter["aria"])}">'
            f'<rect class="mtrack-bg" width="100" height="4" rx="2"/>'
            f'<rect class="mtrack-fill" data-f="fill" width="{pct:g}" height="4" rx="2"/></svg>'
            f'<small class="mnote">{esc(meter["note"])}</small></div>'
        )
    return "".join(parts)


def _strip_d(codes: str, level: str) -> str:
    parts: list[str] = []
    previous: int | None = None
    for index, code in enumerate(codes):
        if code != level:
            continue
        if previous is None:
            parts.append(f"M{index * 5 + 1.5:g} 1.5v7")
        else:
            parts.append(f"m{(index - previous) * 5}-7v7")
        previous = index
    return "".join(parts)


def _service_row(svc: dict[str, Any]) -> str:
    link_cls = "slink is-static" if svc["is_static"] else "slink"
    if svc["is_static"]:
        open_tag = f'<div class="{link_cls}" role="group" aria-label="{esc(svc["aria_label"])}">'
        close_tag = "</div>"
    else:
        current = ' aria-current="page"' if svc["current"] else ""
        open_tag = (
            f'<a class="{link_cls}" href="{esc(svc["url"])}"{current} '
            f'aria-label="{esc(svc["aria_label"])}">'
        )
        close_tag = "</a>"
    name_title = f' title="{esc(svc["name"])}"'
    path_hidden = "" if svc["path"] else " hidden"
    desc = svc["desc"]
    desc_title = f' title="{esc(desc)}"' if desc else ""
    detail = svc.get("detail") or ""
    detail_html = f'<span class="sdetail"{"" if detail else " hidden"}>{esc(detail)}</span>'
    note = svc["state_note"]
    note_title = f' title="{esc(svc["note_title"])}"' if svc.get("note_title") else ""
    latency_title = f' title="{esc(svc["latency_title"])}"' if svc.get("latency_title") else ""
    latency_empty = ' data-empty="1"' if svc.get("latency_text") == "—" else ""
    spark_empty = "" if svc.get("spark") else ' data-empty="1"'
    spark_d = esc(svc["spark"]) if svc.get("spark") else ""
    uptime_title = f' title="{esc(svc["uptime_title"])}"' if svc.get("uptime_title") else ""
    version_title = f' title="{esc(svc["version_title"])}"' if svc.get("version_title") else ""
    codes = svc["buckets"]
    bars = "".join(
        f'<path data-level="{level}" d="{_strip_d(codes, level)}"/>' for level in ("g", "w", "b", "e")
    )
    chevron = '<svg class="sact-chev" aria-hidden="true"><use href="#i-chevron"/></svg>'
    return (
        f'<li class="srow" data-id="{esc(svc["id"])}" data-status="{esc(svc["status"])}" '
        f'data-kind="{esc(svc.get("kind") or "web")}">{open_tag}'
        f'<span class="smain"><span class="sicon"><svg aria-hidden="true"><use href="#i-{esc(svc["icon"])}"/></svg></span>'
        f'<span class="stext"><span class="sname-line"><span class="sname"{name_title}>{esc(svc["name"])}</span>'
        f'<span class="spath"{path_hidden}>{esc(svc["path"])}</span></span>'
        f'<span class="sdesc"{desc_title}>{esc(desc)}</span>{detail_html}</span></span>'
        f'<span class="sstate"><span class="pill" data-tone="{esc(svc["tone"])}"><i aria-hidden="true"></i>'
        f'<span class="spill-text">{esc(svc["status_text"])}</span></span>'
        f'<span class="sunit" data-tone="{esc(svc["state_note_tone"])}"{note_title}{"" if note else " hidden"}>{esc(note)}</span></span>'
        f'<span class="slat"{latency_empty}{latency_title}><b>{esc(svc["latency_text"])}</b>'
        f'<svg class="spark" viewBox="0 0 46 15" preserveAspectRatio="none" aria-hidden="true"{spark_empty}>'
        f'<path d="{spark_d}"/></svg></span>'
        f'<span class="sup"{uptime_title}><b>{esc(svc["uptime_text"])}</b>'
        f'<svg class="strip" data-levels="{esc(codes)}" viewBox="0 0 118 10" preserveAspectRatio="none" '
        f'aria-hidden="true" focusable="false">{bars}</svg></span>'
        f'<span class="sver"{version_title}>{esc(svc["version_text"])}</span>'
        f'<span class="sact"><span class="sact-text">{esc(svc["action"])}</span>{chevron}</span>'
        f"{close_tag}</li>"
    )


def _services(vm: dict[str, Any]) -> str:
    return "".join(_service_row(svc) for svc in vm["services"])


_LISTS: dict[str, Callable[[dict[str, Any]], str]] = {
    "segments": _segments,
    "stats": _stats,
    "warnings": _warnings,
    "services": _services,
    "meters": _meters,
    "link-rows": lambda vm: _rows(vm["link"]["rows"]),
    "sec-rows": lambda vm: _rows(vm["security"]["rows"]),
}


def render_shell(shell: str, vm: dict[str, Any]) -> str:
    """Fill every marker and token in a hub shell template."""

    def marker(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in _LISTS:
            raise KeyError(f"render: unknown marker {name}")
        return _LISTS[name](vm)

    def token(match: re.Match[str]) -> str:
        path = match.group(1)
        if path in _RAW_ATTR_TOKENS:
            value = lookup(vm, path)
            if not isinstance(value, str) or any(ch in value for ch in "<>&"):
                raise ValueError(f"render: unsafe raw attribute token {path}")
            return value
        return esc(_text(lookup(vm, path)))

    out = _MARK.sub(marker, shell)
    out = _TOKEN.sub(token, out)
    if "{{" in out or "<!--@" in out:
        raise ValueError("render: unresolved placeholder in shell template")
    return out


def write_page(hub_dir: Path, vm: dict[str, Any]) -> bool:
    """Render hub/index.html from hub/shell.html. Returns False if no shell exists."""
    shell_path = hub_dir / "shell.html"
    try:
        shell = shell_path.read_text(encoding="utf-8")
    except OSError:
        return False
    page = render_shell(shell, vm)
    from .common import atomic_write

    atomic_write(hub_dir / "index.html", page, mode=0o644)
    return True


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render the hub shell with a view model")
    parser.add_argument("--shell", required=True, help="hub/shell.html template")
    parser.add_argument("--out", required=True, help="output HTML path")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true", help="use the built-in demo snapshot")
    group.add_argument("--vm", help="path to a schema-5 view-model JSON file")
    args = parser.parse_args(argv)

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from edge import demo, view  # type: ignore

    shell = Path(args.shell).read_text(encoding="utf-8")
    if args.demo:
        version_file = Path(__file__).resolve().parents[2] / "VERSION"
        version = version_file.read_text(encoding="utf-8").strip() if version_file.is_file() else "dev"
        vm = view.build_view(demo.demo_status(version))
    else:
        import json

        vm = json.loads(Path(args.vm).read_text(encoding="utf-8"))
    page = render_shell(shell, vm)
    Path(args.out).write_text(page, encoding="utf-8")
    print(f"render: {args.out} ({len(page.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
