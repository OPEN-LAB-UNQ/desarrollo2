"""Enlace de invitación (/unirse/<código>): un estudiante nuevo crea su cuenta y queda en esa actividad.

Caso real (16/10/2026): el docente de una actividad necesitaba invitar a sus estudiantes con un enlace. Sin él,
quien olvidaba escribir el código caía en el caso por defecto para estudiantes nuevos, que es otra actividad.
"""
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
import email_access  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402
import public_readiness  # noqa: E402

CODIGO = "D2-PRUE-BA01"
CLAVE = "Una clave de prueba larga 2026"


class EnlaceActividadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        account_auth.ensure_schema(A.DBConn)
        permisos.ensure_schema(A.DBConn)
        privacy.ensure_schema(A.DBConn)
        email_access.ensure_schema(A.DBConn)
        public_readiness.ensure_schema()
        caso = db.guardar_caso(None, "Caso de la invitación", "Eje", "Descripción", "Consigna", "Guía", "Prompt", "Rúbrica")
        cls.por_defecto = db.crear_sesion("Actividad por defecto", caso_id=caso, activar=False)
        cls.invitada = db.crear_sesion("Actividad de la invitación", caso_id=caso, activar=False)
        with A.DBConn() as c:
            c.execute("INSERT INTO configuracion (clave, valor) VALUES ('new_student_default_case', ?)",
                      (json.dumps({"enabled": True, "case_id": caso, "session_id": cls.por_defecto}),))
        public_readiness.save_access_config(cls.invitada, enabled=True, code=CODIGO)

    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def setUp(self):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        self.correo_flag = patch.dict(os.environ, {"EMAIL_ACCESS_ENABLED": "1"})
        self.correo_flag.start()
        self.addCleanup(self.correo_flag.stop)

    def _privacidad(self, cliente, ruta):
        cliente.get(ruta)
        with cliente.session_transaction() as s:
            return {"privacy_csrf": s["privacy_csrf"], "privacy_version": privacy.NOTICE_VERSION, "privacy_read": "yes"}

    def _asignacion(self, correo):
        with A.DBConn() as c:
            return [int(r["session_id"]) for r in c.execute(
                "SELECT session_id FROM estado_alumnos WHERE lower(alumno_id)=?", (correo,)).fetchall()]

    def test_pagina_de_invitacion(self):
        cliente = same_origin_client(A.app)
        r = cliente.get(f"/unirse/{CODIGO}")
        self.assertEqual(r.status_code, 200)
        pagina = r.get_data(as_text=True)
        self.assertIn("Actividad de la invitación", pagina)
        self.assertIn(f"/cuenta/acceso?codigo={CODIGO}", pagina)
        self.assertIn(f"/latam?codigo={CODIGO}", pagina)
        self.assertEqual(cliente.get("/unirse/D2-NADA-0000").status_code, 404)

    def test_el_ingreso_completa_el_codigo_del_enlace(self):
        pagina = same_origin_client(A.app).get(f"/latam?codigo={CODIGO}").get_data(as_text=True)
        self.assertIn(f'value="{CODIGO}"', pagina)

    def test_cuenta_nueva_queda_en_la_actividad_aunque_ingrese_desde_otro_dispositivo(self):
        correo = "nueva.estudiante@ejemplo.edu"
        celular = same_origin_client(A.app)
        datos = self._privacidad(celular, f"/cuenta/acceso?codigo={CODIGO}")
        with patch.object(email_access, "send_link") as enviar:
            r = celular.post("/cuenta/acceso", data=dict(datos, username=correo, rol="alumno", codigo_acceso=CODIGO))
        self.assertEqual(r.status_code, 200)
        enviar.assert_called_once()
        self.assertEqual(public_readiness.codigo_pendiente(correo), CODIGO)
        # Simula que eligió su contraseña con el enlace del correo.
        with A.DBConn() as c:
            c.execute("UPDATE auth_accounts SET password_hash=?, must_change=0 WHERE email=?",
                      (account_auth.password_hash(CLAVE), correo))
        # Ingresa desde otra computadora, sin escribir el código.
        computadora = same_origin_client(A.app)
        datos = self._privacidad(computadora, "/latam")
        r = computadora.post("/latam", data=dict(datos, username=correo, rol="alumno", password=CLAVE, codigo_acceso=""))
        self.assertEqual(r.status_code, 302, r.get_data(as_text=True)[:200])
        self.assertEqual(self._asignacion(correo), [self.invitada])
        self.assertEqual(public_readiness.codigo_pendiente(correo), "")

    def test_sin_invitacion_sigue_el_caso_por_defecto(self):
        correo = "sin.invitacion@ejemplo.edu"
        with A.DBConn() as c:
            account_auth.provision(c, correo, "alumno", account_auth.password_hash(CLAVE))
            c.execute("UPDATE auth_accounts SET must_change=0 WHERE email=?", (correo,))
        cliente = same_origin_client(A.app)
        datos = self._privacidad(cliente, "/latam")
        self.assertEqual(cliente.post("/latam", data=dict(datos, username=correo, rol="alumno", password=CLAVE)).status_code, 302)
        self.assertEqual(self._asignacion(correo), [self.por_defecto])

    def test_sin_invitacion_un_correo_desconocido_no_se_guarda_ni_recibe_nada(self):
        # Caso real (06/11/2026): bots daban de alta correos ajenos y la casilla del proyecto les escribía.
        correo = "desconocido@ejemplo.edu"
        cliente = same_origin_client(A.app)
        pagina = cliente.get("/cuenta/acceso").get_data(as_text=True)
        self.assertIn('name="sitio_web"', pagina)
        self.assertIn("enlace de invitación", pagina)
        datos = self._privacidad(cliente, "/cuenta/acceso")
        with patch.object(email_access, "send_link") as enviar:
            r = cliente.post("/cuenta/acceso", data=dict(datos, username=correo, rol="alumno"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("Revisá tu correo", r.get_data(as_text=True))
        enviar.assert_not_called()
        with A.DBConn() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM auth_accounts WHERE email=?", (correo,)).fetchone())
        self.assertEqual(public_readiness.codigo_pendiente(correo), "")

    def test_codigo_invalido_no_se_guarda(self):
        cliente = same_origin_client(A.app)
        datos = self._privacidad(cliente, "/cuenta/acceso?codigo=D2-NADA-0000")
        with patch.object(email_access, "send_link") as enviar:
            r = cliente.post("/cuenta/acceso", data=dict(datos, username="otra@ejemplo.edu", rol="alumno", codigo_acceso="D2-NADA-0000"))
        self.assertEqual(r.status_code, 400)
        enviar.assert_not_called()
        self.assertEqual(public_readiness.codigo_pendiente("otra@ejemplo.edu"), "")


if __name__ == "__main__":
    unittest.main()
