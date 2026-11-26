#!/usr/bin/env python3
"""Crea una actividad y deja a una persona docente como responsable. Sin --confirm solo muestra qué haría.

Sirve para la primera actividad de una instalación nueva: el panel docente trabaja sobre actividades
asignadas y una instalación recién creada todavía no tiene ninguna.

  python scripts/crear_actividad.py <correo-docente> --titulo "Mi primera actividad" --confirm

Si no se indica --caso, usa el primer caso disponible (en una instalación nueva, «Caso Inicial»,
que después se edita desde la pestaña Administración del panel docente).
"""
import argparse
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Crea una actividad con una persona docente responsable.")
    parser.add_argument("correo", help="Correo de una cuenta docente ya dada de alta")
    parser.add_argument("--titulo", required=True)
    parser.add_argument("--descripcion", default="")
    parser.add_argument("--caso", type=int, help="Id del caso (por defecto, el primero disponible)")
    parser.add_argument("--confirm", action="store_true", help="Sin esto solo muestra qué haría")
    args = parser.parse_args(argv)

    titulo = args.titulo.strip()
    if not titulo:
        parser.error("El título no puede estar vacío")

    from dotenv import load_dotenv
    load_dotenv(APP_DIR / ".env", override=False)
    import account_auth
    import permisos
    from db import DBConn, crear_sesion
    account_auth.ensure_schema(DBConn)
    permisos.ensure_schema(DBConn)

    with DBConn() as c:
        cuenta = permisos.cuenta_docente_por_correo(c, args.correo)
        if not cuenta:
            parser.error("No existe una cuenta docente con ese correo (alta previa: scripts/alta_docente.py)")
        if args.caso is None:
            caso = c.execute("SELECT id, titulo FROM casos WHERE activo = 1 ORDER BY id LIMIT 1").fetchone()
        else:
            caso = c.execute("SELECT id, titulo FROM casos WHERE id = ?", (args.caso,)).fetchone()
    if not caso:
        parser.error("No se encontró el caso")

    print(f"Actividad: {titulo}\nCaso: {caso['id']} · {caso['titulo']}\nResponsable: {cuenta['email']}")
    if not args.confirm:
        print("\nSin cambios. Repetí con --confirm para crearla.")
        return None
    # No cambia la actividad activa si ya existe otra: solo la primera queda activa por defecto.
    with DBConn() as c:
        primera = c.execute("SELECT COUNT(*) AS c FROM sesiones_actividad").fetchone()["c"] == 0
    sid = crear_sesion(titulo=titulo, caso_id=int(caso["id"]), descripcion=args.descripcion,
                       activar=primera, responsable_id=cuenta["id"], asignado_por="crear_actividad")
    print(f"Actividad creada: {sid}")
    return sid


if __name__ == "__main__":
    main()
