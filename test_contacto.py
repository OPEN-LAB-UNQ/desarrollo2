"""Formulario de contacto de la presentación: validación, guardado, aviso por correo y listado de administradores."""
from testing_utils import same_origin_client
import os
import random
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
import contacto  # noqa: E402
import db  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402

FORM = {"nombre": "Ana Pérez", "institucion": "Universidad de Prueba", "correo": "Ana@Prueba.edu",
        "mensaje": "Queremos evaluar una prueba institucional en dos materias."}


class ContactoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        account_auth.ensure_schema(A.DBConn)
        permisos.ensure_schema(A.DBConn)
        privacy.ensure_schema(A.DBConn)
        contacto.ensure_schema(A.DBConn)
        with A.DBConn() as c:
            for email in ("doc@x.edu", "admin@x.edu"):
                account_auth.provision(c, email, "docente", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")
            admin = c.execute("SELECT id FROM auth_accounts WHERE email='admin@x.edu'").fetchone()["id"]
            permisos.alta_administrador(c, int(admin), "test")

    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def setUp(self):
        # Límite por IP: cada prueba usa una IP distinta, así no hace falta vaciar el almacén de límites.
        self.ip = {"X-Real-IP": "10.%d.%d.%d" % tuple(random.randint(1, 250) for _ in range(3))}
        with A.DBConn() as c:
            c.execute("DELETE FROM contactos_institucionales")

    def cliente_con_token(self):
        cliente = same_origin_client(A.app)
        cliente.get("/presentacion")
        with cliente.session_transaction() as s:
            token = s["contacto_csrf"]
        return cliente, token

    def cliente_docente(self, email):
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

    def test_presentacion_muestra_formulario(self):
        html = same_origin_client(A.app).get("/presentacion").get_data(as_text=True)
        self.assertIn('action="/presentacion/contacto"', html)
        self.assertIn('name="csrf"', html)

    def test_sin_destino_guarda_y_no_manda(self):
        cliente, token = self.cliente_con_token()
        with patch.dict(os.environ, {"CONTACTO_DESTINO": ""}), patch.object(contacto, "notificar") as avisar:
            r = cliente.post("/presentacion/contacto", headers=self.ip, data={**FORM, "csrf": token})
        self.assertEqual(r.status_code, 302)
        avisar.assert_not_called()
        self.assertEqual(contacto.listar(A.DBConn)[0]["notificado"], 0)

    def test_guarda_y_avisa(self):
        cliente, token = self.cliente_con_token()
        with patch.dict(os.environ, {"CONTACTO_DESTINO": "equipo@ejemplo.edu"}), patch.object(contacto, "notificar") as avisar:
            r = cliente.post("/presentacion/contacto", headers=self.ip, data={**FORM, "csrf": token})
        self.assertEqual(r.status_code, 302)
        self.assertIn("contacto=ok", r.headers["Location"])
        avisar.assert_called_once()
        datos, contacto_id = avisar.call_args.args
        self.assertEqual(datos["correo"], "ana@prueba.edu")
        filas = contacto.listar(A.DBConn)
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]["id"], contacto_id)
        self.assertEqual(filas[0]["notificado"], 1)

    def test_si_el_correo_falla_la_consulta_queda_guardada(self):
        cliente, token = self.cliente_con_token()
        with patch.object(contacto, "notificar", side_effect=RuntimeError("smtp caído")):
            r = cliente.post("/presentacion/contacto", headers=self.ip, data={**FORM, "csrf": token})
        self.assertEqual(r.status_code, 302)
        filas = contacto.listar(A.DBConn)
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]["notificado"], 0)

    def test_validacion_devuelve_el_formulario_con_los_datos(self):
        cliente, token = self.cliente_con_token()
        with patch.object(contacto, "notificar") as avisar:
            r = cliente.post("/presentacion/contacto", headers=self.ip, data={**FORM, "correo": "sin-arroba", "csrf": token})
        self.assertEqual(r.status_code, 400)
        html = r.get_data(as_text=True)
        self.assertIn("Revisá el correo", html)
        self.assertIn("Universidad de Prueba", html)
        avisar.assert_not_called()
        self.assertEqual(contacto.listar(A.DBConn), [])

    def test_csrf_y_trampa_para_bots(self):
        cliente, token = self.cliente_con_token()
        with patch.object(contacto, "notificar") as avisar:
            self.assertEqual(cliente.post("/presentacion/contacto", headers=self.ip, data={**FORM, "csrf": "otro"}).status_code, 400)
            r = cliente.post("/presentacion/contacto", headers=self.ip, data={**FORM, "csrf": token, "sitio_web": "http://spam"})
        self.assertEqual(r.status_code, 302)
        avisar.assert_not_called()
        self.assertEqual(contacto.listar(A.DBConn), [])

    def test_limite_por_hora(self):
        cliente, token = self.cliente_con_token()
        with patch.object(contacto, "notificar"):
            codigos = [cliente.post("/presentacion/contacto", headers=self.ip, data={**FORM, "csrf": token}).status_code for _ in range(6)]
        self.assertEqual(codigos[:5], [302] * 5)
        self.assertEqual(codigos[5], 429)

    def test_listado_solo_administradores(self):
        contacto.registrar(A.DBConn, {**contacto.validar(FORM)[0]})
        self.assertIn(same_origin_client(A.app).get("/docente/contactos").status_code, (302, 403))  # anónimo: al login
        self.assertEqual(self.cliente_docente("doc@x.edu").get("/docente/contactos").status_code, 403)
        r = self.cliente_docente("admin@x.edu").get("/docente/contactos")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Universidad de Prueba", r.get_data(as_text=True))

    def test_notificar_usa_reply_to(self):
        enviados = []

        class Fake:
            def send_message(self, msg):
                enviados.append(msg)

            def quit(self):
                pass

        with patch.object(contacto.email_access, "smtp_connection", return_value=Fake()), \
             patch.object(contacto.email_access, "mail_settings", return_value=("h", 587, "u", "p", "noreply@ejemplo.edu")), \
             patch.dict(os.environ, {"CONTACTO_DESTINO": "equipo@ejemplo.edu"}):
            contacto.notificar(contacto.validar(FORM)[0], 7)
        self.assertEqual(len(enviados), 1)
        self.assertEqual(enviados[0]["To"], "equipo@ejemplo.edu")
        self.assertEqual(enviados[0]["Reply-To"], "ana@prueba.edu")
        self.assertIn("#7", enviados[0]["Subject"])


if __name__ == "__main__":
    unittest.main()
