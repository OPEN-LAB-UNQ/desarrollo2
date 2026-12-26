import hashlib
import importlib
import logging
import unittest
from pathlib import Path

import seudonimos


class SecretosTests(unittest.TestCase):
    def test_sin_clave_fuera_de_pruebas_no_arranca(self):
        with self.assertRaises(SystemExit) as ctx:
            seudonimos.resolver_secretos({}, logging.getLogger("t"))
        self.assertEqual(ctx.exception.code, 1)

    def test_sin_clave_en_pruebas_usa_clave_efimera(self):
        clave, seudo = seudonimos.resolver_secretos({"DESARROLLO2_TESTING": "1"})
        self.assertEqual(len(clave), 64)
        self.assertEqual(clave, seudo)

    def test_seudonimo_secreto_opcional_con_continuidad(self):
        self.assertEqual(seudonimos.resolver_secretos({"FLASK_SECRET_KEY": "k"}), ("k", "k"))
        self.assertEqual(seudonimos.resolver_secretos({"FLASK_SECRET_KEY": "k", "SEUDONIMO_SECRETO": "s"}), ("k", "s"))


class SeudonimosTests(unittest.TestCase):
    def test_estables_tras_recargar_el_modulo(self):
        a = seudonimos.seudonimo_ia("Alumna@Ejemplo.edu", "s")
        importlib.reload(seudonimos)
        self.assertEqual(a, seudonimos.seudonimo_ia(" alumna@ejemplo.edu ", "s"))
        self.assertNotIn("ejemplo", a)
        self.assertTrue(a.startswith("estudiante-"))
        self.assertNotEqual(a, seudonimos.seudonimo_ia("otra@ejemplo.edu", "s"))
        self.assertNotEqual(a, seudonimos.seudonimo_ia("Alumna@Ejemplo.edu", "otro"))

    def test_formatos_identicos_a_los_historicos(self):
        # Fórmulas tal como estaban en app.py antes de centralizarlas.
        legado_ia = "estudiante-" + hashlib.sha256(("s|" + "Alumna@Ejemplo.edu".strip().lower()).encode("utf-8")).hexdigest()[:12]
        legado_export = hashlib.sha256(("s|" + "Alumna@Ejemplo.edu".lower()).encode("utf-8")).hexdigest()[:12]
        self.assertEqual(seudonimos.seudonimo_ia("Alumna@Ejemplo.edu", "s"), legado_ia)
        self.assertEqual(seudonimos.seudonimo_exportacion("Alumna@Ejemplo.edu", "s"), legado_export)
        self.assertEqual(len(legado_export), 12)
        self.assertNotIn("-", legado_export)

    def test_app_no_calcula_seudonimos_por_su_cuenta(self):
        fuente = (Path(__file__).parent / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("ALUMNO: {alumno_id}", fuente)
        self.assertEqual(fuente.count("ALUMNO: {seudonimo_ia(alumno_id)}"), 3)  # evaluación, devolución y puntaje sugerido
        self.assertNotIn("hashlib.sha256((str(app.secret_key)", fuente)
        self.assertIn("seudonimos.seudonimo_exportacion(", fuente)


if __name__ == "__main__":
    unittest.main()
