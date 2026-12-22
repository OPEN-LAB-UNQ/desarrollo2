"""Borrado exacto por correo, respuestas en curso, pertenencia a la actividad y código vencido."""
from testing_utils import same_origin_client  # noqa: F401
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
import public_readiness  # noqa: E402
from activity_cleanup import delete_activity_records, menciona  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        account_auth.ensure_schema(A.DBConn)
        self.caso = db.guardar_caso(None, "Caso", "E", "D", "C", "G", "P", "")
        self.sid = db.crear_sesion("Actividad", caso_id=self.caso, activar=False)


class BorradoTests(Base):
    def test_menciona_solo_el_correo_exacto(self):
        self.assertTrue(menciona("Guardó evaluación para ana@x.edu.", "ana@x.edu"))
        self.assertTrue(menciona("(ANA@x.edu) entró", "ana@x.edu"))
        for otro in ("para mariana@x.edu", "para ana@x.edu.ar", "para juan.ana@x.edu", ""):
            self.assertFalse(menciona(otro, "ana@x.edu"), otro)

    def test_borrar_a_ana_conserva_los_eventos_de_mariana(self):
        for quien in ("ana@x.edu", "mariana@x.edu"):
            A.log_evento("PRUEBA", "docente@x.edu", "Sobre " + quien, caso_id=self.caso, session_id=self.sid)
        with A.DBConn() as c:
            delete_activity_records(c, self.caso, self.sid, "ana@x.edu")
            quedan = [r["detalle"] for r in c.execute("SELECT detalle FROM eventos_pedagogicos WHERE session_id=?", (self.sid,)).fetchall()]
        self.assertEqual(quedan, ["Sobre mariana@x.edu"])


class RespuestaEnCursoTests(Base):
    def test_sabe_si_el_mensaje_sigue(self):
        db.guardar("e@x.edu", "Alumno", "IA", "hola", espacio="IA", caso_id=self.caso, session_id=self.sid)
        self.assertTrue(A._sigue_el_mensaje("e@x.edu", self.caso, self.sid, "hola"))
        with A.DBConn() as c:
            delete_activity_records(c, self.caso, self.sid, "e@x.edu")
        self.assertFalse(A._sigue_el_mensaje("e@x.edu", self.caso, self.sid, "hola"))


class PertenenciaTests(Base):
    def test_solo_estudiantes_de_la_actividad(self):
        with A.DBConn() as c:
            c.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", ("e@x.edu", self.sid, self.caso))
        self.assertTrue(A._es_de_la_actividad("E@x.edu", self.caso, self.sid))
        self.assertFalse(A._es_de_la_actividad("otra@x.edu", self.caso, self.sid))


class CodigoVencidoTests(Base):
    def _entrar(self, ya_tiene):
        with patch.object(public_readiness, "join_activity_by_code", lambda *a: (None, "El código de actividad venció.")), \
                patch.object(A, "trabajos_disponibles_alumno", lambda u: [{"id": 1}] if ya_tiene else []), \
                patch.object(A, "asignar_trabajo_alumno_si_corresponde", lambda: None), \
                patch.object(A, "borrar_codigo_pendiente", lambda u: None), \
                patch.object(account_auth, "revoke", lambda: None), \
                patch.object(A, "render_template", lambda *a, **k: "RECHAZADO"):
            with A.app.test_request_context():
                A.session.update(username="e@x.edu", rol="alumno", pending_activity_code="VIEJO")
                return A.complete_account_login()

    def test_quien_ya_tiene_actividad_entra(self):
        self.assertEqual(self._entrar(True).status_code, 302)

    def test_quien_es_nuevo_sigue_sin_entrar(self):
        self.assertEqual(self._entrar(False), "RECHAZADO")


if __name__ == "__main__":
    unittest.main()
