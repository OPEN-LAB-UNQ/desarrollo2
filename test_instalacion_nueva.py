"""Una instalación nueva tiene que poder escribir en la base y crear su primera actividad."""
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
# auth_bootstrap guarda una sola fila con id=1 escrito a mano: no necesita numeración automática.
SIN_NUMERACION_A_PROPOSITO = {"auth_bootstrap"}


class TablasTests(unittest.TestCase):
    def test_toda_columna_id_se_numera_sola_en_postgresql(self):
        # En SQLite «INTEGER PRIMARY KEY» se numera solo; en PostgreSQL hace falta AUTOINCREMENT
        # (db_backend lo traduce a columna de identidad).
        faltan = []
        patron = re.compile(r"CREATE TABLE(?: IF NOT EXISTS)?\s+(\w+)\s*\(\s*id\s+INTEGER\s+PRIMARY\s+KEY(?!\s+AUTOINCREMENT)", re.I)
        for archivo in sorted(RAIZ.glob("*.py")):
            if archivo.name.startswith("test_"):
                continue
            for tabla in patron.findall(archivo.read_text(encoding="utf-8")):
                if tabla not in SIN_NUMERACION_A_PROPOSITO:
                    faltan.append(f"{archivo.name}: {tabla}")
        self.assertEqual(faltan, [])


class PrimeraActividadTests(unittest.TestCase):
    def test_alta_docente_y_primera_actividad(self):
        with tempfile.TemporaryDirectory() as carpeta:
            base = os.path.join(carpeta, "nueva.db")
            entorno = dict(os.environ, DESARROLLO2_SQLITE_PATH=base, DATABASE_URL="",
                           DESARROLLO2_TESTING="1", OPENAI_API_KEY="")

            def correr(*argumentos):
                return subprocess.run([sys.executable, *argumentos], cwd=RAIZ, env=entorno,
                                      capture_output=True, text=True, timeout=120)

            alta = correr("scripts/alta_docente.py", "docente@example.invalid", "--confirm")
            self.assertEqual(alta.returncode, 0, alta.stderr)
            vista = correr("scripts/crear_actividad.py", "docente@example.invalid", "--titulo", "Primera")
            self.assertEqual(vista.returncode, 0, vista.stderr)
            with sqlite3.connect(base) as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM sesiones_actividad").fetchone()[0], 0)
            hecha = correr("scripts/crear_actividad.py", "docente@example.invalid", "--titulo", "Primera", "--confirm")
            self.assertEqual(hecha.returncode, 0, hecha.stderr)
            with sqlite3.connect(base) as c:
                self.assertEqual(c.execute("SELECT titulo, activa FROM sesiones_actividad").fetchall(), [("Primera", 1)])
                self.assertEqual(c.execute("SELECT COUNT(*) FROM docentes_actividades").fetchone()[0], 1)
            ajena = correr("scripts/crear_actividad.py", "otra@example.invalid", "--titulo", "No", "--confirm")
            self.assertNotEqual(ajena.returncode, 0)


class ComandosYRutasTests(unittest.TestCase):
    def test_lti_admin_lee_env_antes_de_abrir_la_base(self):
        texto = (RAIZ / "scripts" / "lti_admin.py").read_text(encoding="utf-8")
        self.assertLess(texto.index("load_dotenv(APP_DIR"), texto.index("from db import DBConn"))

    def test_la_demostracion_enlazada_existe_sin_reglas_del_servidor_web(self):
        texto = (RAIZ / "app.py").read_text(encoding="utf-8")
        self.assertIn('@app.route("/latam/demo")', texto)


if __name__ == "__main__":
    unittest.main()
