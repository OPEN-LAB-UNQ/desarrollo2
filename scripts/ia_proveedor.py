#!/usr/bin/env python3
"""IA que usan las funciones sin selector (juicio docente, devoluciones, coevaluación, entregas, análisis grupal).
Sin --confirm solo muestra qué haría.

  ia_proveedor.py                                  muestra la IA de la institución y de cada actividad
  ia_proveedor.py renderix --confirm               toda la institución usa la IA local
  ia_proveedor.py renderix --sesion 12 --confirm   solo la actividad 12
  ia_proveedor.py --quitar --sesion 12 --confirm   la actividad 12 vuelve a la de la institución

Orden: actividad, institución, variable IA_PROVEEDOR del .env, OpenAI. Si la IA elegida no responde,
no se usa otra en su lugar.
"""
import argparse
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

PROVEEDORES = ("openai", "renderix")  # mismas claves que AI_PROVIDERS en app.py


def clave(session_id=None):
    return f"ia_proveedor:sesion:{int(session_id)}" if session_id else "ia_proveedor"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("proveedor", nargs="?", choices=PROVEEDORES)
    parser.add_argument("--sesion", type=int, help="id de la actividad (sin esto: toda la institución)")
    parser.add_argument("--quitar", action="store_true", help="borra la elección y vuelve al nivel general")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()

    from dotenv import load_dotenv
    load_dotenv(APP_DIR / ".env", override=False)
    from db import DBConn

    with DBConn() as c:
        if not args.proveedor and not args.quitar:
            filas = c.execute("SELECT clave, valor FROM configuracion WHERE clave = 'ia_proveedor' OR clave LIKE 'ia_proveedor:sesion:%' ORDER BY clave").fetchall()
            if not filas:
                print("Sin elección guardada: se usa IA_PROVEEDOR del .env o, si no está, OpenAI.")
            for f in filas:
                print(f"{f['clave']} = {f['valor']}")
            return
        if args.sesion and not c.execute("SELECT 1 FROM sesiones_actividad WHERE id = ?", (args.sesion,)).fetchone():
            parser.error(f"No existe la actividad {args.sesion}")
        k = clave(args.sesion)
        actual = c.execute("SELECT valor FROM configuracion WHERE clave = ?", (k,)).fetchone()
        nuevo = None if args.quitar else args.proveedor
        print(f"{k}: {actual['valor'] if actual else '(sin elección)'} -> {nuevo or '(sin elección)'}")
        if not args.confirm:
            print("Sin --confirm no se cambió nada.")
            return
        if nuevo:
            c.execute("INSERT INTO configuracion (clave, valor) VALUES (?, ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor", (k, nuevo))
        else:
            c.execute("DELETE FROM configuracion WHERE clave = ?", (k,))
        print("Hecho. Rige desde la próxima llamada, sin reiniciar.")


if __name__ == "__main__":
    main()
