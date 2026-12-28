#!/usr/bin/env python3
"""Derive the checked-in PNG icon set from the four SVG masters.

The SVG masters are the source of truth. Keeping raster output in the release
tree avoids a runtime dependency while this script makes regeneration explicit
and repeatable on a development machine.
"""

from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "hub-src"
DEST = ROOT / "hub"


def render(source: str, target: str, size: int) -> None:
    source_path = SOURCE / source
    target_path = DEST / target
    if shutil.which("rsvg-convert"):
        command = [
            "rsvg-convert",
            "--width",
            str(size),
            "--height",
            str(size),
            "--output",
            str(target_path),
            str(source_path),
        ]
    elif shutil.which("convert"):
        command = [
            "convert",
            "-background",
            "none",
            str(source_path),
            "-resize",
            f"{size}x{size}",
            str(target_path),
        ]
    else:
        raise SystemExit("icons: requires rsvg-convert or ImageMagick convert")
    subprocess.run(command, check=True)


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    masters = ("icon.svg", "icon-maskable.svg", "icon-monochrome.svg", "mask-icon.svg")
    for source in masters:
        if not (SOURCE / source).is_file():
            raise SystemExit(f"icons: missing SVG master {source}")
        shutil.copy2(SOURCE / source, DEST / source)
    for target, size in (
        ("favicon-32.png", 32),
        ("icon-180.png", 180),
        ("icon-192.png", 192),
        ("icon-512.png", 512),
    ):
        render("icon.svg", target, size)
    render("icon.svg", "apple-touch-icon.png", 180)
    render("icon-maskable.svg", "icon-192-maskable.png", 192)
    render("icon-maskable.svg", "icon-512-maskable.png", 512)
    render("icon-monochrome.svg", "icon-monochrome.png", 512)
    print("icons: generated favicon, Apple Touch, any, maskable and monochrome PNGs")


if __name__ == "__main__":
    main()
