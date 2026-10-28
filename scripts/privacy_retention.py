#!/usr/bin/env python3
"""Operación de privacidad. Sin argumentos: informe, sin escrituras ni import de app/db."""
import argparse
import json
import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))


def main():
    from dotenv import load_dotenv
    load_dotenv(APP_DIR / '.env', override=False)
    from db_backend import connect
    from privacy_retention import plan, register_close, apply_plan, validate_backup, ensure_schema
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', default='report', choices=('report', 'init', 'register-close', 'apply'))
    parser.add_argument('--activity', type=int)
    parser.add_argument('--closed-at')
    parser.add_argument('--reason', default='')
    parser.add_argument('--operator', default='')
    parser.add_argument('--hold-reason', default='')
    parser.add_argument('--plan-sha256', default='')
    parser.add_argument('--backup-dir', default='')
    parser.add_argument('--confirm', action='store_true')
    args = parser.parse_args()
    if args.action != 'report' and not args.confirm:
        parser.error('Las modificaciones requieren --confirm')
    class DB:
        def __enter__(self):
            self.conn = connect(os.getenv('DESARROLLO2_SQLITE_PATH') or str(APP_DIR / 'mensajes_aulas.db'))
            if args.action == 'report':
                self.conn.execute('SET TRANSACTION READ ONLY' if hasattr(self.conn, '_conn') else 'PRAGMA query_only=ON')
            return self.conn
        def __exit__(self, kind, *_):
            self.conn.rollback() if kind else self.conn.commit()
            self.conn.close()
    if args.action == 'init':
        ensure_schema(DB)
        print('privacy_retention_schema_ok')
        return
    with DB() as conn:
        if args.action == 'register-close':
            if not args.activity or not args.closed_at:
                parser.error('Indicá actividad y cierre efectivo con zona horaria')
            register_close(conn, args.activity, args.closed_at, args.reason, args.operator, args.hold_reason)
            print(json.dumps({'registered_activity': args.activity}))
        elif args.action == 'apply':
            if not args.activity or not args.plan_sha256 or not args.backup_dir:
                parser.error('Indicá actividad, huella del plan y copia de seguridad')
            ref = validate_backup(args.backup_dir, APP_DIR)
            result = apply_plan(conn, args.activity, args.plan_sha256, args.operator, ref)
            print(json.dumps(result))
        else:
            activities = [args.activity] if args.activity else [r['id'] for r in conn.execute('SELECT id FROM sesiones_actividad ORDER BY id').fetchall()]
            print(json.dumps({'mode': 'read_only', 'activities': [plan(conn, activity) for activity in activities]}, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # No filtrar DSN, credenciales ni filas al journal.
        print('privacy_retention_failed: ' + type(exc).__name__, file=sys.stderr)
        sys.exit(1)
