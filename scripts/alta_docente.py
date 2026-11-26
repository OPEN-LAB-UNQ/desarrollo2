#!/usr/bin/env python3
"""Alta de cuentas docentes. No fija contraseña: la persona la crea con el enlace por correo."""
import argparse
import secrets
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("correos", nargs="+", help="Correos de las personas docentes a habilitar")
    parser.add_argument("--confirm", action="store_true", help="Sin esto solo muestra qué haría")
    args = parser.parse_args()

    from dotenv import load_dotenv
    load_dotenv(APP_DIR / ".env", override=False)
    import account_auth as auth
    from db import DBConn
    # En una instalación recién creada este puede ser el primer paso: crea las tablas de cuentas.
    auth.ensure_schema(DBConn)

    correos = [auth.normalize_email(c) for c in args.correos]
    if not all(correos):
        parser.error("Hay un correo inválido")
    with DBConn() as c:
        existentes = {r["email"] for r in c.execute(
            "SELECT email FROM auth_accounts WHERE role='docente'").fetchall()}
    nuevos = [e for e in correos if e not in existentes]
    for e in correos:
        print(("ya existe   " if e in existentes else "a dar de alta") + "  " + e)
    if not args.confirm:
        print("\nSin cambios. Repetí con --confirm para aplicar.")
        return
    with DBConn() as c:
        for e in nuevos:
            # Contraseña inicial aleatoria y desconocida: solo sirve el enlace de primer ingreso.
            auth.provision(c, e, "docente", auth.password_hash(secrets.token_urlsafe(40)))
    print(f"\nAltas aplicadas: {len(nuevos)}. Cada docente pide su enlace en /cuenta/acceso con rol docente.")


if __name__ == "__main__":
    main()
