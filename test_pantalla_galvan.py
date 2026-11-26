"""Distribuidora Galván (caso 45): pantalla según su consigna, no la genérica ni la de TecnoSur."""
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
            es_caso_galvan=titulo == A.TITULO_FERRARO,
            interlocutores_caso=A.opciones_interlocutores_caso(caso), interlocutor_actual=None,
            sin_asignacion=False, ia_opciones=[], ia_default="openai")


class PantallaGalvanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = pantalla(A.TITULO_FERRARO)

    def test_punto_de_partida_y_rol(self):
        self.assertIn("Tu encuadre inicial como Director/a General", self.html)
        self.assertIn("problema real (tecnológico, de sucesión o de canal)", self.html)
        self.assertIn("Tu rol: Director/a General de Distribuidora Galván.", self.html)
        self.assertNotIn("TecnoSur", self.html)
        self.assertNotIn("Tu primera interpretación", self.html)

    def test_la_entrega_sigue_la_consigna(self):
        entrega = self.html.split('id="pestana-entrega"', 1)[1]
        for parte in ("qué se deja de hacer", "cinco fuerzas de Porter", "la IA crea valor real",
                      "rol de los vendedores", "potencial de situación", "cambió una condición del caso"):
            self.assertIn(parte, entrega)
        self.assertEqual(entrega.count('id="guia-entrega"'), 1)
        self.assertNotIn("Qué alternativa descartaste y por qué", entrega)

    def test_tecnosur_no_cambia(self):
        tecnosur = pantalla(A.TITULO_TECNOSUR)
        self.assertIn("Tu rol: Director/a General de TecnoSur.", tecnosur)
        self.assertIn("Qué alternativa descartaste y por qué", tecnosur)
        self.assertNotIn("Distribuidora Galván", tecnosur)

    def test_la_ruta_reconoce_el_caso_por_su_titulo(self):
        fuente = (ROOT / "app.py").read_text(encoding="utf-8")
        inicio = fuente.index("def alumno():")
        self.assertIn('es_caso_galvan=bool(caso_alumno and caso_alumno.get("titulo") == TITULO_FERRARO)', fuente[inicio:inicio + 3000])


if __name__ == "__main__":
    unittest.main()
