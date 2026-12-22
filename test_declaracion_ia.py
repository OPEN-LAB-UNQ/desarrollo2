"""Declaración de IA en la corrección y ficha de autoevaluación de riesgo."""
from testing_utils import same_origin_client
from flask import Flask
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

import app as A  # noqa: E402
import account_auth  # noqa: E402
import db  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402
import declaracion_ia as D  # noqa: E402
import ficha_riesgo  # noqa: E402

ALUMNO = "declaracion@ejemplo.edu"


class DeclaracionTests(unittest.TestCase):
    def setUp(self):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        for mod in (D, A.juicio_docente, A.lista_curso):
            mod.ensure_schema(A.DBConn)
        with A.DBConn() as c:
            for t in ("apoyo_ia_correccion", "sugerencias_evaluacion_ia", "juicio_docente_dialogos", "lista_evidencias"):
                c.execute("DELETE FROM " + t)

    def test_sin_uso_no_hay_declaracion(self):
        self.assertEqual(D.texto(A.DBConn, ALUMNO, 1, 1), "")

    def test_junta_lo_anotado_y_lo_guardado_en_otras_tablas(self):
        D.anotar(A.DBConn, ALUMNO.upper(), 1, 1, "devolucion", "modelo")
        with A.DBConn() as c:
            for payload in ({"criterios": {}}, {"formato": "puntajes_v1"}):
                c.execute("INSERT INTO sugerencias_evaluacion_ia (alumno_id, caso_id, session_id, payload_json) VALUES (?, ?, ?, ?)",
                          (ALUMNO, 1, 1, json.dumps(payload)))
        self.assertEqual(D.usos(A.DBConn, ALUMNO, 1, 1), ["evidencias", "puntajes", "devolucion"])
        self.assertIn("buscó pasajes de tu trabajo para cada criterio, propuso puntajes y preparó un borrador", D.texto(A.DBConn, ALUMNO, 1, 1))
        self.assertEqual(D.texto(A.DBConn, ALUMNO, 1, 2), "")

    def test_sobrevive_a_la_depuracion_de_conversaciones(self):
        with A.DBConn() as c:
            c.execute("INSERT INTO juicio_docente_dialogos (alumno_id, caso_id, session_id, docente, rol, mensaje, t) VALUES (?, 1, 1, 'd', 'ia', 'x', 'x')", (ALUMNO,))
        D.consolidar(A.DBConn, ALUMNO, 1, 1)
        D.consolidar(A.DBConn, ALUMNO, 1, 1)
        with A.DBConn() as c:
            c.execute("DELETE FROM juicio_docente_dialogos")
            self.assertEqual(len(c.execute("SELECT id FROM apoyo_ia_correccion").fetchall()), 1)
        self.assertEqual(D.usos(A.DBConn, ALUMNO, 1, 1), ["juicio"])


class FichaTests(unittest.TestCase):
    MODULOS = [{"clave": "analisis_estudiante", "nombre": "Análisis por estudiante", "que_hace": "x", "datos": "y", "activo": False},
               {"clave": "voz", "nombre": "Voz", "que_hace": "x", "datos": "y", "activo": False}]

    def test_riesgo_segun_modulos(self):
        self.assertEqual(ficha_riesgo.resumen(self.MODULOS, {})["riesgo"], "Moderado")
        for i in range(2):
            listado = [dict(m, activo=(n == i)) for n, m in enumerate(self.MODULOS)]
            self.assertEqual(ficha_riesgo.resumen(listado, {})["riesgo"], "Alto")

    def test_solo_docentes(self):
        r = same_origin_client(A.app).get("/docente/ficha_riesgo")
        self.assertIn(r.status_code, (302, 403))
        self.assertNotIn(b"Autoevaluaci", r.data)

    def test_la_plantilla_se_arma(self):
        with A.app.test_request_context():
            html = A.render_template("ficha_riesgo.html", caso={"titulo": "Caso <x>"}, hoy="22/12/2026", responsable="d",
                                     **ficha_riesgo.resumen(self.MODULOS, {"nombre": "n", "modelo": "m", "destino": "h"}))
        self.assertIn("Riesgo Moderado", html)
        self.assertIn("Caso &lt;x&gt;", html)


class RecorridoTests(unittest.TestCase):
    """Las rutas reales: el docente cierra la evaluación y el estudiante lee la declaración."""

    def setUp(self):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        for mod in (account_auth, permisos, privacy, D, A.juicio_docente, A.lista_curso):
            mod.ensure_schema(A.DBConn)
        self.caso = db.guardar_caso(None, "Caso ficha", "E", "D", "C", "G", "P", "")
        self.sid = db.crear_sesion("Actividad ficha", caso_id=self.caso, activar=False)
        with A.DBConn() as c:
            c.execute("DELETE FROM apoyo_ia_correccion")
            account_auth.provision(c, "profe-ficha@x.edu", "docente", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")
            cuenta = int(c.execute("SELECT id FROM auth_accounts WHERE email=?", ("profe-ficha@x.edu",)).fetchone()["id"])
            permisos.asignar(c, cuenta, self.sid, "responsable", "test")

    def test_la_ficha_se_genera_para_la_docencia(self):
        app = Flask(__name__, template_folder=os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates"))
        ficha_riesgo.register(app, rol_requerido=lambda r: True, exigir_actividad=lambda *a, **k: (self.caso, self.sid),
                              actividad_actual=lambda: self.sid, get_caso=db.get_caso,
                              proveedor_de=lambda s: "openai", proveedores=A.AI_PROVIDERS)
        with patch.object(ficha_riesgo.modulos, "listado", lambda: FichaTests.MODULOS):
            r = app.test_client().get("/docente/ficha_riesgo")
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Caso ficha (actividad con Desarrollo2)", html)
        self.assertIn("api.openai.com", html)

    def test_el_estudiante_lee_la_declaracion_al_cerrar(self):
        D.anotar(A.DBConn, ALUMNO, self.caso, self.sid, "devolucion")
        db.guardar_evaluacion_docente(alumno_id=ALUMNO, docente="profe-ficha@x.edu", comprension_problema=1,
                                      decision_justificada=1, uso_datos=1, riesgos_ia=1, dimension_humana=1,
                                      uso_critico_ia=1, claridad=1, devolucion="Revisá los datos.", observaciones="",
                                      sugerencia_ia="", estado="cerrada", caso_id=self.caso, session_id=self.sid)
        with patch.object(A, "rol_requerido", lambda rol: True), \
                patch.object(A, "get_contexto_alumno_asignado", lambda: ({"id": 1}, self.caso, self.sid)):
            with A.app.test_request_context():
                A.session["username"] = ALUMNO
                datos = A.api_mis_coevaluaciones_recibidas().get_json()
        self.assertIn("preparó un borrador de devolución", datos["correccion_docente"]["declaracion_ia"])


if __name__ == "__main__":
    unittest.main()
