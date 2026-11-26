"""Origen Cercano, seis meses después (caso 43): pantalla según su consigna, no la genérica ni la del caso 39."""
import os
import tempfile
import unittest
from pathlib import Path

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

ROOT = Path(__file__).resolve().parent
RECORRIDO = {"mecanismo": "produccion_previa", "inicial": False, "ia_habilitada": True, "evidencias": {}}


def pantalla(titulo):
    """La pantalla del estudiante con las mismas marcas que calcula /alumno para ese título."""
    caso = {"titulo": titulo, "descripcion": "Descripción", "consigna": "Consigna"}
    with A.app.test_request_context("/alumno"):
        return A.render_template(
            "alumno.html", username="est@ejemplo.edu", caso_activo=caso, modo_caso_activo=True, entrega=None,
            recorrido=RECORRIDO, evidencias={}, trabajo_asignado={"caso_id": 1}, trabajos_alumno=[],
            session_id_actual=1, caso_id_actual=1,
            es_caso_direccion_general=titulo == A.TITULO_TECNOSUR,
            es_caso_emprendedorismo=titulo == A.TITULO_ORIGEN_CERCANO,
            es_caso_origen_cercano_2=titulo == A.TITULO_ORIGEN_CERCANO_2,
            interlocutores_caso=A.opciones_interlocutores_caso(caso), interlocutor_actual=None,
            sin_asignacion=False, ia_opciones=[], ia_default="openai")


class PantallaCaso43Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = pantalla(A.TITULO_ORIGEN_CERCANO_2)

    def test_el_punto_de_partida_pide_problema_y_sesgos(self):
        self.assertIn("Tu diagnóstico inicial", self.html)
        self.assertIn("qué sesgo ves en la mirada de Lucía y en la de Camila", self.html)
        self.assertNotIn("Tu primera interpretación", self.html)

    def test_la_entrega_pide_numeros_negociacion_y_plan(self):
        entrega = self.html.split('id="pestana-entrega"', 1)[1]
        for parte in ("contribución marginal por caja", "punto de equilibrio", "flujo de fondos de los tres primeros meses",
                      "mejor alternativa a un acuerdo negociado (MAAN)", "objetivo, actividades, indicadores, supuestos y plan B"):
            self.assertIn(parte, entrega)
        self.assertEqual(entrega.count('id="guia-entrega"'), 1)
        self.assertNotIn("Qué alternativa descartaste y por qué", entrega)  # guía genérica de 5 puntos
        self.assertNotIn("¿qué tecnología usarías y para qué?", entrega)  # guía del caso 39

    def test_rol_y_actores_obligatorios(self):
        self.assertIn("Tu rol: conducción de Origen Cercano, seis meses después.", self.html)
        self.assertIn("Camila y el gerente de compras son obligatorios", self.html)
        self.assertIn("Una actividad en tres pasos", self.html)

    def test_conserva_debate_y_pares(self):
        # La actividad 51 ya tiene mensajes en el debate: no se ocultan.
        self.assertIn("abrirPestana(event, 'debate')", self.html)
        self.assertIn('id="pestana-pares"', self.html)

    def test_los_otros_casos_no_cambian(self):
        caso39 = pantalla(A.TITULO_ORIGEN_CERCANO)
        self.assertIn("Tu diagnóstico emprendedor inicial", caso39)
        self.assertIn("¿qué tecnología usarías y para qué?", caso39)
        self.assertNotIn("abrirPestana(event, 'debate')", caso39)
        otro = pantalla("Un caso cualquiera")
        self.assertIn("Tu primera interpretación", otro)
        self.assertIn("Qué alternativa descartaste y por qué", otro)
        self.assertNotIn("contribución marginal por caja", otro)

    def test_la_ruta_reconoce_el_caso_por_su_titulo(self):
        fuente = (ROOT / "app.py").read_text(encoding="utf-8")
        inicio = fuente.index("def alumno():")
        cuerpo = fuente[inicio:inicio + 3000]
        self.assertIn('es_caso_origen_cercano_2=bool(caso_alumno and caso_alumno.get("titulo") == TITULO_ORIGEN_CERCANO_2)', cuerpo)
        self.assertIn('es_caso_emprendedorismo=bool(caso_alumno and caso_alumno.get("titulo") == TITULO_ORIGEN_CERCANO)', cuerpo)


if __name__ == "__main__":
    unittest.main()
