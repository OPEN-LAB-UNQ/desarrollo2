"""Presentación pública (/presentacion): acompañamiento docente, alcance europeo sin promesas, datos y proveedores de IA,
análisis de la entrega declarado y camino hacia el piloto. Fija los textos aprobados el 23/11/2026."""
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


class PresentacionEdicionTests(unittest.TestCase):
    def setUp(self):
        self.c = A.app.test_client()

    def pagina(self):
        r = self.c.get("/presentacion")
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)

    def test_encuadre_de_acompanamiento_docente(self):
        h = self.pagina()
        for frase in ("El docente define la propuesta, observa el recorrido e interviene para acompañar el aprendizaje.",
                      "La IA acompaña. El estudiante conduce su trabajo y el docente conserva la decisión pedagógica.",
                      "borradores de devolución",
                      "interviene y da devolución",
                      "criterio propio"):
            self.assertIn(frase, h, frase)
        for vieja in ("diseñar, acompañar y evaluar actividades",
                      "con seguimiento y evaluación docente",
                      "reflexión metacognitiva, bajo supervisión docente",
                      "interviene y evalúa",
                      "supervisión docente",
                      "para evaluar con criterio propio"):
            self.assertNotIn(vieja, h, vieja)

    def test_alcance_europeo_sin_promesas(self):
        h = self.pagina()
        self.assertIn("No se ofrece en la Unión Europea ni en Estados Unidos", h)
        self.assertNotIn("Por ahora no opera", h)
        self.assertNotIn("normativa europea está en preparación", h)

    def test_datos_y_proveedores_de_ia(self):
        h = self.pagina()
        for frase in ("Qué se hace con los datos",
                      "OpenAI o la pasarela Renderix",
                      "pueden tratar información fuera de Argentina",
                      "seudonimización, no anonimización",
                      "IA local"):
            self.assertIn(frase, h, frase)

    def test_analisis_de_la_entrega_esta_declarado(self):
        h = self.pagina()
        for frase in ("Al entregar,",
                      "no califica ni asigna una etiqueta de calidad",
                      "El chat privado con el docente no se envía a la IA"):
            self.assertIn(frase, h, frase)

    def test_camino_hacia_el_piloto(self):
        h = self.pagina()
        for frase in ("Sumar mi materia a un piloto", 'href="#prueba-institucional"', "Cómo se empieza", "Más funciones y orientaciones"):
            self.assertIn(frase, h, frase)
        self.assertIn('id="prueba-institucional"', h)


if __name__ == "__main__":
    unittest.main()
