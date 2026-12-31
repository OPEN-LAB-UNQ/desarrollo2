"""Filminas web (/filminas): ocho filminas con el vocabulario acordado, sin promesas, navegables con el teclado."""
from testing_utils import same_origin_client
import os
import re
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


class FilminasTests(unittest.TestCase):
    def setUp(self):
        self.c = same_origin_client(A.app)

    def pagina(self):
        r = self.c.get("/filminas")
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)

    def test_son_ocho_filminas_con_su_etiqueta(self):
        h = self.pagina()
        self.assertEqual(len(re.findall(r'<section class="slide ', h)), 8)
        for i in range(1, 9):
            self.assertIn('aria-label="Filmina %d de 8' % i, h)

    def test_las_ideas_centrales_estan(self):
        h = self.pagina()
        for frase in ("Comprender los aprendizajes", "para orientar la enseñanza.", "¿Qué preguntas, decisiones y revisiones dejó?",
                      "cuando el docente los interpreta en su contexto", "Tres responsabilidades que no se confunden", "Antes, durante y después de la IA",
                      "Mediación dialógica con IA", "203 de 210", "fundamenta su juicio evaluativo", "Probalo con tu materia",
                      "entorno tecnopedagógico para diseñar situaciones de enseñanza y evaluación mediadas por IA", "licencia MIT", "LTI 1.3"):
            self.assertIn(frase, h, frase)

    def test_vocabulario_acordado_y_alcance(self):
        h = self.pagina()
        for prohibida in ("verificar el aprendizaje", "score", "plataforma", "Por ahora no opera",
                          "entorno de evaluación"):
            self.assertNotIn(prohibida, h, prohibida)
        self.assertIn("Este servicio se ofrece hoy en América Latina. Todavía no se ofrece en la Unión Europea, el resto de Europa ni Estados Unidos", h)

    def test_navegacion_con_el_teclado_y_botones(self):
        h = self.pagina()
        for marca in ("ArrowRight", "ArrowLeft", 'id="ant"', 'id="sig"', 'aria-label="Filmina anterior"',
                      'aria-label="Filmina siguiente"', "Pantalla completa", "prefers-reduced-motion"):
            self.assertIn(marca, h, marca)

    def test_ejemplo_de_chat_marcado_como_recreado(self):
        self.assertIn("Ejemplo recreado a partir del caso ficticio", self.pagina())

    def test_notas_del_orador_y_enlaces(self):
        h = self.pagina()
        self.assertEqual(h.count('class="notas"'), 8)
        self.assertNotIn('href="/resumen"', h)
        for destino in ('href="/latam/demo"', 'href="/latam/presentacion"', 'href="/privacidad-sitio"'):
            self.assertIn(destino, h, destino)

    def test_no_se_indexa_hasta_decidirlo(self):
        self.assertIn('<meta name="robots" content="noindex">', self.pagina())


if __name__ == "__main__":
    unittest.main()
