#!/usr/bin/env python3
"""Exportador interno de acceso: correo por stdin, revisión manual, archivos privados."""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path('/home/desarrollo2')
OUTPUT = Path('/var/lib/desarrollo2-privacy/expedientes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', required=True, help='Referencia de solicitud, sin nombre ni correo')
    parser.add_argument('--operator', required=True)
    parser.add_argument('--identity-verified', action='store_true')
    args = parser.parse_args()
    if os.geteuid() != 0 or not args.identity_verified:
        parser.error('Solo operador administrador y solicitud con identidad verificada')
    if not re.fullmatch(r'DER-\d{4}-[A-Z0-9-]{1,30}', args.case):
        parser.error('Referencia inválida: DER-año-código')
    email = sys.stdin.readline(300).strip()
    sys.path.insert(0, str(ROOT))
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env', override=True)
    from db_backend import connect
    from privacy_export import collect, save_review_bundle
    conn = connect(str(ROOT / 'mensajes_aulas.db'))
    try:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY' if hasattr(conn, '_conn') else 'PRAGMA query_only=ON')
        if hasattr(conn, '_conn'):
            conn.execute("SET LOCAL statement_timeout = '30s'")
        result = collect(conn, email)
    finally:
        conn.rollback()
        conn.close()
    path = save_review_bundle(OUTPUT / args.case, result, args.operator)
    print(json.dumps({'status': 'manual_review_required', 'private_file': str(path), 'counts': result['counts']}))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('privacy_export_failed:' + type(exc).__name__, file=sys.stderr)
        sys.exit(1)
