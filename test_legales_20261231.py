"""Invitaciones nuevas con vencimiento y cupo, aviso exigido por el servidor al entrar desde Moodle y avisos de IA."""
from testing_utils import same_origin_client
import os
import tempfile
import unittest
from datetime import datetime, timedelta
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
import account_auth  # noqa: E402
import db  # noqa: E402
import docente_como_ia as M  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402
import public_readiness  # noqa: E402
from rebuild import ensure_schema as ensure_rebuild  # noqa: E402

BASE = Path(__file__).parent
ALUMNO = "estudiante.legales@ejemplo.edu"
SIN_CLAVE = "clave.inicial@ejemplo.edu"
DOCENTE = "docente.legales@x.edu"


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        for mod in (account_auth, permisos, privacy, M):
            mod.ensure_schema(A.DBConn)
        ensure_rebuild(A.DBConn)
        public_readiness.ensure_schema() if public_readiness.ensure_schema.__code__.co_argcount == 0 else public_readiness.ensure_schema(A.DBConn)
        with A.DBConn() as c:
            for email, rol in ((DOCENTE, "docente"), (ALUMNO, "alumno"), (SIN_CLAVE, "alumno")):
                if not c.execute("SELECT 1 FROM auth_accounts WHERE email=?", (email,)).fetchone():
                    account_auth.provision(c, email, rol, account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0 WHERE email<>?", (SIN_CLAVE,))
            doc = c.execute("SELECT id FROM auth_accounts WHERE email=?", (DOCENTE,)).fetchone()["id"]
        cls.caso = db.guardar_caso(None, "Caso legales", "Eje", "Descripción", "Consigna", "Guía", "Prompt", "Rúbrica")
        cls.sid = db.crear_sesion("Actividad legales", caso_id=cls.caso, activar=False)
        with A.DBConn() as c:
            permisos.asignar(c, int(doc), cls.sid, "responsable", "test")
            for alumno in (ALUMNO, SIN_CLAVE):
                c.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", (alumno, cls.sid, cls.caso))

    def cliente(self, email, leyo=True, **extra):
        cliente = same_origin_client(A.app)
        with A.app.test_request_context("/"):
            with A.DBConn() as c:
                account_auth._issue(c, dict(c.execute("SELECT * FROM auth_accounts WHERE email=?", (email,)).fetchone()))
            from flask import session as s
            datos = {"username": s["username"], "rol": s["rol"], "auth_token": s["auth_token"]}
        if leyo:
            datos["privacy_version"] = privacy.version_actual()
        datos.update(extra)
        with cliente.session_transaction() as s:
            s.update(datos)
        return cliente

    def pagina(self, cliente):
        r = cliente.get(f"/alumno?caso_id={self.caso}&session_id={self.sid}")
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)


class Invitaciones(Base):
    def setUp(self):
        with A.DBConn() as conn:
            conn.execute("UPDATE sesiones_actividad SET codigo_acceso='', codigo_habilitado=0, codigo_expira_en='', "
                         "codigo_max_participantes=0 WHERE id=?", (self.sid,))

    def test_nueva_sale_con_vencimiento_y_cupo(self):
        c = public_readiness.save_access_config(self.sid, enabled=True)
        dias = datetime.fromisoformat(c["codigo_expira_en"]) - datetime.now()
        self.assertTrue(timedelta(days=29) < dias <= timedelta(days=30))
        self.assertEqual(c["codigo_max_participantes"], 60)

    def test_la_ya_activa_no_se_corta(self):
        with A.DBConn() as conn:
            conn.execute("UPDATE sesiones_actividad SET codigo_acceso='D2-AAAA-BBBB', codigo_habilitado=1 WHERE id=?",
                         (self.sid,))
        c = public_readiness.save_access_config(self.sid, enabled=True, code="D2-AAAA-BBBB")
        self.assertEqual((c["codigo_expira_en"], c["codigo_max_participantes"]), ("", 0))

    def test_codigo_nuevo_sobre_una_activa(self):
        with A.DBConn() as conn:
            conn.execute("UPDATE sesiones_actividad SET codigo_acceso='D2-AAAA-BBBB', codigo_habilitado=1 WHERE id=?",
                         (self.sid,))
        c = public_readiness.save_access_config(self.sid, enabled=True, code="")
        self.assertTrue(c["codigo_expira_en"])
        self.assertEqual(c["codigo_max_participantes"], 60)


