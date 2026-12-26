"""Exportación de los datos de una persona desde el panel y plazo de conservación configurable."""
import json
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import test_modulos as M
import privacy_retention

A = M.A


class ExportarEstudianteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        M.ModulosTests.setUpClass.__func__(M.ModulosTests)

    def pedir(self, quien, email="alumno@x.edu"):
        cliente = M.ModulosTests.cliente(self, quien)
        return cliente.post("/docente/exportar_estudiante", data={"email": email})

    def test_la_administracion_descarga_los_datos(self):
        r = self.pedir("admin@x.edu")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertIn("no-store", r.headers["Cache-Control"])
        datos = json.loads(r.get_data(as_text=True))
        self.assertEqual(datos["subject_identifier"], "alumno@x.edu")
        self.assertEqual(datos["records"]["auth_accounts"][0]["email"], "alumno@x.edu")
        self.assertNotIn("password_hash", r.get_data(as_text=True))

    def test_solo_la_administracion(self):
        for quien in ("docente@x.edu", "alumno@x.edu"):
            self.assertEqual(self.pedir(quien).status_code, 403, quien)

    def test_correo_invalido(self):
        self.assertEqual(self.pedir("admin@x.edu", "nada").status_code, 400)


class PlazoConservacionTests(unittest.TestCase):
    cierre = datetime(2026, 8, 31, tzinfo=timezone.utc)

    def plazo(self, valor):
        with patch.dict(os.environ, {"CONSERVACION_MESES": valor}):
            return privacy_retention.due_date(self.cierre).date().isoformat()

    def test_plazo(self):
        self.assertEqual(self.plazo(""), "2027-08-31")
        self.assertEqual(self.plazo("6"), "2027-02-28")
        self.assertEqual(self.plazo("0"), "2027-08-31")
        self.assertEqual(self.plazo("x"), "2027-08-31")


if __name__ == "__main__":
    unittest.main()
