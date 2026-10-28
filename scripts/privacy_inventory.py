#!/usr/bin/env python3
"""Inventario de metadatos: no importa app/db, no modifica datos ni lee textos de alumnos."""
import argparse
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path


def backup_metadata(root):
    root = Path(root)
    result = []
    if not root.exists():
        return result
    for item in sorted(root.iterdir()):
        info = item.lstat()
        entry = dict(name=item.name, mode=oct(stat.S_IMODE(info.st_mode)),
                     modified_utc=datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
                     files=0, bytes=0, symlinks=0, readable_by_group_or_others=0,
                     database_files=0, credential_files=0)
        if item.is_symlink():
            entry['symlinks'] = 1
        else:
            paths = [item] if item.is_file() else item.rglob('*')
            for path in paths:
                meta = path.lstat()
                if stat.S_ISLNK(meta.st_mode):
                    entry['symlinks'] += 1
                elif stat.S_ISREG(meta.st_mode):
                    entry['files'] += 1
                    entry['bytes'] += meta.st_size
                    entry['readable_by_group_or_others'] += bool(meta.st_mode & 0o044)
                    entry['database_files'] += path.suffix.lower() in ('.db', '.sqlite', '.sqlite3', '.dump', '.sql')
                    entry['credential_files'] += path.name in ('.env', '.renderix_api_key')
        # Permisos de archivos no equivalen a exposición: revisar también directorios padres.
        result.append(entry)
    return result


def database_metadata(url):
    import psycopg2
    from psycopg2 import sql
    conn = psycopg2.connect(url, connect_timeout=5)
    conn.set_session(readonly=True, autocommit=False)
    try:
        with conn.cursor() as cursor:
            cursor.execute("SET LOCAL statement_timeout = '10s'")
            cursor.execute("SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name,ordinal_position")
            tables = {}
            for table, column, kind in cursor.fetchall():
                tables.setdefault(table, {'columns': [], 'rows': None})['columns'].append([column, kind])
            for table in tables:
                cursor.execute(sql.SQL('SELECT count(*) FROM public.{}').format(sql.Identifier(table)))
                tables[table]['rows'] = cursor.fetchone()[0]
            return tables
    finally:
        conn.rollback()
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app-dir', default='/home/desarrollo2')
    parser.add_argument('--skip-database', action='store_true')
    args = parser.parse_args()
    root = Path(args.app_dir)
    report = {'generated_at_utc': datetime.now(timezone.utc).isoformat(),
              'mode': 'read_only_metadata', 'backup_groups': backup_metadata(root / 'backups')}
    if not args.skip_database:
        from dotenv import dotenv_values
        config = dotenv_values(root / '.env')
        url = config.get('DATABASE_URL')
        if not url:
            raise RuntimeError('PostgreSQL no configurado')
        report['tables'] = database_metadata(url)
        report['config_presence'] = {key: bool(config.get(key)) for key in
                                     ('FLASK_SECRET_KEY', 'OPENAI_API_KEY', 'SMTP_PASSWORD')}
        report['email_access_enabled'] = config.get('EMAIL_ACCESS_ENABLED') == '1'
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Nunca imprimir una excepción de conexión que pueda contener credenciales.
        import sys
        print('privacy_inventory_failed: ' + type(exc).__name__, file=sys.stderr)
        sys.exit(1)
