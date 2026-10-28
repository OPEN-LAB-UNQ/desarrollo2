"""Página pública de privacidad del sitio (visitantes, formulario de contacto, California)."""
import os
import tempfile
import unittest

_fd, _SQLITE = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DESARROLLO2_SQLITE_PATH"] = _SQLITE
os.environ["DESARROLLO2_TESTING"] = "1"
os.environ.pop("DATABASE_URL", None)

import db_backend  # noqa: E402

db_backend.DATABASE_URL = ""

_ENTORNO = dict(os.environ)
import app as A  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)


class PrivacidadSitioTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def setUp(self):
        self.c = A.app.test_client()

    def test_publica_sin_sesion(self):
        r = self.c.get("/privacidad-sitio")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("Privacidad del sitio público", html)
        self.assertIn('id="california"', html)
        self.assertIn("Global Privacy Control", html)
        self.assertIn('lang="en"', html)

    def test_no_toca_el_aviso_versionado(self):
        # El aviso de la aplicación sigue en su versión: esta página va aparte.
        import privacy
        self.assertEqual(privacy.NOTICE_VERSION, "2026-10-28.1")

    def test_enlazada_desde_paginas_publicas(self):
        for ruta in ("/", "/presentacion", "/demostracion", "/metodologia-piloto"):
            r = self.c.get(ruta)
            self.assertIn("/privacidad-sitio", r.get_data(as_text=True), ruta)


if __name__ == "__main__":
    unittest.main()
