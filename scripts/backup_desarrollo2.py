#!/usr/bin/env python3
"""Create a consistent, private, online backup of Desarrollo2's live data."""

from __future__ import annotations

import hashlib
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path


APP_DIR = Path("/home/desarrollo2")
BACKUP_DIR = APP_DIR / "backups" / "automatico"
DATABASE = APP_DIR / "mensajes_aulas.db"
PRIVATE_FILES = (".env", ".renderix_api_key", ".lti_private_key.pem")
DEPLOYMENT_PATHS = (Path('/etc/nginx'), Path('/etc/systemd/system/desarrollo2.service'),
                    Path('/etc/systemd/system/desarrollo2.service.d'))
RETENTION_COUNT = 1


@contextmanager
def backup_lock():
    """Serialize scheduled/manual backups and pruning."""
    with (BACKUP_DIR.parent / '.automatico.lock').open('a') as stream:
        os.chmod(stream.name, 0o600)
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        yield


def validate_recovery(current: Path) -> None:
    if current.parent != BACKUP_DIR or current.is_symlink() or current.resolve() != current:
        raise RuntimeError('Invalid recovery directory')
    manifest = json.loads((current / 'manifest.json').read_text())
    name = manifest['database']
    if Path(name).name != name:
        raise RuntimeError('Invalid recovery database name')
    database = current / name
    if database.is_symlink() or database.stat().st_size != manifest['database_bytes']:
        raise RuntimeError('Invalid recovery database')
    if sha256(database) != manifest['database_sha256']:
        raise RuntimeError('Recovery checksum mismatch')
    for name in manifest.get('private_files', []):
        if name not in PRIVATE_FILES or not (current / name).is_file() or (current / name).is_symlink():
            raise RuntimeError('Missing recovery configuration')
    if manifest.get('uploads_included') and not (current / 'uploads').is_dir():
        raise RuntimeError('Missing recovery uploads')
    for name, expected in manifest.get('artifacts', {}).items():
        if name not in ('source.tar.gz', 'deployment.tar.gz'):
            raise RuntimeError('Unexpected recovery artifact')
        artifact = current / name
        if artifact.is_symlink() or not artifact.is_file() or sha256(artifact) != expected:
            raise RuntimeError('Recovery artifact checksum mismatch')
    if manifest.get('database_engine') == 'postgresql':
        check = subprocess.run(['pg_restore', '--list', str(database)], check=True,
                               capture_output=True, text=True, timeout=60)
        if 'TABLE DATA' not in check.stdout:
            raise RuntimeError('Recovery catalog has no data')
    elif manifest.get('database_engine') == 'sqlite':
        with sqlite3.connect(f'file:{database}?mode=ro', uri=True) as conn:
            if conn.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise RuntimeError('Invalid SQLite recovery')
    else:
        raise RuntimeError('Unknown recovery engine')


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def remove_expired_backups(current: Path) -> list[str]:
    """Keep only verified current backup. Caller must hold backup_lock()."""
    validate_recovery(current)
    removed = []
    candidates = []
    for candidate in sorted(BACKUP_DIR.iterdir()):
        if candidate.is_symlink() or not candidate.is_dir():
            continue
        try:
            created = datetime.strptime(candidate.name, "%Y%m%dT%H%M%S%fZ").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if created.strftime('%Y%m%dT%H%M%S%fZ') != candidate.name:
            continue
        if candidate.resolve() != candidate or os.path.ismount(candidate):
            raise RuntimeError('Unexpected automatic backup path')
        candidates.append(candidate)
    if not candidates or max(candidates, key=lambda p: p.name) != current:
        raise RuntimeError('Current is not newest backup')
    for candidate in candidates:
        if candidate != current and any(os.path.ismount(p) for p in candidate.rglob('*') if not p.is_symlink()):
            raise RuntimeError('Nested mount in backup')
    for candidate in candidates:
        if candidate != current:
            shutil.rmtree(candidate)
            removed.append(candidate.name)
    return removed


