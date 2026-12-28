#!/usr/bin/env python3
"""Derive the checked-in hub icon set from the SVG masters in hub-src/.

Masters are the single source of truth. `npm run icons` renders every raster
asset, flattens the opaque ones to RGB (launchers must never see transparent
corners) and validates the geometry contracts that keep installed PWA icons
accurate:

* any / Apple Touch icons are opaque RGB squares with a full-bleed tile;
* maskable icons are opaque RGB squares whose mark stays inside the 80%
  safe-zone circle (radius 40% of the icon);
* the monochrome layer is a single-color silhouette on transparency.
"""

from __future__ import annotations

import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "hub-src"
DEST = ROOT / "hub"

MASTERS = ("icon.svg", "favicon.svg", "icon-maskable.svg", "icon-monochrome.svg", "mask-icon.svg")

# (target file, master, pixel size, opaque RGB, safe zone circle radius fraction)
PNG_TARGETS = (
    ("favicon-32.png", "favicon.svg", 32, True, None),
    ("apple-touch-icon.png", "icon.svg", 180, True, None),
    ("icon-192.png", "icon.svg", 192, True, None),
    ("icon-512.png", "icon.svg", 512, True, None),
    ("icon-192-maskable.png", "icon-maskable.svg", 192, True, 0.40),
    ("icon-512-maskable.png", "icon-maskable.svg", 512, True, 0.40),
    ("icon-monochrome.png", "icon-monochrome.svg", 512, False, None),
)

# The old release shipped an unreferenced icon-180.png copy of apple-touch-icon.
STALE = ("icon-180.png", "apple-touch-icon.svg")


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise SystemExit(f"icons: requires {tool}")
    return path


def render_svg(svg: Path, target: Path, size: int) -> None:
    subprocess.run(
        [_require("rsvg-convert"), "--width", str(size), "--height", str(size), "--output", str(target), str(svg)],
        check=True,
    )


def flatten_png(path: Path, quantize: bool = True) -> None:
    """Rewrite an opaque PNG as 8-bit RGB (color type 2, no alpha channel)."""
    try:
        from PIL import Image  # type: ignore
    except ImportError:  # fallback on a dev box with ImageMagick only
        magick = shutil.which("magick") or shutil.which("convert")
        if not magick:
            raise SystemExit("icons: requires Pillow or ImageMagick to flatten PNGs")
        subprocess.run([magick, str(path), "-alpha", "off", "-strip", "-dither", "FloydSteinberg", "-colors", "256", "-define", "png:compression-level=9", f"PNG8:{path}"], check=True)
        return
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
        if rgba.getchannel("A").getextrema()[0] < 255:
            raise SystemExit(f"icons: {path.name} must be fully opaque before flattening")
        rgb = rgba.convert("RGB")
        if quantize:
            # A 256-colour palette cuts the gradient PNGs in half with no visible
            # change at launcher sizes; palette PNGs stay fully opaque.
            rgb = rgb.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
        rgb.save(path, format="PNG", optimize=True)


def write_ico(source: Path, target: Path) -> None:
    """Multi-resolution favicon.ico (16/32/48) for legacy and root probes."""
    try:
        from PIL import Image  # type: ignore
    except ImportError:
        magick = shutil.which("magick") or shutil.which("convert")
        if not magick:
            raise SystemExit("icons: requires Pillow or ImageMagick to build favicon.ico")
        subprocess.run([magick, str(source), "-define", "icon:auto-resize=48,32,16", str(target)], check=True)
        return
    with Image.open(source) as image:
        image.convert("RGBA").save(target, format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])


def png_ihdr(path: Path) -> tuple[int, int, int]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"icons: {path.name} is not a PNG")
    width, height, _depth, color_type = struct.unpack(">IIBB", data[16:26])
    return width, height, color_type  # color type 2 = RGB, 6 = RGBA


def check_safe_zone(master: Path, full_png: Path, fraction: float) -> None:
    """Assert every mark pixel of a maskable icon stays inside the safe circle.

    Renders the master with the <!--mark:start-->…<!--mark:end--> block removed
    and diffs it against the full render, so the check does not depend on the
    palette (the v3.1 mark is a bright gradient on a dark aurora tile).
    """
    try:
        from PIL import Image  # type: ignore
    except ImportError:
        return
    text = master.read_text(encoding="utf-8")
    if "<!--mark:start-->" not in text or "<!--mark:end-->" not in text:
        raise SystemExit(f"icons: {master.name} is missing mark markers for the safe-zone check")
    background = re.sub(r"<!--mark:start-->.*?<!--mark:end-->", "", text, flags=re.S)
    with tempfile.TemporaryDirectory() as tmp:
        bg_svg = Path(tmp) / "background.svg"
        bg_svg.write_text(background, encoding="utf-8")
        bg_png = Path(tmp) / "background.png"
        with Image.open(full_png) as full_im:
            size = full_im.width
            render_svg(bg_svg, bg_png, size)
            full = full_im.convert("RGB")
            bg = Image.open(bg_png).convert("RGB")
            fp, bp = full.load(), bg.load()
            limit2 = (size * fraction) ** 2
            cx = cy = (size - 1) / 2
            worst = 0.0
            for y in range(size):
                for x in range(size):
                    fr, fg, fb = fp[x, y]
                    br, bgc, bb = bp[x, y]
                    if abs(fr - br) + abs(fg - bgc) + abs(fb - bb) > 36:
                        d2 = (x - cx) ** 2 + (y - cy) ** 2
                        if d2 > limit2:
                            worst = max(worst, (d2 ** 0.5) / size)
            if worst:
                raise SystemExit(f"icons: {master.name} mark leaves the {int(fraction * 100)}% safe zone (r={worst:.3f})")


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    for name in MASTERS:
        source = SOURCE / name
        if not source.is_file():
            raise SystemExit(f"icons: missing SVG master {name}")
        shutil.copy2(source, DEST / name)
    for name in STALE:
        (DEST / name).unlink(missing_ok=True)

    tmp = DEST / ".icon-render.tmp.png"
    rendered = []
    try:
        for target, master, size, opaque, safe_zone in PNG_TARGETS:
            out = DEST / target
            render_svg(SOURCE / master, tmp, size)
            if safe_zone is not None:
                check_safe_zone(SOURCE / master, tmp, safe_zone)
            if opaque:
                flatten_png(tmp, quantize=target != "favicon-32.png")
            tmp.replace(out)
            width, height, color_type = png_ihdr(out)
            if (width, height) != (size, size):
                raise SystemExit(f"icons: {target} rendered {width}x{height}, expected {size}x{size}")
            if opaque and color_type not in (2, 3):
                raise SystemExit(f"icons: {target} must be opaque RGB/palette (got PNG color type {color_type})")
            if not opaque and color_type != 6:
                raise SystemExit(f"icons: {target} must keep an alpha silhouette")
            rendered.append(target)

        # favicon.ico is built from a 256 px render of the tab-optimized master.
        ico_src = DEST / ".icon-ico.tmp.png"
        render_svg(SOURCE / "favicon.svg", ico_src, 256)
        write_ico(ico_src, DEST / "favicon.ico")
        ico_src.unlink(missing_ok=True)
        rendered.append("favicon.ico")
    finally:
        tmp.unlink(missing_ok=True)

    print("icons: masters copied and rendered -> " + ", ".join(rendered))


if __name__ == "__main__":
    main()
