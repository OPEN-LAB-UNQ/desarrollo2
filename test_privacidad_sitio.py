"""Página pública de privacidad del sitio (visitantes, formulario de contacto, alcance y otros países)."""
from testing_utils import same_origin_client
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
        self.c = same_origin_client(A.app)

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
        self.assertEqual(privacy.NOTICE_VERSION, "2026-12-28.1")

    def test_enlazada_desde_paginas_publicas(self):
        for ruta in ("/latam", "/latam/presentacion", "/filminas", "/demostracion", "/metodologia-piloto"):
            r = self.c.get(ruta)
            self.assertEqual(r.status_code, 200, ruta)
            self.assertIn("/privacidad-sitio", r.get_data(as_text=True), ruta)

    def test_alcance_en_proceso_y_fuera_de_ue_y_eeuu(self):
        # La presentación ya no promete nada futuro («No se ofrece…», 23/11/2026); la página de privacidad del sitio conserva su redacción.
        frases = {"/privacidad-sitio": "Este servicio se ofrece hoy en América Latina. Todavía no se ofrece en la Unión Europea, el resto de Europa ni Estados Unidos",
                  "/presentacion": "Este servicio se ofrece hoy en América Latina. Todavía no se ofrece en la Unión Europea, el resto de Europa ni Estados Unidos"}
        for ruta, frase in frases.items():
            html = self.c.get(ruta).get_data(as_text=True)
            self.assertIn(frase, html, ruta)
            self.assertIn("en proceso", html, ruta)
        sitio = self.c.get("/privacidad-sitio").get_data(as_text=True)
        self.assertIn('id="alcance"', sitio)
        self.assertLess(sitio.index('id="alcance"'), sitio.index('id="california"'))  # el alcance va primero
        self.assertIn("It is not yet offered in the European Union, the rest of Europe or the United States", sitio)
        self.assertNotIn("normativa europea está en preparación", sitio)
        self.assertNotIn("Visitantes de California y de otros lugares", sitio)


if __name__ == "__main__":
    unittest.main()
