"""Mejoras de la clase del 27/10: personaje, respuestas cortas y abiertas, instrucción por actividad, panel en vivo."""
from testing_utils import same_origin_client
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
import db  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)

ROOT = Path(__file__).resolve().parent
FUENTE = (ROOT / "app.py").read_text(encoding="utf-8")


class IAEnClaseTests(unittest.TestCase):
    def test_el_personaje_del_caso_tiene_prioridad(self):
        self.assertIn("PERSONAJE (PRIORIDAD MÁXIMA)", A.PROMPT_SISTEMA_IA)
        self.assertNotIn("Sos un tutor socrático virtual", A.PROMPT_SISTEMA_IA)
        self.assertIn("no decís «podemos evaluar»", A.PROMPT_SISTEMA_IA)

    def test_respuestas_cortas_y_preguntas_abiertas(self):
        self.assertIn("entre 40 y 80 palabras", A.PROMPT_SISTEMA_IA)
        self.assertNotIn("70 a 140 palabras", A.PROMPT_SISTEMA_IA)
        self.assertIn("La pregunta tiene que ser ABIERTA", A.PROMPT_SISTEMA_IA)
        self.assertIn("RESPUESTAS CORTAS DEL ESTUDIANTE", A.PROMPT_SISTEMA_IA)

    def test_turno_breve_con_indicacion_puntual(self):
        self.assertIn("una o dos oraciones como máximo", A.BREVE_GUIDANCE)
        inicio = FUENTE.index("def responder_ia_background")
        self.assertIn('elif len((msg or "").split()) < 8:\n            system_prompt += BREVE_GUIDANCE', FUENTE[inicio:inicio + 12000])

    def test_tope_segun_lo_que_escribio_el_estudiante(self):
        self.assertEqual(A.limite_palabras("si"), 45)
        self.assertEqual(A.limite_palabras(""), 45)
        self.assertEqual(A.limite_palabras("creo que conviene empezar por Instagram porque ya tenemos clientes que nos siguen"), 90)

    def test_la_reescritura_no_vuelve_tutor_al_personaje(self):
        inicio = FUENTE.index("def responder_ia_background")
        cuerpo = FUENTE[inicio:inicio + 12000]
        self.assertIn("seguí siendo ese personaje en primera persona", cuerpo)
        self.assertNotIn("Reescribí el borrador como tutor socrático", cuerpo)
        self.assertIn("len(content.split()) > limite_palabras(msg)", cuerpo)
        self.assertIn("get_prompt_marco(session_id)", cuerpo)


class PersonajeTests(unittest.TestCase):
    def test_extrae_el_personaje_del_caso(self):
        caso = {"prompt_ia": "Actuá como Martín, propietario del comercio ficticio Primer Paso Deportes. El estudiante es tu consultor.\n\nInicio..."}
        self.assertTrue(A.personaje_del_caso(caso).startswith("Actuá como Martín, propietario"))
        self.assertEqual(A.personaje_del_caso({"prompt_ia": "Acompañá con preguntas."}), "")
        self.assertEqual(A.personaje_del_caso(None), "")

    def test_el_encabezado_de_actores_solo_en_casos_con_actores(self):
        inicio = FUENTE.index("def responder_ia_background")
        cuerpo = FUENTE[inicio:inicio + 14000]
        self.assertIn("if interlocutor_clave:\n                repair_instruction +=", cuerpo)
        self.assertIn("PERSONAJE QUE HABLA", cuerpo)
        self.assertIn('re.sub(r"^\\s*INTERLOCUTOR ACTUAL', cuerpo)


class InstruccionPorActividadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Dentro de la suite la app puede venir cargada con la base de otro test.
        with db.DBConn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS configuracion (clave TEXT PRIMARY KEY, valor TEXT)")

    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def test_la_instruccion_vale_solo_para_su_actividad(self):
        db.set_config("prompt_marco", "instrucción global vieja")
        db.set_prompt_marco("solo para la 5", 5)
        self.assertEqual(db.get_prompt_marco(5), "solo para la 5")
        self.assertEqual(db.get_prompt_marco(6), "")
        self.assertEqual(db.get_prompt_marco(None), "")
        # La global vieja queda guardada, pero ya no se aplica.
        self.assertEqual(db.get_config("prompt_marco", ""), "instrucción global vieja")


class PanelYPantallaTests(unittest.TestCase):
    def test_tablero_protegido(self):
        r = same_origin_client(A.app).get("/api/docente/tablero")
        self.assertIn(r.status_code, (302, 401, 403))

    def test_panel_tiene_tablero_punto_de_partida_y_texto_para_estudiantes(self):
        docente = (ROOT / "templates" / "docente.html").read_text(encoding="utf-8")
        self.assertIn('id="tablero-clase"', docente)
        self.assertIn('id="punto-partida-docente"', docente)
        self.assertIn('id="reglas-estudiante"', docente)
        js = (ROOT / "static" / "js" / "docente_core.js").read_text(encoding="utf-8")
        self.assertIn("window.cargarTableroClase", js)
        self.assertIn("reglas_estudiante", js)

    def test_el_estudiante_no_ve_las_reglas_tecnicas(self):
        alumno = (ROOT / "templates" / "alumno.html").read_text(encoding="utf-8")
        self.assertNotIn("{{ recorrido.reglas_ia }}", alumno)
        self.assertIn("reglas_estudiante", alumno)


if __name__ == "__main__":
    unittest.main()
