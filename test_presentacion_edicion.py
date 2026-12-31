"""Presentación pública (/presentacion): acompañamiento docente, alcance europeo sin promesas, datos y proveedores de IA,
análisis de la entrega declarado y camino hacia el piloto. Fija los textos aprobados el 23/11/2026."""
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


class PresentacionEdicionTests(unittest.TestCase):
    def setUp(self):
        self.c = same_origin_client(A.app)

    def pagina(self):
        r = self.c.get("/presentacion")
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)

    def test_encuadre_de_acompanamiento_docente(self):
        h = self.pagina()
        for frase in ("El docente diseña la propuesta, interpreta el recorrido e interviene pedagógicamente durante el proceso.",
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

    def test_aportes_conceptuales_del_29_11(self):
        h = self.pagina()
        for frase in ("Comprender los aprendizajes", "El desafío es generar condiciones pedagógicas para pensar y aprender con IA.",
                      "Evaluación e IA: mediaciones para la construcción del conocimiento",
                      "Antes de elegir la tecnología, una decisión pedagógica.", "Mediación dialógica con IA",
                      "Apoyo a la interpretación pedagógica", "no son por sí solos evidencias de aprendizaje",
                      "no de control permanente", "oportunidades para enseñar y aprender",
                      "ni que su aporte al aprendizaje esté validado", "iniciativa de extensión"):
            self.assertIn(frase, h, frase)
        self.assertNotIn("iniciativa de investigación", h)

    def test_cuenta_hitos_y_lista_del_curso_con_sus_limites(self):
        h = self.pagina()
        for frase in ('id="hitos"', 'id="lista-curso"', 'href="#lista-curso"', "todavía sin uso con un curso",
                      "el sistema suma uno al azar", "no se envían a la IA", "hasta ocho criterios",
                      "No califica:", "no lee el diálogo entero si es más largo", "Puede equivocarse, también al citar"):
            self.assertIn(frase, h, frase)
        import hitos
        import lista_curso
        for _, pregunta in hitos.PREGUNTAS:
            self.assertIn("«%s»" % pregunta, h)
        self.assertEqual((hitos.ELEGIDOS, lista_curso.CRITERIOS_MAXIMO, lista_curso.RECIENTES), (3, 8, 20))

    def test_alcance_europeo_sin_promesas(self):
        h = self.pagina()
        self.assertIn("Este servicio se ofrece hoy en América Latina. Todavía no se ofrece en la Unión Europea, el resto de Europa ni Estados Unidos", h)
        self.assertNotIn("Por ahora no opera", h)
        self.assertNotIn("normativa europea está en preparación", h)

    def test_datos_y_proveedores_de_ia(self):
        h = self.pagina()
        for frase in ("Qué se hace con los datos",
                      "hoy OpenAI",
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
