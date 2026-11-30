"""Juicio docente: diálogo docente-IA sobre la ficha de un estudiante, con permisos por actividad y minimización."""
from testing_utils import same_origin_client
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

os.environ["ANALISIS_POR_ESTUDIANTE"] = "1"  # estas pruebas usan esas funciones
_ENTORNO = dict(os.environ)
import app as A  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)
import account_auth  # noqa: E402
import db  # noqa: E402
import juicio_docente  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402

ALUMNO = "estudiante.juicio@ejemplo.edu"


class Respuesta:
    def __init__(self, texto):
        self.choices = [type("C", (), {"message": type("M", (), {"content": texto})()})()]


class JuicioDocenteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        account_auth.ensure_schema(A.DBConn)
        permisos.ensure_schema(A.DBConn)
        privacy.ensure_schema(A.DBConn)
        juicio_docente.ensure_schema(A.DBConn)
        with A.DBConn() as c:
            for email in ("a@x.edu", "b@x.edu", "c@x.edu"):
                account_auth.provision(c, email, "docente", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")
            cls.cuentas = {r["email"]: int(r["id"]) for r in c.execute("SELECT id, email FROM auth_accounts").fetchall()}
        caso = db.guardar_caso(None, "Caso juicio", "Eje", "Descripción", "Consigna del caso", "Guía", "Prompt", "Rúbrica: claridad y fundamentos")
        cls.sid = db.crear_sesion("Actividad juicio", caso_id=caso, activar=False)
        cls.caso = caso
        with A.DBConn() as c:
            permisos.asignar(c, cls.cuentas["a@x.edu"], cls.sid, "responsable", "test")
            permisos.asignar(c, cls.cuentas["c@x.edu"], cls.sid, "codocente", "test")
            c.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", (ALUMNO, cls.sid, caso))
            c.execute("INSERT INTO mensajes (alumno_id, remitente, canal, mensaje, t, caso_id, session_id, tipo_evento) VALUES (?, 'Alumno', 'IA', ?, '2026-10-01T10:00:00', ?, ?, 'consulta_ia')",
                      (ALUMNO, "Creo que la empresa debería financiar el acuerdo con deuda, escribime a " + ALUMNO, caso, cls.sid))
            c.execute("INSERT INTO mensajes (alumno_id, remitente, canal, mensaje, t, caso_id, session_id, tipo_evento) VALUES (?, 'IA', 'IA', ?, '2026-10-01T10:00:05', ?, ?, 'respuesta_ia')",
                      (ALUMNO, "¿Qué datos del caso sostienen esa opción?", caso, cls.sid))

    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def setUp(self):
        juicio_docente.borrar(A.DBConn, ALUMNO, self.caso, self.sid)

    def cliente(self, email):
        cliente = same_origin_client(A.app)
        with A.app.test_request_context("/"):
            with A.DBConn() as c:
                cuenta = dict(c.execute("SELECT * FROM auth_accounts WHERE email=?", (email,)).fetchone())
                account_auth._issue(c, cuenta)
            from flask import session as s
            datos = {"username": s["username"], "rol": s["rol"], "auth_token": s["auth_token"], "privacy_version": privacy.NOTICE_VERSION}
        with cliente.session_transaction() as s:
            s.update(datos)
        return cliente

    def url(self):
        return f"/api/docente/juicio/{ALUMNO}?session_id={self.sid}"

    def test_con_la_llave_apagada_no_se_analiza_por_estudiante(self):
        a = self.cliente("a@x.edu")
        rutas = [("GET", f"/api/docente/analizar/{ALUMNO}?session_id={self.sid}"),
                 ("GET", f"/api/docente/sugerir_evaluacion_integral/{ALUMNO}?session_id={self.sid}"),
                 ("GET", f"/api/docente/sugerir_devolucion/{ALUMNO}?session_id={self.sid}"),
                 ("GET", self.url()), ("POST", self.url())]
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "0"}):
            with patch.object(A.client.chat.completions, "create", side_effect=AssertionError("no debe llamar a la IA")):
                for metodo, ruta in rutas:
                    r = a.open(ruta, method=metodo, json={"mensaje": "hola"} if metodo == "POST" else None)
                    self.assertEqual(r.status_code, 403, ruta)
                    self.assertTrue(r.get_json()["desactivado_por_instalacion"], ruta)
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "1"}):
            self.assertEqual(a.get(self.url()).status_code, 200)

    def test_el_panel_docente_oculta_las_funciones_si_la_llave_esta_apagada(self):
        a = self.cliente("a@x.edu")
        marcas = ("analizarAlumno()", "sugerirEvaluacionIntegralV8()", "sugerirDevolucionDocenteV2()", 'id="panel-juicio"', "enviarJuicio()")
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "0"}):
            html = a.get("/docente").get_data(as_text=True)
            for marca in marcas:
                self.assertNotIn(marca, html, marca)
            self.assertIn("desactivado en esta instalación", html)
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "1"}):
            html = a.get("/docente").get_data(as_text=True)
            for marca in marcas:
                self.assertIn(marca, html, marca)
            self.assertNotIn("desactivado en esta instalación", html)

    def test_la_llave_viene_apagada_de_fabrica(self):
        import analisis_estudiante
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANALISIS_POR_ESTUDIANTE", None)
            self.assertFalse(analisis_estudiante.activo())
            self.assertTrue(analisis_estudiante.bloqueada("/api/docente/juicio/x"))
            self.assertFalse(analisis_estudiante.bloqueada("/api/docente/analizar_grupal"))

    def test_pregunta_guarda_turnos_y_usa_contexto_minimizado(self):
        a = self.cliente("a@x.edu")
        enviados = []

        def fake_create(messages=None, **kwargs):
            enviados.append((messages, kwargs))
            return Respuesta("El registro muestra que propuso deuda; no hay fragmento que fundamente con datos del caso.")

        with patch.object(A.client.chat.completions, "create", side_effect=fake_create):
            r = a.post(self.url(), json={"mensaje": "¿Fundamentó la opción de deuda?"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertIn("no hay fragmento", r.get_json()["respuesta"])
        msgs, kwargs = enviados[0]
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("Consigna del caso", msgs[0]["content"])
        self.assertIn("financiar el acuerdo con deuda", msgs[0]["content"])
        self.assertNotIn(ALUMNO, msgs[0]["content"])  # correo del estudiante filtrado
        self.assertEqual(msgs[-1], {"role": "user", "content": "¿Fundamentó la opción de deuda?"})
        self.assertIs(kwargs.get("store"), False)
        self.assertEqual((kwargs["model"], kwargs["reasoning_effort"], kwargs["max_completion_tokens"]), ("gpt-5.4-mini", "low", 1500))
        self.assertNotIn("max_tokens", kwargs)
        self.assertNotIn("temperature", kwargs)
        self.assertIn("RÚBRICA (criterios de la actividad):\nRúbrica: claridad y fundamentos", msgs[0]["content"])
        self.assertNotIn("exploracion_flexible", msgs[0]["content"])
        historial = a.get(self.url()).get_json()["mensajes"]
        self.assertEqual([m["rol"] for m in historial], ["docente", "ia"])
        self.assertEqual(historial[0]["docente"], "a@x.edu")

    def test_la_rubrica_va_sin_pesos_y_la_respuesta_sin_marcas(self):
        rubrica = "- Datos (peso 50): usa datos\n- Alternativas (peso 30): compara\n- Riesgos (peso 20): reconoce riesgos"
        self.assertEqual(A._rubrica_para_juicio({"rubrica": rubrica}), "- Datos: usa datos\n- Alternativas: compara\n- Riesgos: reconoce riesgos")
        self.assertEqual(A._rubrica_para_juicio(None), "Sin rúbrica registrada.")
        a = self.cliente("a@x.edu")
        with patch.object(A.client.chat.completions, "create", return_value=Respuesta("## Datos\nDice **«deuda»**, claramente, sin cifras.")):
            r = a.post(self.url(), json={"mensaje": "¿Qué datos usa?"})
        self.assertEqual(r.get_json()["respuesta"], "Datos\nDice «deuda», sin cifras.")
        with patch.object(A.client.chat.completions, "create", return_value=Respuesta("")):
            self.assertEqual(a.post(self.url(), json={"mensaje": "¿Y ahora?"}).status_code, 502)

    def test_turnos_previos_se_incluyen_en_el_siguiente_pedido(self):
        a = self.cliente("a@x.edu")
        juicio_docente.guardar(A.DBConn, ALUMNO, self.caso, self.sid, "a@x.edu", "docente", "Primera pregunta")
        juicio_docente.guardar(A.DBConn, ALUMNO, self.caso, self.sid, "a@x.edu", "ia", "Primera respuesta")
        enviados = []
        with patch.object(A.client.chat.completions, "create", side_effect=lambda messages=None, **k: (enviados.append(messages), Respuesta("ok"))[1]):
            self.assertEqual(a.post(self.url(), json={"mensaje": "Segunda"}).status_code, 200)
        roles = [(m["role"], m["content"]) for m in enviados[0][1:]]
        self.assertEqual(roles, [("user", "Primera pregunta"), ("assistant", "Primera respuesta"), ("user", "Segunda")])

    def test_permisos_por_actividad(self):
        b, c = self.cliente("b@x.edu"), self.cliente("c@x.edu")
        self.assertEqual(b.get(self.url()).status_code, 403)
        self.assertEqual(b.post(self.url(), json={"mensaje": "x"}).status_code, 403)
        self.assertEqual(b.delete(self.url()).status_code, 403)
        self.assertEqual(c.get(self.url()).status_code, 200)  # codocente ve y edita
        with patch.object(A.client.chat.completions, "create", return_value=Respuesta("ok")):
            self.assertEqual(c.post(self.url(), json={"mensaje": "¿Y la rúbrica?"}).status_code, 200)
        self.assertIn(same_origin_client(A.app).get(self.url()).status_code, (401, 403, 302))  # anónimo

    def test_contextos_del_alumno_filtrados_por_permiso(self):
        # Regresión: el filtro de permisos trataba la lista de contextos como diccionario (500 para no administradores).
        a, b = self.cliente("a@x.edu"), self.cliente("b@x.edu")
        r = a.get(f"/api/docente/alumno_contextos/{ALUMNO}")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:200])
        contextos = r.get_json()
        self.assertIsInstance(contextos, list)
        self.assertEqual([c["session_id"] for c in contextos], [self.sid])
        self.assertEqual(b.get(f"/api/docente/alumno_contextos/{ALUMNO}").get_json(), [])

    def test_validaciones_y_reinicio(self):
        a = self.cliente("a@x.edu")
        self.assertEqual(a.post(self.url(), data={"mensaje": "x"}).status_code, 400)
        self.assertEqual(a.post(self.url(), json={"mensaje": "   "}).status_code, 400)
        self.assertEqual(a.post(self.url(), json={"mensaje": "x" * 2001}).status_code, 400)
        juicio_docente.guardar(A.DBConn, ALUMNO, self.caso, self.sid, "a@x.edu", "docente", "algo")
        self.assertEqual(a.delete(self.url()).status_code, 200)
        self.assertEqual(a.get(self.url()).get_json()["mensajes"], [])

    def test_error_del_proveedor_no_guarda_ni_filtra_detalles(self):
        a = self.cliente("a@x.edu")
        with patch.object(A.client.chat.completions, "create", side_effect=RuntimeError("clave secreta sk-123")):
            r = a.post(self.url(), json={"mensaje": "¿Qué pasa?"})
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("sk-123", r.get_data(as_text=True))
        self.assertEqual(a.get(self.url()).get_json()["mensajes"], [])


if __name__ == "__main__":
    unittest.main()
