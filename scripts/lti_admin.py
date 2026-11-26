"""Administración de LTI 1.3 desde la terminal del servidor.

Uso (lee el archivo .env de la aplicación; las variables ya definidas en el entorno tienen prioridad):
  python scripts/lti_admin.py clave                       # crea la clave privada de la herramienta (una sola vez)
  python scripts/lti_admin.py datos                       # direcciones que se cargan en Moodle
  python scripts/lti_admin.py agregar --nombre "Moodle UNQ" --issuer https://moodle.ejemplo \\
      --client-id XXXX --deployment 1 --actividad 46       # registra una plataforma (Moodle: URLs estándar)
  python scripts/lti_admin.py curso --plataforma 1 --curso 123 --actividad 47   # vincula un curso con otra actividad
  python scripts/lti_admin.py listar
  python scripts/lti_admin.py desactivar --plataforma 1
"""
import argparse
import json
import sys
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

from dotenv import load_dotenv  # noqa: E402

# Antes de importar la base: .env define la conexión y la dirección pública.
load_dotenv(APP_DIR / ".env", override=False)

import lti  # noqa: E402
from db import DBConn  # noqa: E402


def moodle_urls(issuer):
    base = issuer.rstrip("/")
    return base + "/mod/lti/auth.php", base + "/mod/lti/token.php", base + "/mod/lti/certs.php"


def main(argv=None):
    ap = argparse.ArgumentParser(description="LTI 1.3 de Desarrollo2")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("clave")
    sub.add_parser("datos")
    sub.add_parser("listar")
    a = sub.add_parser("agregar")
    a.add_argument("--nombre", required=True)
    a.add_argument("--issuer", required=True, help="URL del Moodle (Platform ID)")
    a.add_argument("--client-id", required=True)
    a.add_argument("--deployment", action="append", default=[], help="Deployment ID (se puede repetir)")
    a.add_argument("--actividad", type=int, help="Actividad de Desarrollo2 por defecto (session_id)")
    a.add_argument("--auth-url")
    a.add_argument("--token-url")
    a.add_argument("--jwks-url")
    c = sub.add_parser("curso")
    c.add_argument("--plataforma", type=int, required=True)
    c.add_argument("--curso", required=True, help="Id del curso en el aula virtual (context id)")
    c.add_argument("--actividad", type=int, required=True)
    d = sub.add_parser("desactivar")
    d.add_argument("--plataforma", type=int, required=True)
    args = ap.parse_args(argv)

    if args.cmd == "clave":
        print("Clave creada en", lti.generate_key())
        return
    if args.cmd == "datos":
        base = lti.base_url()
        print("Tool URL / Redirection URI:", base + "/lti/launch")
        print("Initiate login URL:        ", base + "/lti/login")
        print("Public keyset URL:         ", base + "/lti/jwks")
        print("LTI version: LTI 1.3 · Public key type: Keyset URL · Content selection: no")
        print("Privacidad: compartir correo del usuario = Siempre; nombre = Nunca; notas = Siempre")
        return
    lti.ensure_schema(DBConn)
    with DBConn() as conn:
        if args.cmd == "agregar":
            auth, token, jwks = moodle_urls(args.issuer)
            conn.execute("""INSERT INTO lti_platforms(nombre, issuer, client_id, auth_login_url, auth_token_url, jwks_url,
                    deployment_ids, session_id, enabled, created_at) VALUES(?,?,?,?,?,?,?,?,1,?)""",
                         (args.nombre, args.issuer.rstrip("/"), args.client_id, args.auth_url or auth,
                          args.token_url or token, args.jwks_url or jwks, json.dumps(args.deployment),
                          args.actividad, time.time()))
            print("Plataforma registrada.")
        elif args.cmd == "curso":
            conn.execute("""INSERT INTO lti_contexts(platform_id, context_id, titulo, session_id, created_at)
                VALUES(?,?,'',?,?) ON CONFLICT(platform_id, context_id) DO UPDATE SET session_id=excluded.session_id""",
                         (args.plataforma, args.curso, args.actividad, time.time()))
            print("Curso vinculado.")
        elif args.cmd == "desactivar":
            conn.execute("UPDATE lti_platforms SET enabled=0 WHERE id=?", (args.plataforma,))
            print("Plataforma desactivada.")
        rows = conn.execute("SELECT id, nombre, issuer, client_id, deployment_ids, session_id, enabled FROM lti_platforms ORDER BY id").fetchall()
        for r in rows:
            print(dict(r))
        for r in conn.execute("SELECT platform_id, context_id, titulo, session_id FROM lti_contexts ORDER BY id").fetchall():
            print("  curso", dict(r))


if __name__ == "__main__":
    main()
