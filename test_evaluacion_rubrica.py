import json
import os
import tempfile
import unittest

_fd, _SQLITE = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DESARROLLO2_SQLITE_PATH"] = _SQLITE  # antes de importar db: nunca tocar la base real

import db_backend  # noqa: E402
db_backend.DATABASE_URL = ""
import db  # noqa: E402
from evaluation_contract import calcular_puntaje_rubrica, criterios_desde_rubrica, validar_payload_evaluacion  # noqa: E402

RUBRICA = """Valoración cualitativa del desempeño en el rol de Dirección General:
- Conducción del comité: formula preguntas pertinentes a cada área.
- Integración directiva: articula perspectivas funcionales.
- Construcción del problema: supera la decisión binaria.
- Actores y tensiones: relaciona áreas e intereses.
- Uso de información: diferencia datos, supuestos e información faltante.
- Alternativas y gobierno: compara cursos de acción.
- Riesgo e incertidumbre: explicita qué riesgos asumir.
- Revisión: muestra cambios entre producción inicial y final.
- Transferencia: aplica los criterios a una situación nueva sin IA."""


class RubricaContratoTests(unittest.TestCase):
    def test_extrae_los_nueve_criterios(self):
        criterios = criterios_desde_rubrica(RUBRICA)
        self.assertEqual(len(criterios), 9)
        self.assertEqual(criterios[0]["id"], "conduccion_del_comite")
        self.assertEqual(criterios[-1]["nombre"], "Transferencia")

    def test_rubricas_sin_criterios_usan_formulario_clasico(self):
        self.assertEqual(criterios_desde_rubrica("Rúbrica"), [])
        self.assertEqual(criterios_desde_rubrica("Total: 35\n- Claridad: se entiende"), [])

    def test_escala_al_total_del_caso(self):
        criterios = criterios_desde_rubrica(RUBRICA)
        ids = [c["id"] for c in criterios]
        self.assertEqual(calcular_puntaje_rubrica({i: 5 for i in ids}, criterios, 35), 35)
        self.assertEqual(calcular_puntaje_rubrica({i: 0 for i in ids}, criterios, 35), 0)
        self.assertEqual(calcular_puntaje_rubrica({i: 3 for i in ids}, criterios, 35), 21)
        self.assertEqual(calcular_puntaje_rubrica({i: 3 for i in ids}, criterios, 10), 6)

    def test_rechaza_valores_invalidos(self):
        criterios = criterios_desde_rubrica(RUBRICA)
        ids = [c["id"] for c in criterios]
        with self.assertRaises(ValueError):
            calcular_puntaje_rubrica({i: 6 for i in ids}, criterios, 35)
        with self.assertRaises(ValueError):
            calcular_puntaje_rubrica({i: 3 for i in ids[:-1]}, criterios, 35)
        with self.assertRaises(ValueError):
            validar_payload_evaluacion({"criterios_rubrica": [1, 2]})
        validar_payload_evaluacion({"criterios_rubrica": {"x": 1}})


class RubricaPersistenciaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Otro módulo de prueba pudo importar db antes: fijar siempre la base temporal.
        cls._previo = (db_backend.DATABASE_URL, db.DB_PATH)
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        with db.DBConn() as c:
            cls.con_rubrica = c.execute("INSERT INTO casos (titulo, rubrica, activo) VALUES ('Con rubrica', ?, 1)", (RUBRICA,)).lastrowid
            cls.sin_rubrica = c.execute("INSERT INTO casos (titulo, rubrica, activo) VALUES ('Clasico', 'Rúbrica', 1)").lastrowid

    @classmethod
    def tearDownClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = cls._previo
        os.remove(_SQLITE)

    def test_guarda_criterios_de_la_rubrica_y_el_total_escalado(self):
        ids = [c["id"] for c in criterios_desde_rubrica(RUBRICA)]
        db.guardar_evaluacion_docente("a@x.edu", criterios_rubrica={i: 4 for i in ids}, estado="cerrada",
                                      caso_id=self.con_rubrica, session_id=1)
        ev = db.get_evaluacion_docente("a@x.edu", self.con_rubrica, 1)
        self.assertEqual((ev["puntaje_total"], ev["escala"], ev["nota_10"]), (8, 10, 8))  # 36/45 -> 8/10
        guardado = json.loads(ev["criterios_rubrica"])
        self.assertEqual([c["valor"] for c in guardado["criterios"]], [4] * 9)
        self.assertEqual(ev["claridad"], 0)
        db.guardar_evaluacion_docente("a@x.edu", criterios_rubrica={i: 5 for i in ids}, caso_id=self.con_rubrica, session_id=1)
        self.assertEqual(db.get_evaluacion_docente("a@x.edu", self.con_rubrica, 1)["puntaje_total"], 10)

    def test_formato_clasico_sigue_funcionando(self):
        db.guardar_evaluacion_docente("b@x.edu", comprension_problema=5, decision_justificada=4, claridad=3,
                                      caso_id=self.sin_rubrica, session_id=1)
        ev = db.get_evaluacion_docente("b@x.edu", self.sin_rubrica, 1)
        self.assertEqual((ev["puntaje_total"], ev["puntaje_max"]), (3, 10))  # 12/35 -> 3/10
        self.assertIsNone(ev["criterios_rubrica"])
        db.guardar_evaluacion_docente("b@x.edu", **{k: 5 for k in ("comprension_problema", "decision_justificada", "uso_datos",
                                      "riesgos_ia", "dimension_humana", "uso_critico_ia", "claridad")},
                                      caso_id=self.sin_rubrica, session_id=1)
        self.assertEqual(db.get_evaluacion_docente("b@x.edu", self.sin_rubrica, 1)["puntaje_total"], 10)

    def test_evaluacion_anterior_conserva_su_escala_y_se_muestra_sobre_10(self):
        # Fila histórica: sin escala guardada, caso fuera de 17-30 -> sobre 35.
        with db.DBConn() as c:
            c.execute("INSERT INTO evaluaciones_docentes (alumno_id, caso_id, session_id, comprension_problema, decision_justificada,"
                      " uso_datos, riesgos_ia, dimension_humana, uso_critico_ia, claridad, puntaje_total, estado)"
                      " VALUES ('h@x.edu', ?, 1, 4, 4, 4, 4, 4, 3, 3, 26, 'cerrada')", (self.sin_rubrica,))
        ev = db.get_evaluacion_docente("h@x.edu", self.sin_rubrica, 1)
        self.assertEqual((ev["puntaje_total"], ev["puntaje_max"], ev["nota_10"], ev["escala"]), (26, 35, 7, None))
        # Reabrirla o editarla no la pasa a otra escala ni cambia su puntaje.
        db.guardar_evaluacion_docente("h@x.edu", comprension_problema=4, decision_justificada=4, uso_datos=4, riesgos_ia=4,
                                      dimension_humana=4, uso_critico_ia=3, claridad=3, estado="borrador",
                                      caso_id=self.sin_rubrica, session_id=1)
        ev = db.get_evaluacion_docente("h@x.edu", self.sin_rubrica, 1)
        self.assertEqual((ev["puntaje_total"], ev["puntaje_max"], ev["escala"]), (26, 35, None))
        resumen = db.get_resumen_alumno_v3("h@x.edu", caso_id=self.sin_rubrica, session_id=1)
        self.assertEqual((resumen["puntaje_max"], resumen["nota_10"]), (35, 7))

    def test_rubrica_en_caso_sin_criterios_se_rechaza(self):
        with self.assertRaises(ValueError):
            db.guardar_evaluacion_docente("c@x.edu", criterios_rubrica={"x": 3}, caso_id=self.sin_rubrica, session_id=1)


class NotaSobre10Tests(unittest.TestCase):
    def test_conversion_entera_con_redondeo_hacia_arriba(self):
        from evaluation_contract import nota_sobre_10
        casos = {(26, 35): 7, (25, 35): 7, (27, 35): 8, (35, 35): 10, (0, 35): 0, (8, 10): 8, (15, 20): 8, (14, 20): 7}
        for (total, maximo), esperado in casos.items():
            self.assertEqual(nota_sobre_10(total, maximo), esperado, (total, maximo))
        self.assertIsNone(nota_sobre_10(None, 35))

    def test_modo_nuevo_y_compatibilidad(self):
        from evaluation_contract import calcular_puntaje, modo_evaluacion
        self.assertEqual(modo_evaluacion(None, 10), "escala")
        self.assertEqual(modo_evaluacion({"escala": 10}, 10), "escala")
        self.assertEqual(modo_evaluacion({"claridad": 3}, 35), "suma")
        self.assertEqual(modo_evaluacion({"claridad": 8}, 10), "promedio_10")
        siete = dict.fromkeys(("a", "b", "c", "d", "e", "f", "g"), 5)
        self.assertEqual(calcular_puntaje(siete, 10, "escala"), 10)
        self.assertEqual(calcular_puntaje(dict(siete, a=0, b=0), 10, "escala"), 7)  # 25/35 -> 7


if __name__ == "__main__":
    unittest.main()
