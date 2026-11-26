"""Dirección pública: el LTI puede conservar la suya y las páginas públicas declaran el dominio principal."""
import os
import unittest

import lti

AQUI = os.path.dirname(os.path.abspath(__file__))


class DominioTests(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        os.environ.pop("LTI_BASE_URL", None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)

    def test_lti_conserva_su_propia_direccion(self):
        os.environ["PUBLIC_BASE_URL"] = "https://nuevo.example"
        os.environ["LTI_BASE_URL"] = "https://viejo.example/"
        self.assertEqual(lti.base_url(), "https://viejo.example")

    def test_sin_lti_base_url_usa_la_publica(self):
        os.environ["PUBLIC_BASE_URL"] = "https://nuevo.example/"
        self.assertEqual(lti.base_url(), "https://nuevo.example")

    def test_por_defecto_es_el_dominio_principal(self):
        os.environ.pop("PUBLIC_BASE_URL", None)
        self.assertEqual(lti.base_url(), "https://desarrollo2.com")

    def test_las_paginas_publicas_declaran_el_dominio_principal(self):
        for plantilla, ruta in (("presentacion.html", "latam/presentacion"), ("demostracion.html", "demostracion"),
                                ("metodologia_piloto.html", "metodologia-piloto")):
            texto = open(os.path.join(AQUI, "templates", plantilla), encoding="utf-8").read()
            self.assertIn('rel="canonical" href="https://desarrollo2.com/%s"' % ruta, texto)
            self.assertNotIn("entornodepruebas", texto.split("</head>")[0])


if __name__ == "__main__":
    unittest.main()
