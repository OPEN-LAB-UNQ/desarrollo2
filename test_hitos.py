"""Hitos del diálogo: tres elegidos por el estudiante, uno al azar, sin puntajes y sin pasar por la IA."""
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
import hitos  # noqa: E402
import privacy_export  # noqa: E402
import privacy_retention  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)

ROOT = Path(__file__).resolve().parent
MOTIVO = "Acá cambié de idea porque la pregunta me mostró un supuesto que no había revisado."


def historial(n, sin_respuesta_al_final=False):
    salida = [{"id": 1, "from": "IA", "msg": "Bienvenida"}]
    for i in range(n):
        salida.append({"id": 10 + 2 * i, "from": "Alumno", "msg": f"pregunta {i + 1}"})
        salida.append({"id": 11 + 2 * i, "from": "IA", "msg": f"respuesta {i + 1}"})
    if sin_respuesta_al_final:
        salida.append({"id": 999, "from": "Alumno", "msg": "sin respuesta"})
    return salida


APRENDIZAJE = {"ayudo": "Me ayudó escribir mi idea antes de preguntar y después compararla con la respuesta.",
               "distinto": "La próxima vez voy a buscar un dato del caso antes de proponer una solución."}


def tres(*ids):
    return [{"mensaje_id": i, "motivo": MOTIVO} for i in ids]


class HitosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hitos.ensure_schema(db.DBConn)

    def setUp(self):
        with db.DBConn() as c:
            c.execute("DELETE FROM hitos_dialogo")
            c.execute("DELETE FROM hitos_aprendizaje")

    def confirmar(self, h, elegidos, alumno="a@example.test", aprendizaje=APRENDIZAJE, **kw):
        return hitos.confirmar(db.DBConn, alumno, 1, 1, h, elegidos, aprendizaje, **kw)

    def test_un_intercambio_es_pregunta_con_respuesta(self):
        x = hitos.intercambios(historial(2, sin_respuesta_al_final=True))
        self.assertEqual([(i["numero"], i["estudiante"], i["respuesta"]) for i in x],
                         [(1, "pregunta 1", "respuesta 1"), (2, "pregunta 2", "respuesta 2")])

    def test_el_texto_guardado_escapado_se_lee_normal(self):
        h = [{"id": 1, "from": "Alumno", "msg": "dijo &quot;no&quot; &amp; se fue"}, {"id": 2, "from": "IA", "msg": "**Bien**"}]
        x = hitos.intercambios(h)[0]
        self.assertEqual((x["estudiante"], x["respuesta"]), ('dijo "no" & se fue', "**Bien**"))

    def test_docente_como_ia_no_se_revela_antes_de_tiempo(self):
        h = [{"id": 1, "from": "Alumno", "msg": "hola"},
             {"id": 2, "from": "IA", "msg": "respuesta", "tipo_evento": "respuesta_docente_como_ia"}]
        todos = hitos.intercambios(h)
        self.assertTrue(todos[0]["respondio_docente"])
        self.assertFalse(hitos.para_estudiante(todos, False)[0]["respondio_docente"])
        self.assertTrue(hitos.para_estudiante(todos, True)[0]["respondio_docente"])
        fuente = (ROOT / "app.py").read_text(encoding="utf-8")
        ruta = fuente[fuente.index("def api_alumno_hitos"):fuente.index('@app.route("/api/alumno/retencion"')]
        self.assertEqual(ruta.count("visibles(confirmados)"), 3)  # definición y las dos respuestas
        self.assertIn("hitos.para_estudiante(hitos.intercambios(historial_ia), revelado)", ruta)

    def test_tres_elegidos_y_uno_al_azar_distinto(self):
        resultado = self.confirmar(historial(8), tres(10, 14, 18))
        self.assertEqual(len(resultado["lista"]), 4)
        propios = [h for h in resultado["lista"] if h["origen"] == "estudiante"]
        azar = [h for h in resultado["lista"] if h["origen"] == "azar"]
        self.assertEqual({h["mensaje_id"] for h in propios}, {10, 14, 18})
        self.assertEqual(len(azar), 1)
        self.assertNotIn(azar[0]["mensaje_id"], {10, 14, 18})
        self.assertEqual(azar[0]["motivo"], "")
        self.assertEqual([h["numero"] for h in resultado["lista"]], sorted(h["numero"] for h in resultado["lista"]))

    def test_el_azar_sortea_solo_entre_los_no_elegidos(self):
        vistos = []

        def azar(opciones):
            vistos.extend(opciones)
            return opciones[-1]

        self.confirmar(historial(5), tres(10, 12, 14), azar=azar)
        self.assertEqual(vistos, [16, 18])

    def test_con_tres_intercambios_no_hay_sorteo(self):
        resultado = self.confirmar(historial(3), tres(10, 12, 14))
        self.assertEqual([h["origen"] for h in resultado["lista"]], ["estudiante"] * 3)

    def test_no_se_pueden_cambiar_ni_volver_a_sortear(self):
        self.confirmar(historial(8), tres(10, 12, 14))
        with self.assertRaises(hitos.HitosError) as error:
            self.confirmar(historial(8), tres(16, 18, 20))
        self.assertEqual(error.exception.codigo, 409)
        self.assertEqual(len(hitos.leer(db.DBConn, "a@example.test", 1, 1, historial(8))["lista"]), 4)

    def test_rechaza_selecciones_invalidas(self):
        casos = [
            (historial(2), tres(10, 12, 12)),                      # pocos intercambios
            (historial(6), tres(10, 12)),                          # faltan
            (historial(6), tres(10, 12, 12)),                      # repetidos
            (historial(6), tres(10, 12, 11)),                      # una respuesta, no un intercambio
            (historial(6), tres(10, 12, 5000)),                    # ajeno
            (historial(6), [{"mensaje_id": 10, "motivo": "corto"}] + tres(12, 14)),
            (historial(6), [{"mensaje_id": "10", "motivo": MOTIVO}] + tres(12, 14)),
            (historial(6), [{"mensaje_id": 10, "motivo": "x" * 1201}] + tres(12, 14)),
            (historial(6), None),
        ]
        for h, elegidos in casos:
            with self.assertRaises(hitos.HitosError):
                self.confirmar(h, elegidos)
        self.assertFalse(hitos.marcados(db.DBConn, "a@example.test", 1, 1))

    def test_guarda_como_aprendio(self):
        resultado = self.confirmar(historial(5), tres(10, 12, 14))
        self.assertEqual([a["respuesta"] for a in resultado["aprendizaje"]],
                         [APRENDIZAJE["ayudo"], APRENDIZAJE["distinto"]])
        self.assertEqual([a["pregunta"] for a in resultado["aprendizaje"]], [p for _, p in hitos.PREGUNTAS])

    def test_sin_las_dos_respuestas_no_se_guarda_nada(self):
        for malo in (None, {}, {"ayudo": APRENDIZAJE["ayudo"]}, {**APRENDIZAJE, "distinto": "poco"},
                     {**APRENDIZAJE, "ayudo": "x" * 1201}):
            with self.assertRaises(hitos.HitosError):
                self.confirmar(historial(5), tres(10, 12, 14), aprendizaje=malo)
        self.assertFalse(hitos.marcados(db.DBConn, "a@example.test", 1, 1))
        with db.DBConn() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) AS n FROM hitos_aprendizaje").fetchone()["n"], 0)

    def test_cuenta_lo_conversado_despues(self):
        self.confirmar(historial(4), tres(10, 12, 14))
        leido = hitos.leer(db.DBConn, "a@example.test", 1, 1, historial(7))
        self.assertEqual((leido["intercambios"], leido["posteriores"]), (4, 3))

    def test_cada_estudiante_ve_los_suyos(self):
        self.confirmar(historial(4), tres(10, 12, 14))
        self.assertIsNone(hitos.leer(db.DBConn, "b@example.test", 1, 1, historial(4)))
        self.assertIsNone(hitos.leer(db.DBConn, "a@example.test", 1, 2, historial(4)))


