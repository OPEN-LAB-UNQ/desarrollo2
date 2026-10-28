#!/usr/bin/env python3
"""Vacía la etiqueta automática «calidad_general» (Excelente/Adecuada/Insuficiente) de las entregas históricas.

La columna se conserva. Hacer un respaldo antes de aplicar: el valor anterior no se puede recuperar desde la aplicación.
"""
import argparse
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

CON_ETIQUETA = "calidad_general IS NOT NULL AND TRIM(calidad_general) <> ''"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm", action="store_true", help="Sin esto solo muestra qué haría")
    args = parser.parse_args()

    from dotenv import load_dotenv
    load_dotenv(APP_DIR / ".env", override=False)
    from db import DBConn

    with DBConn() as c:
        total = c.execute("SELECT COUNT(*) AS n FROM entregas_finales").fetchone()["n"]
        filas = c.execute(
            f"SELECT calidad_general AS etiqueta, COUNT(*) AS n FROM entregas_finales WHERE {CON_ETIQUETA} "
            "GROUP BY calidad_general ORDER BY n DESC").fetchall()
    con_etiqueta = sum(int(f["n"]) for f in filas)
    print(f"Entregas: {total}. Con etiqueta automática: {con_etiqueta}.")
    for f in filas:
        print(f"  {f['n']:>5}  {f['etiqueta']}")
    if not args.confirm:
        print("\nSin cambios. Repetí con --confirm para vaciarlas.")
        return
    with DBConn() as c:
        c.execute(f"UPDATE entregas_finales SET calidad_general = '' WHERE {CON_ETIQUETA}")
    print(f"\nEtiquetas vaciadas: {con_etiqueta}. La columna queda, sin valores.")


if __name__ == "__main__":
    main()