class AvisoDesdeMoodle(Base):
    """El servidor no deja usar la aplicación hasta confirmar el aviso."""

    def test_sin_leer_no_usa_la_aplicacion(self):
        http = self.cliente(ALUMNO, leyo=False, lti_destino="/alumno")
        r = http.get(f"/alumno?caso_id={self.caso}&session_id={self.sid}")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/lti/privacidad"))
        r = http.get("/api/alumno/feedback_piloto")
        self.assertEqual(r.status_code, 403)
        self.assertIn("aviso de privacidad", r.get_json()["error"])
        self.assertFalse(A.socketio.test_client(A.app, flask_test_client=http).is_connected())
        self.assertEqual(http.get("/lti/privacidad").status_code, 200)
        self.assertEqual(http.get("/privacidad").status_code, 200)

    def test_al_confirmar_entra(self):
        http = self.cliente(ALUMNO, leyo=False, lti_destino=f"/alumno?caso_id={self.caso}&session_id={self.sid}",
                            privacy_csrf="t")
        r = http.post("/lti/privacidad", data={"privacy_csrf": "t", "privacy_version": privacy.version_actual(), "privacy_read": "yes"})
        self.assertEqual(r.status_code, 303)
        self.pagina(http)
        self.assertTrue(A.socketio.test_client(A.app, flask_test_client=http).is_connected())

    def test_con_clave_inicial_no_queda_en_bucle(self):
        http = self.cliente(SIN_CLAVE, leyo=False, lti_destino="/alumno", privacy_csrf="t")
        self.assertEqual(http.get("/lti/privacidad").status_code, 200)

    def test_ingreso_con_clave_no_cambia(self):
        self.pagina(self.cliente(ALUMNO))


class DocenteComoIA(Base):
    """Lo que ve de verdad el estudiante, antes, en el momento y al final."""

    def test_recorrido(self):
        alumno = self.cliente(ALUMNO)
        docente = self.cliente(DOCENTE)
        self.assertNotIn('id="aviso-docente-como-ia"', self.pagina(alumno))
        sa = A.socketio.test_client(A.app, flask_test_client=alumno)
        sd = A.socketio.test_client(A.app, flask_test_client=docente)
        sa.get_received()
        self.assertTrue(docente.post(f"/api/docente/como_ia/{self.sid}", json={"activo": True}).get_json()["activo"])
        al_prender = sa.get_received()
        ack = sd.emit("chat_docente_como_ia", {"alumno_id": ALUMNO, "message": "¿Qué supuesto falta?", "session_id": self.sid}, callback=True)
        self.assertTrue(ack["ok"], ack)
        llegado = sa.get_received()
        print("\nAL PRENDER, sin recargar, el estudiante recibe:", [e["name"] for e in al_prender])
        print("EN EL MOMENTO recibe:", [(e["name"], e["args"][0].get("from")) for e in llegado])
        h = self.pagina(alumno)
        self.assertIn('id="aviso-docente-como-ia"', h)
        self.assertNotIn("Docente (respondió como IA)", h)
        docente.post(f"/api/docente/como_ia/{self.sid}", json={"revelado": True})
        print("AL MOSTRAR CUÁLES FUERON, sin recargar, recibe:", [e["name"] for e in sa.get_received()])
        self.assertIn("ya mostró qué respuestas", self.pagina(alumno))
        sa.disconnect()
        sd.disconnect()


class Avisos(unittest.TestCase):
    def test_estudiante(self):
        h = (BASE / "templates" / "alumno.html").read_text(encoding="utf-8")
        for frase in ("La nota la pone siempre tu docente", "puede responderte en lugar de la IA",
                      "Lo que escribís se envía", "información reservada o confidencial"):
            self.assertIn(frase, h)

    def test_donde_se_ofrece(self):
        frase = ("Este servicio se ofrece hoy en América Latina. Todavía no se ofrece en la Unión Europea, "
                 "el resto de Europa ni Estados Unidos.")
        for nombre in ("login", "presentacion", "resumen", "filminas", "privacidad_sitio"):
            self.assertIn(frase, (BASE / "templates" / (nombre + ".html")).read_text(encoding="utf-8"), nombre)


if __name__ == "__main__":
    unittest.main()