class IntegracionTests(unittest.TestCase):
    def test_rutas_exigen_ingreso(self):
        cliente = same_origin_client(A.app)
        self.assertIn(cliente.get("/api/alumno/hitos").status_code, (302, 400, 401, 403))

    def test_privacidad_exporta_y_depura(self):
        self.assertIn("hitos_dialogo", privacy_export.SUBJECT_TABLES)
        self.assertIn("motivo", privacy_export.REVIEW_FIELDS)
        self.assertIn("hitos_dialogo", privacy_retention.TRANSIENT)
        self.assertIn("hitos_aprendizaje", privacy_export.SUBJECT_TABLES)
        self.assertIn("hitos_aprendizaje", privacy_retention.TRANSIENT)
        self.assertTrue({"ayudo", "distinto"} <= privacy_export.REVIEW_FIELDS)

    def test_se_borra_con_la_actividad_y_con_el_estudiante(self):
        from activity_cleanup import SUBJECT_TABLES
        # La eliminación real de ambos flujos se prueba en test_privacy_regressions.
        self.assertTrue({'hitos_dialogo','hitos_aprendizaje'} <= set(SUBJECT_TABLES))

    def test_apagado_salvo_que_el_docente_lo_active(self):
        alumno = (ROOT / "templates" / "alumno.html").read_text(encoding="utf-8")
        self.assertIn('{% if recorrido.hitos_activos %}', alumno)
        docente = (ROOT / "templates" / "docente.html").read_text(encoding="utf-8")
        self.assertIn('id="diseno-hitos"', docente)
        js = (ROOT / "static" / "js" / "docente_core.js").read_text(encoding="utf-8")
        self.assertEqual(js.count('"singularidad","hitos","sugerir_puntaje"]'), 2)

    def test_los_hitos_no_van_a_la_ia(self):
        fuente = (ROOT / "app.py").read_text(encoding="utf-8")
        for funcion in ("def responder_ia_background", "def api_sugerir_evaluacion_integral"):
            inicio = fuente.index(funcion)
            self.assertNotIn("hitos.", fuente[inicio:inicio + 5000])


if __name__ == "__main__":
    unittest.main()
