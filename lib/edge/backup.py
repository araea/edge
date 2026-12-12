"""Consistent daily backup for the edge, app state and secrets."""

from __future__ import annotations

import io
import json
import os
import sqlite3
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

from .common import BACKUP_DIR, VERSION, log

# Restorable state. The PDF cache and build artifacts are intentionally
# excluded: they are large and can be regenerated.
STATIC_PATHS = [
    "/var/lib/chx-cockpit",
    "/var/lib/edge",
    "/etc/caddy/Caddyfile",
    "/etc/caddy/edge.env",
    "/etc/caddy/routes",
    "/etc/caddy/apps",
    "/etc/edge",
    "/etc/yuantian",
    "/etc/wmsout",
    "/etc/systemd/system/chx-cockpit.service",
    "/etc/systemd/system/yuantian.service",
    "/etc/systemd/system/yuantian.service.d",
    "/etc/systemd/system/yuantian.health.service",
    "/etc/systemd/system/yuantian.health.timer",
    "/etc/systemd/system/wmsout.service",
    "/etc/systemd/system/caddy.service.d",
    "/etc/systemd/system/edge-status.service",
    "/etc/systemd/system/edge-status.timer",
    "/etc/systemd/system/edge-backup.service",
    "/etc/systemd/system/edge-backup.timer",
    "/etc/systemd/journald.conf.d/00-edge.conf",
    "/etc/ssh/sshd_config",
    "/etc/ssh/sshd_config.d/00-edge-hardening.conf",
    "/etc/ssh/sshd_config.d/99-wmslink.conf",
    "/usr/local/sbin/wmslink-tunnel-guard.sh",
    "/var/lib/wmslink/status.json",
    "/var/lib/wmslink/relay-backup.json",
]

SQLITE_SOURCES = [
    ("/var/lib/yuantian/orders.sqlite3", "var/lib/yuantian/orders.sqlite3"),
]


def _sqlite_backup(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    source_conn = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=15)
    target_conn = sqlite3.connect(destination)
    try:
        source_conn.backup(target_conn)
    finally:
        target_conn.close()
        source_conn.close()


def _prune(keep: int) -> list[Path]:
    archives = sorted(BACKUP_DIR.glob("edge-*.tar.zst"), key=lambda path: path.stat().st_mtime, reverse=True)
    removed = []
    for path in archives[keep:]:
        try:
            path.unlink()
            removed.append(path)
        except OSError:
            pass
    return removed


def create_backup(*, keep: int = 30) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(BACKUP_DIR, 0o700)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    archive = BACKUP_DIR / f"edge-{stamp}.tar.zst"
    with tempfile.TemporaryDirectory(prefix="edge-backup-", dir=str(BACKUP_DIR)) as tmp:
        tmp_path = Path(tmp)
        tar_path = tmp_path / "backup.tar"
        manifest = {
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "host": os.uname().nodename,
            "edge_version": VERSION,
            "sqlite": [destination for _source, destination in SQLITE_SOURCES],
        }

        with tarfile.open(tar_path, "w", format=tarfile.PAX_FORMAT) as bundle:
            for raw in STATIC_PATHS:
                path = Path(raw)
                if not path.exists():
                    log(f"backup: skip missing {raw}")
                    continue
                bundle.add(path, arcname=str(path.relative_to("/")), recursive=True)

            for raw_source, raw_destination in SQLITE_SOURCES:
                source = Path(raw_source)
                if not source.exists():
                    log(f"backup: skip missing {raw_source}")
                    continue
                destination = tmp_path / raw_destination
                _sqlite_backup(source, destination)
                bundle.add(destination, arcname=raw_destination)

            data = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
            info = tarfile.TarInfo("edge-backup.json")
            info.size = len(data)
            info.mode = 0o600
            info.mtime = int(time.time())
            bundle.addfile(info, io.BytesIO(data))

        zstd = subprocess.run(
            ["zstd", "-19", "-T0", "-q", "-f", str(tar_path), "-o", str(archive)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if zstd.returncode != 0:
            raise RuntimeError(zstd.stderr.decode("utf-8", "replace").strip() or "zstd failed")
        os.chmod(archive, 0o600)

        verify = subprocess.run(["zstd", "-t", "-q", str(archive)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if verify.returncode != 0:
            archive.unlink(missing_ok=True)
            raise RuntimeError(verify.stderr.decode("utf-8", "replace").strip() or "archive verification failed")

    removed = _prune(max(1, keep))
    size = archive.stat().st_size
    log(f"backup: {archive} ({size / 1024 / 1024:.1f} MiB), kept {keep}, pruned {len(removed)}")
    return archive


def list_backups() -> list[dict[str, object]]:
    rows = []
    for path in sorted(BACKUP_DIR.glob("edge-*.tar.zst"), key=lambda item: item.stat().st_mtime, reverse=True):
        stat = path.stat()
        rows.append({
            "path": str(path),
            "bytes": stat.st_size,
            "mtime": int(stat.st_mtime),
            "mtime_iso": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
        })
    return rows


def restore_hint(archive: str) -> str:
    return (
        f"# 恢复前先停服务，确认归档：\n"
        f"zstd -dc {archive} | tar -tf -\n"
        f"# 解到临时目录，核对后再覆盖：\n"
        f"mkdir -p /var/tmp/edge-restore && zstd -dc {archive} | tar -C /var/tmp/edge-restore -xf -\n"
        f"systemctl stop chx-cockpit yuantian wmsout\n"
        f"# 恢复 SQLite 时保留属主/权限，并删除旧的 -wal/-shm：\n"
        f"install -o nobody -g nogroup -m 0600 /var/tmp/edge-restore/var/lib/yuantian/orders.sqlite3 /var/lib/private/yuantian/orders.sqlite3\n"
        f"rm -f /var/lib/private/yuantian/orders.sqlite3-wal /var/lib/private/yuantian/orders.sqlite3-shm\n"
        f"systemctl start chx-cockpit yuantian wmsout && systemctl reload caddy\n"
    )
