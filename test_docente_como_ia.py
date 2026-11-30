"""Docente como IA, pausa de la IA, borrado grupal, asignación de pares y contexto del juicio docente."""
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

_ENTORNO = dict(os.environ)
import app as A  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)
import account_auth  # noqa: E402
import db  # noqa: E402
import docente_como_ia as M  # noqa: E402
import juicio_docente  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402
from ai_privacy import educational_history  # noqa: E402
from rebuild import ensure_schema as ensure_rebuild  # noqa: E402

ALUMNO = "estudiante.comoia@ejemplo.edu"
OTRO = "otra.estudiante@ejemplo.edu"


class Respuesta:
    def __init__(self, texto):
        self.choices = [type("C", (), {"message": type("M", (), {"content": texto})()})()]


class UnidadTests(unittest.TestCase):
    def test_estudiante_no_distingue_antes_del_blanqueo(self):
        h = [{"from": "IA", "msg": "¿Qué datos?", "tipo_evento": "respuesta_ia"},
             {"from": "IA", "msg": "Revisá el supuesto.", "tipo_evento": M.TIPO_EVENTO}]
        oculto = M.marcar_para_estudiante(h, revelado=False)
        self.assertEqual([m["from"] for m in oculto], ["IA", "IA"])
        self.assertEqual([m["tipo_evento"] for m in oculto], ["respuesta_ia", "respuesta_ia"])
        self.assertNotIn("docente_como_ia", oculto[1])
        revelado = M.marcar_para_estudiante(h, revelado=True)
        self.assertEqual(revelado[1]["from"], M.ETIQUETA_REVELADA)
        self.assertEqual(M.marcar_para_docente(h)[1]["from"], M.ETIQUETA_DOCENTE)

    def test_analisis_no_atribuye_a_la_ia_lo_que_escribio_el_docente(self):
        h = [{"from": "Alumno", "msg": "Hola"}, {"from": "IA", "msg": "Pregunta", "tipo_evento": M.TIPO_EVENTO}]
        self.assertEqual(educational_history(h, 5), "Estudiante: Hola\nDocente (respondiendo como IA): Pregunta")


class ModuloTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        for mod in (account_auth, permisos, privacy, juicio_docente, M):
            mod.ensure_schema(A.DBConn)
        ensure_rebuild(A.DBConn)
        with A.DBConn() as c:
            for email in ("a@x.edu", "b@x.edu"):
                account_auth.provision(c, email, "docente", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")
            cls.cuentas = {r["email"]: int(r["id"]) for r in c.execute("SELECT id, email FROM auth_accounts").fetchall()}
        cls.caso = db.guardar_caso(None, "Caso como IA", "Eje", "Descripción", "Consigna", "Guía", "Prompt", "Rúbrica")
        cls.sid = db.crear_sesion("Actividad como IA", caso_id=cls.caso, activar=False)
        with A.DBConn() as c:
            permisos.asignar(c, cls.cuentas["a@x.edu"], cls.sid, "responsable", "test")
            for alumno in (ALUMNO, OTRO):
                c.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", (alumno, cls.sid, cls.caso))

    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def cliente(self, email):
        cliente = same_origin_client(A.app)
        with A.app.test_request_context("/"):
            with A.DBConn() as c:
                cuenta = dict(c.execute("SELECT * FROM auth_accounts WHERE email=?", (email,)).fetchone())
                account_auth._issue(c, cuenta)
            from flask import session as s
            datos = {"username": s["username"], "rol": s["rol"], "auth_token": s["auth_token"],
                     "privacy_version": privacy.NOTICE_VERSION}
        with cliente.session_transaction() as s:
            s.update(datos)
        return cliente

    def socket(self, email):
        http = self.cliente(email)
        return http, A.socketio.test_client(A.app, flask_test_client=http)

    def test_responder_como_ia_requiere_modulo_prendido_y_queda_marcado(self):
        http, sc = self.socket("a@x.edu")
        datos = {"alumno_id": ALUMNO, "message": "¿Qué supuesto no justificaste?", "session_id": self.sid}
        ack = sc.emit("chat_docente_como_ia", datos, callback=True)
        self.assertFalse(ack["ok"])
        self.assertIn("apagado", ack["error"])
        self.assertEqual(http.post(f"/api/docente/como_ia/{self.sid}", json={"activo": True}).get_json(),
                         {"activo": True, "revelado": False})
        ack = sc.emit("chat_docente_como_ia", datos, callback=True)
        self.assertTrue(ack["ok"], ack)
        hia, _ = db.get_historial(ALUMNO, caso_id=self.caso, session_id=self.sid)
        ultimo = hia[-1]
        self.assertEqual((ultimo["from"], ultimo["tipo_evento"]), ("IA", M.TIPO_EVENTO))
        r = http.get(f"/api/docente/historial/{ALUMNO}?session_id={self.sid}").get_json()
        self.assertEqual(r["hist_ia"][-1]["from"], M.ETIQUETA_DOCENTE)
        self.assertTrue(r["docente_como_ia"]["activo"])
        sc.disconnect()

    def test_otro_docente_no_prende_ni_blanquea(self):
        http = self.cliente("b@x.edu")
        self.assertEqual(http.post(f"/api/docente/como_ia/{self.sid}", json={"activo": True}).status_code, 403)
        self.assertEqual(http.get(f"/api/docente/como_ia/{self.sid}").status_code, 403)

    def test_blanqueo(self):
        http = self.cliente("a@x.edu")
        r = http.post(f"/api/docente/como_ia/{self.sid}", json={"revelado": True}).get_json()
        self.assertTrue(r["revelado"])
        self.assertTrue(M.config(A.DBConn, self.sid)["revelado"])
        M.guardar_config(A.DBConn, self.sid, "a@x.edu", revelado=False)

    def test_pausar_ia_y_reanudar(self):
        _, sc = self.socket("a@x.edu")
        ack = sc.emit("toggle_congelar", {"alumno_id": ALUMNO, "session_id": self.sid}, callback=True)
        self.assertEqual(ack, {"ok": True, "congelado": True})
        self.assertTrue(db.get_estado_alumno(ALUMNO, caso_id=self.caso, session_id=self.sid)["congelado"])
        ack = sc.emit("toggle_congelar", {"alumno_id": ALUMNO, "session_id": self.sid}, callback=True)
        self.assertEqual(ack, {"ok": True, "congelado": False})
        sc.disconnect()
        _, sc_b = self.socket("b@x.edu")
        self.assertFalse(sc_b.emit("toggle_congelar", {"alumno_id": ALUMNO, "session_id": self.sid}, callback=True)["ok"])
        sc_b.disconnect()

    def test_borrar_mensaje_grupal_solo_con_permiso(self):
        msg_id = db.guardar("Todos", OTRO, "Grupal", "Mensaje del debate", espacio="Grupal", tipo_evento="mensaje_grupal",
                            caso_id=self.caso, session_id=self.sid)
        _, sc_b = self.socket("b@x.edu")
        self.assertFalse(sc_b.emit("borrar_mensaje_grupal", {"id": msg_id}, callback=True)["ok"])
        sc_b.disconnect()
        _, sc = self.socket("a@x.edu")
        self.assertTrue(sc.emit("borrar_mensaje_grupal", {"id": msg_id}, callback=True)["ok"])
        with A.DBConn() as c:
            self.assertIsNone(c.execute("SELECT id FROM mensajes WHERE id=?", (msg_id,)).fetchone())
        sc.disconnect()

    def test_asignar_par(self):
        http, sc = self.socket("a@x.edu")
        with patch.object(A, "actividad_docente_actual", return_value=(self.caso, self.sid)):
            self.assertFalse(sc.emit("asignar_par", {"evaluador": ALUMNO, "evaluado": ALUMNO}, callback=True)["ok"])
            ack = sc.emit("asignar_par", {"evaluador": ALUMNO, "evaluado": OTRO, "minutos": 20}, callback=True)
        self.assertTrue(ack["ok"], ack)
        self.assertEqual(db.get_estado_alumno(ALUMNO, caso_id=self.caso, session_id=self.sid)["evaluando_a"], OTRO)
        sc.disconnect()

    def test_juicio_lee_dialogo_completo_y_rebuild(self):
        with A.DBConn() as c:
            for i in range(3):
                c.execute("INSERT INTO mensajes (alumno_id, remitente, canal, mensaje, t, caso_id, session_id, tipo_evento) "
                          "VALUES (?, 'Alumno', 'IA', ?, ?, ?, ?, 'consulta_ia')",
                          (OTRO, f"Mensaje {i}", f"2026-10-01T10:00:0{i}", self.caso, self.sid))
            c.execute("INSERT INTO rebuild_attempts (id, session_id, caso_id, alumno_id, questions, answers, created_at, config_version) "
                      "VALUES ('r1', ?, ?, ?, ?, ?, '2026-10-02T10:00:00', 'v1')",
                      (self.sid, self.caso, OTRO, json.dumps(["¿Qué decisión?"]), json.dumps(["Descarté la deuda porque..."])))
        texto = A._contexto_juicio_docente(OTRO, self.caso, self.sid)
        self.assertIn("completo: 3 mensajes", texto)
        self.assertIn("Descarté la deuda porque", texto)
        with patch.object(A, "JUICIO_MAX_MENSAJES", 2):
            self.assertIn("RECORTADO", A._contexto_juicio_docente(OTRO, self.caso, self.sid))


if __name__ == "__main__":
    unittest.main()
