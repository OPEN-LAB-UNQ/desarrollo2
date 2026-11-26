#!/usr/bin/env python3
"""Gestión de permisos docente-actividad desde la consola. Sin --confirm solo muestra qué haría.

  asignar_actividades_historicas.py <correo>                      responsable de toda actividad sin asignación
  asignar_docente.py <correo> <session_id> --permiso codocente     asigna o cambia el permiso en una actividad
  alta_administrador.py <correo>                                   rol administrador (todas las actividades)
"""
import argparse
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))


def _preparar():
    from dotenv import load_dotenv
    load_dotenv(APP_DIR / ".env", override=False)
    import account_auth
    import permisos
    from db import DBConn
    account_auth.ensure_schema(DBConn)
    permisos.ensure_schema(DBConn)
    return permisos, DBConn


def _cuenta(permisos, c, correo, parser):
    cuenta = permisos.cuenta_docente_por_correo(c, correo)
    if not cuenta:
        parser.error("No existe una cuenta docente con ese correo (alta previa: scripts/alta_docente.py)")
    return cuenta


def historicas(argv=None):
    parser = argparse.ArgumentParser(description="Asigna como responsable todas las actividades sin asignación.")
    parser.add_argument("correo")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    permisos, DBConn = _preparar()
    with DBConn() as c:
        cuenta = _cuenta(permisos, c, args.correo, parser)
        pendientes = permisos.actividades_sin_asignacion(c)
    for a in pendientes:
        print(f"a asignar  {a['id']:>4}  {a['titulo'] or '(sin título)'}")
    if not pendientes:
        print("No hay actividades sin asignación.")
        return
    if not args.confirm:
        print(f"\nSin cambios: {len(pendientes)} actividades. Repetí con --confirm para aplicar.")
        return
    with DBConn() as c:
        for a in pendientes:
            permisos.asignar(c, cuenta["id"], a["id"], "responsable", "asignar_actividades_historicas")
    print(f"\nAsignadas {len(pendientes)} actividades a {cuenta['email']} como responsable.")


def docente(argv=None):
    parser = argparse.ArgumentParser(description="Asigna o cambia el permiso de un docente en una actividad.")
    parser.add_argument("correo")
    parser.add_argument("session_id", type=int)
    parser.add_argument("--permiso", choices=("codocente", "responsable"), default="codocente")
    parser.add_argument("--quitar", action="store_true", help="Quita la asignación en lugar de crearla")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    permisos, DBConn = _preparar()
    with DBConn() as c:
        cuenta = _cuenta(permisos, c, args.correo, parser)
        actual = permisos.permiso_en(c, cuenta["id"], args.session_id)
        existe = c.execute("SELECT titulo FROM sesiones_actividad WHERE id=?", (args.session_id,)).fetchone()
    if not existe:
        parser.error("Actividad inexistente")
    print(f"actividad {args.session_id} ({existe['titulo'] or 'sin título'}) · {cuenta['email']}: {actual or 'sin permiso'} -> "
          f"{'quitar' if args.quitar else args.permiso}")
    if not args.confirm:
        print("\nSin cambios. Repetí con --confirm para aplicar.")
        return
    with DBConn() as c:
        if args.quitar:
            permisos.quitar(c, cuenta["id"], args.session_id)
        else:
            permisos.asignar(c, cuenta["id"], args.session_id, args.permiso, "asignar_docente")
    print("Aplicado.")


def administrador(argv=None):
    parser = argparse.ArgumentParser(description="Da el rol administrador a una cuenta docente.")
    parser.add_argument("correo")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    permisos, DBConn = _preparar()
    with DBConn() as c:
        cuenta = _cuenta(permisos, c, args.correo, parser)
        ya = permisos.es_administrador(c, cuenta["id"])
    print(f"{cuenta['email']}: {'ya es administrador' if ya else 'a dar de alta como administrador'}")
    if not args.confirm or ya:
        if not ya:
            print("\nSin cambios. Repetí con --confirm para aplicar.")
        return
    with DBConn() as c:
        permisos.alta_administrador(c, cuenta["id"], "alta_administrador")
    print("Aplicado.")


COMANDOS = {"asignar_actividades_historicas": historicas, "asignar_docente": docente, "alta_administrador": administrador}

if __name__ == "__main__":
    COMANDOS[Path(sys.argv[0]).stem]()