def create_backup() -> None:
    os.umask(0o077)
    # Corrido a mano sin el .env, el script respaldaba el SQLite vacío y, con una sola
    # copia, eliminaba el respaldo válido de PostgreSQL (07/10/2026). Cargar el .env y
    # exigir PostgreSQL cuando está configurado.
    try:
        from dotenv import load_dotenv
        load_dotenv(APP_DIR / ".env", override=False)
    except ImportError:
        pass
    database_url = (os.getenv("DATABASE_URL") or "").strip()
    env_text = (APP_DIR / ".env").read_text(encoding="utf-8") if (APP_DIR / ".env").is_file() else ""
    if not database_url and "DATABASE_URL=" in env_text:
        raise RuntimeError("DATABASE_URL está en .env pero no en el entorno: no se respalda SQLite por error")
    if not database_url and not DATABASE.is_file():
        raise RuntimeError(f"Missing database: {DATABASE}")

    BACKUP_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    BACKUP_DIR.chmod(0o700)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = BACKUP_DIR / timestamp
    destination.mkdir(mode=0o700)

    if database_url:
        backup_db = destination / "desarrollo2.postgresql.dump"
        subprocess.run(
            ["pg_dump", "--format=custom", "--no-owner", "--no-privileges", "--file", str(backup_db), database_url],
            check=True,
            capture_output=True,
            text=True,
        )
        check = subprocess.run(
            ["pg_restore", "--list", str(backup_db)],
            check=True,
            capture_output=True,
            text=True,
        )
        if "TABLE DATA" not in check.stdout:
            raise RuntimeError("PostgreSQL backup has no table data")
    else:
        backup_db = destination / DATABASE.name
        with sqlite3.connect(f"file:{DATABASE}?mode=ro", uri=True, timeout=30) as source:
            with sqlite3.connect(backup_db) as target:
                source.backup(target, pages=256, sleep=0.25)
                result = target.execute("PRAGMA quick_check").fetchone()
                if result is None or result[0] != "ok":
                    raise RuntimeError(f"Backup integrity check failed: {result}")
    backup_db.chmod(0o600)

    copied_files = []
    for name in PRIVATE_FILES:
        original = APP_DIR / name
        if original.is_file():
            copy = destination / name
            shutil.copy2(original, copy)
            copy.chmod(0o600)
            copied_files.append(name)

    uploads = APP_DIR / "uploads"
    if uploads.is_dir():
        shutil.copytree(uploads, destination / "uploads", symlinks=True)

    # Copia utilizable sin depender de que el commit siga disponible en otro lugar.
    with tarfile.open(destination / 'source.tar.gz', 'w:gz') as archive:
        for original in sorted(APP_DIR.iterdir()):
            if (original.is_file() and original.suffix in ('.py', '.txt', '.md', '.json', '.js')) or original.name in ('templates','static','ops','scripts'):
                # No incluir volcados históricos ni archivos privados sueltos.
                if original.name == 'proyecto_limpio_dump.txt':
                    continue
                archive.add(original, arcname=original.name)
    with tarfile.open(destination / 'deployment.tar.gz', 'w:gz') as archive:
        for original in DEPLOYMENT_PATHS:
            if original.exists():
                archive.add(original, arcname=str(original).lstrip('/'))
    artifacts = {name: sha256(destination / name) for name in ('source.tar.gz','deployment.tar.gz')}

    git_commit = subprocess.run(
        ["git", "-C", str(APP_DIR), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    manifest = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "database": backup_db.name,
        "database_engine": "postgresql" if database_url else "sqlite",
        "database_bytes": backup_db.stat().st_size,
        "database_sha256": sha256(backup_db),
        "private_files": copied_files,
        "artifacts": artifacts,
        "uploads_included": uploads.is_dir(),
        "git_commit": git_commit,
        "retention": f"Keep {RETENTION_COUNT} latest verified automatic backup; replace only after successful verification",
    }
    manifest_path = destination / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest_path.chmod(0o600)
    removed = remove_expired_backups(destination)
    print(f"backup_ok path={destination} bytes={manifest['database_bytes']} removed={len(removed)}")


def main() -> None:
    os.umask(0o077)
    with backup_lock():
        create_backup()


if __name__ == "__main__":
    main()
