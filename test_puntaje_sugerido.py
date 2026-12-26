"""Puntaje sugerido: apagado por defecto, solo con pasajes verificados, sin completar nada y con registro."""
from testing_utils import same_origin_client
import json
import os
import tempfile
import unittest
from unittest.mock import patch

_fd, _SQLITE = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DESARROLLO2_SQLITE_PATH"] = _SQLITE
os.environ["DESARROLLO2_TESTING"] = "1"
os.environ.pop("DATABASE_URL", None)

import db_backend  # noqa: E402

db_backend.DATABASE_URL = ""

os.environ["ANALISIS_POR_ESTUDIANTE"] = "1"
_ENTORNO = dict(os.environ)
import app as A  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)
import account_auth  # noqa: E402
import db  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402

RUBRICA = "- Datos (peso 50): usa datos\n- Alternativas (peso 30): compara\n- Riesgos (peso 20): reconoce riesgos"
ALUMNO = "alumna@x.edu"


def respuesta(contenido):
    return type("R", (), {"choices": [type("C", (), {"message": type("M", (), {"content": json.dumps(contenido)})()})()]})()


class PuntajeSugeridoTests(unittest.TestCase):
    def setUp(self):
        modulo = patch.dict(os.environ, {"PUNTAJE_SUGERIDO": "1"})
        modulo.start()
        self.addCleanup(modulo.stop)

    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        account_auth.ensure_schema(A.DBConn)
        permisos.ensure_schema(A.DBConn)
        privacy.ensure_schema(A.DBConn)
        cls.caso = db.guardar_caso(None, "Caso", "E", "D", "C", "G", "P", RUBRICA)
        cls.sid = db.crear_sesion("Actividad", caso_id=cls.caso, activar=False)
        with A.DBConn() as c:
            account_auth.provision(c, "docente@x.edu", "docente", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")
            cuenta = int(c.execute("SELECT id FROM auth_accounts WHERE email=?", ("docente@x.edu",)).fetchone()["id"])
            permisos.asignar(c, cuenta, cls.sid, "responsable", "test")
            c.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", (ALUMNO, cls.sid, cls.caso))
        db.guardar(ALUMNO, "Alumno", "IA", "mido la demora de cada pedido", espacio="IA", caso_id=cls.caso, session_id=cls.sid)

    def cliente(self):
        cliente = same_origin_client(A.app)
        with A.app.test_request_context("/"):
            with A.DBConn() as c:
                account_auth._issue(c, dict(c.execute("SELECT * FROM auth_accounts WHERE email=?", ("docente@x.edu",)).fetchone()))
            from flask import session as s
            datos = {"username": s["username"], "rol": s["rol"], "auth_token": s["auth_token"], "privacy_version": privacy.NOTICE_VERSION}
        with cliente.session_transaction() as s:
            s.update(datos)
        return cliente

    def activar(self, si):
        db.set_configuracion_pedagogica_sesion(self.sid, mecanismo="exploracion_flexible", diseno_actividad={"sugerir_puntaje": si, "momento_puntaje": "durante"})

    def test_recorrido_completo(self):
        c = self.cliente()
        url = f"/api/docente/sugerir_puntajes/{ALUMNO}?session_id={self.sid}"
        evid = {"criterios": {"datos": {"pasajes": ["«mido la demora»"], "comprobar": "¿Cómo?"},
                              "alternativas": {"pasajes": ["«frase que nadie dijo»"]}, "riesgos": {"pasajes": []}}, "limites": "x"}
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "1"}), patch.object(A, "completar_ia", return_value=respuesta(evid)):
            previa = c.get(f"/api/docente/sugerir_evaluacion_integral/{ALUMNO}?session_id={self.sid}").get_json()
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "1"}):
            self.activar(False)
            # Apagado por defecto: no se llama a la IA.
            with patch.object(A, "completar_ia", side_effect=AssertionError("apagado")):
                r = c.post(url, json={"sugerencia_id": previa["sugerencia_id"]})
                self.assertEqual(r.status_code, 403, r.get_data(as_text=True)[:200])
            self.assertFalse(c.get(f"/api/docente/evaluacion/{ALUMNO}?session_id={self.sid}").get_json()["sugerir_puntaje"])
            self.activar(True)
            self.assertTrue(c.get(f"/api/docente/evaluacion/{ALUMNO}?session_id={self.sid}").get_json()["sugerir_puntaje"])
            enviados = []

            def modelo(proveedor, **kw):
                self.assertEqual(kw.get("uso"), "puntaje")
                enviados.append(kw["messages"][0]["content"])
                return respuesta({"propuestas": {"datos": {"dura": 2, "optimista": 3, "esta": "Nombra una medición.", "falta": "El dato.", "avance": "Ya piensa en medir."},
                                                 "alternativas": {"dura": 4, "optimista": 4, "esta": "sin pasaje verificado", "avance": "x"},
                                                 "riesgos": {"dura": 2, "optimista": 3, "esta": "sin pasajes", "avance": "x"}}, "total": 9, "aprobado": True})

            with patch.object(A, "completar_ia", side_effect=modelo):
                r = c.post(url, json={"sugerencia_id": previa["sugerencia_id"]})
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:300])
            lecturas = r.get_json()["lecturas"]
            self.assertEqual([list(l["propuestas"]) for l in lecturas], [["datos"], ["datos"]])
            self.assertEqual((len(enviados), len(set(enviados))), (3, 1))
            self.assertEqual([(l["clave"], l["propuestas"]["datos"]["puntaje"]) for l in lecturas], [("optimista", 3), ("dura", 2)])
            self.assertNotIn("total", r.get_json())
            self.assertIn("No propongas aprobar ni desaprobar", enviados[0])
            self.assertNotIn(ALUMNO, enviados[0])
            # Proponer no guarda ninguna evaluación.
            self.assertIsNone(db.get_evaluacion_docente(ALUMNO, caso_id=self.caso, session_id=self.sid))
            self.assertEqual(c.post(url, json={"sugerencia_id": 99999}).status_code, 409)
            r = c.post(f"/api/docente/evaluacion/{ALUMNO}?session_id={self.sid}",
                       json={"criterios_rubrica": {"datos": 1, "alternativas": 0, "riesgos": 0}, "estado": "borrador", "sin_puntuar": ["alternativas", "riesgos"]})
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:200])
        with A.DBConn() as conn:
            filas = conn.execute("SELECT payload_json FROM sugerencias_evaluacion_ia WHERE alumno_id=? ORDER BY id DESC LIMIT 1", (ALUMNO,)).fetchone()
        comparacion = json.loads(filas["payload_json"])["comparacion"]
        self.assertEqual((comparacion["estado"], comparacion["criterios"]), ("borrador", {"datos": {"propuesto": {"optimista": 3, "dura": 2}, "antes": None, "docente": 1}}))

    def test_despues_exige_la_valoracion_propia_y_la_conserva(self):
        c = self.cliente()
        otro = "otro@x.edu"
        with A.DBConn() as conn:
            conn.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", (otro, self.sid, self.caso))
        db.guardar(otro, "Alumno", "IA", "mido la demora de cada pedido", espacio="IA", caso_id=self.caso, session_id=self.sid)
        db.set_configuracion_pedagogica_sesion(self.sid, mecanismo="exploracion_flexible", diseno_actividad={"sugerir_puntaje": True})
        url = f"/api/docente/sugerir_puntajes/{otro}?session_id={self.sid}"
        ficha = f"/api/docente/evaluacion/{otro}?session_id={self.sid}"
        evid = {"criterios": {"datos": {"pasajes": ["«mido la demora»"]}}, "limites": "x"}
        notas = iter([(1, 4), (2, 3), (3, 4)] * 2)
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "1"}):
            with patch.object(A, "completar_ia", return_value=respuesta(evid)):
                previa = c.get(f"/api/docente/sugerir_evaluacion_integral/{otro}?session_id={self.sid}").get_json()
            pedido = {"sugerencia_id": previa["sugerencia_id"]}
            self.assertEqual(c.get(ficha).get_json()["momento_puntaje"], "despues")
            with patch.object(A, "completar_ia", side_effect=AssertionError("antes de tiempo")):
                self.assertTrue(c.post(url, json=pedido).get_json()["falta_valoracion"])
                c.post(ficha, json={"criterios_rubrica": {"datos": 1, "alternativas": 0, "riesgos": 0}, "estado": "borrador", "sin_puntuar": ["riesgos"]})
                self.assertEqual(c.post(url, json=pedido).status_code, 409)
            c.post(ficha, json={"criterios_rubrica": {"datos": 1, "alternativas": 1, "riesgos": 1}, "estado": "borrador"})
            def modelo(proveedor, **kw):
                dura, optimista = next(notas)
                return respuesta({"propuestas": {"datos": {"dura": dura, "optimista": optimista, "esta": "Nombra una medición.", "avance": "Va en camino.", "citas": [1, 9]}}})
            with patch.object(A, "completar_ia", side_effect=modelo):
                r = c.post(url, json=pedido)
                self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:300])
                self.assertEqual([l["propuestas"]["datos"]["puntaje"] for l in r.get_json()["lecturas"]], [4, 2])
                self.assertEqual(r.get_json()["lecturas"][0]["propuestas"]["datos"]["pasajes"], ["«mido la demora»"])
                c.post(ficha, json={"criterios_rubrica": {"datos": 3, "alternativas": 1, "riesgos": 1}, "estado": "borrador"})
                self.assertEqual(c.post(url, json=pedido).status_code, 200)  # «antes» sigue siendo la primera valoración
                c.post(ficha, json={"criterios_rubrica": {"datos": 4, "alternativas": 1, "riesgos": 1}, "estado": "borrador"})
        primera, ultima = db.get_propuestas_puntaje(otro, self.caso, self.sid)
        self.assertEqual((primera["momento"], primera["antes"]["datos"], ultima["antes"]["datos"]), ("despues", 1, 1))
        self.assertEqual(ultima["comparacion"]["criterios"]["datos"], {"propuesto": {"optimista": 4, "dura": 2}, "antes": 1, "docente": 4})

    def test_se_descartan_valores_fuera_de_escala_y_veredictos(self):
        candidatos = {k: ["«x»"] for k in "abcde"}
        data = {"propuestas": {"a": {"puntaje": 9, "aparece": "m"}, "b": {"puntaje": True, "aparece": "m"}, "c": {"puntaje": 2, "aparece": ""},
                               "d": {"puntaje": 2, "aparece": "Debería aprobar."}, "e": {"puntaje": 2, "aparece": "Muestra el dato."}, "z": {"puntaje": 1, "aparece": "m"}}}
        self.assertEqual(list(A._normalizar_puntajes(data, candidatos, 4)), ["e"])

    def test_el_aviso_al_estudiante_no_depende_del_acuerdo_de_trabajo(self):
        with open("templates/alumno.html", encoding="utf-8") as archivo:
            plantilla = archivo.read()
        aviso = plantilla.index("propuesta de puntaje")
        self.assertLess(aviso, plantilla.index("Acuerdo de trabajo y aprendizaje"))
        self.assertLess(aviso, plantilla.index("recorrido.objetivos_aprendizaje or recorrido.reglas_ia"))

    def test_la_ruta_se_apaga_con_la_llave_de_la_instalacion(self):
        import analisis_estudiante
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "0"}):
            self.assertTrue(analisis_estudiante.bloqueada("/api/docente/sugerir_puntajes/x"))


if __name__ == "__main__":
    unittest.main()
