"""LTI 1.3: ingreso desde el aula virtual, validaciones del id_token, actividad del curso y devolución de notas."""
import json
import os
import sqlite3
import tempfile
import time
import unittest
import urllib.parse
from types import SimpleNamespace
from unittest import mock

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from flask import Flask, session

import lti

ISS = "https://moodle.ejemplo.edu"
CLIENT = "cliente-123"


class _DB:
    def __init__(self, ruta):
        self.ruta = ruta

    def __call__(self):
        return self

    def __enter__(self):
        self.conn = sqlite3.connect(self.ruta)
        self.conn.row_factory = sqlite3.Row
        return self.conn

    def __exit__(self, tipo, *_):
        if tipo is None:
            self.conn.commit()
        self.conn.close()


def _jwk_publica(clave, kid):
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(clave.public_key()))
    jwk.update(kid=kid, alg="RS256", use="sig")
    return jwk


class LtiTests(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.mkdtemp()
        self.db = _DB(os.path.join(carpeta, "lti.db"))
        lti.ensure_schema(self.db)
        os.environ["LTI_PRIVATE_KEY_FILE"] = os.path.join(carpeta, "herramienta.pem")
        os.environ["PUBLIC_BASE_URL"] = "https://d2.test"
        lti.generate_key()
        lti._jwks_cache.clear()
        lti._token_cache.clear()
        self.clave_plataforma = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        with self.db() as c:
            c.execute("""INSERT INTO lti_platforms(nombre, issuer, client_id, auth_login_url, auth_token_url, jwks_url,
                deployment_ids, session_id, enabled, created_at) VALUES(?,?,?,?,?,?,?,?,1,?)""",
                      ("Moodle de prueba", ISS, CLIENT, ISS + "/mod/lti/auth.php", ISS + "/mod/lti/token.php",
                       ISS + "/mod/lti/certs.php", json.dumps(["1"]), 46, time.time()))
        self.cuentas = {}
        self.asignados = []
        self.permisos = set()
        self.leidos = set()

        def cuenta(email, role):
            return self.cuentas.get((email, role))

        def crear_alumno(email):
            self.cuentas[(email, "alumno")] = {"id": len(self.cuentas) + 1, "email": email, "role": "alumno",
                                               "enabled": 1, "must_change": 0}
            return self.cuentas[(email, "alumno")]

        def iniciar_sesion(account):
            session.update(username=account["email"], rol=account["role"], auth_token="x")
            return True

        def asignar(email, sid):
            self.asignados.append((email, sid))
            return 7

        with self.db() as c:  # account_auth.revoke() borra la sesión anterior
            c.execute("CREATE TABLE auth_sessions (id INTEGER PRIMARY KEY, token_hash TEXT, account_id INTEGER, expires_at REAL)")
        self.app = Flask(__name__)
        self.app.secret_key = "testing-only"
        self.app.extensions["account_auth_db"] = self.db
        self.app.add_url_rule("/alumno", "alumno", lambda: "alumno")
        self.app.add_url_rule("/docente", "docente", lambda: "docente")
        self.app.add_url_rule("/", "login", lambda: "login")
        self.app.add_url_rule("/privacidad", "privacidad", lambda: "aviso")
        lti.register(self.app, self.db, SimpleNamespace(limit=lambda _: lambda f: f), {
            "cuenta": cuenta, "crear_alumno": crear_alumno,
            "docente_puede": lambda account_id, sid: (account_id, sid) in self.permisos,
            "asignar_alumno": asignar, "iniciar_sesion": iniciar_sesion,
            "privacidad_leida": lambda email, role: (email, role) in self.leidos,
        })
        self.http = self.app.test_client()
        self.enviados = []
        self.parche = mock.patch.object(lti, "_http_json", side_effect=self._http_falso)
        self.parche.start()
        self.addCleanup(self.parche.stop)

    # Plataforma simulada: JWKS, token y publicación de notas.
    def _http_falso(self, url, data=None, headers=None, timeout=10):
        if url.endswith("/certs.php"):
            return {"keys": [_jwk_publica(self.clave_plataforma, "k1")]}
        if url.endswith("/token.php"):
            self.enviados.append(("token", data))
            return {"access_token": "tok-ags", "expires_in": 3600}
        self.enviados.append(("score", url, json.loads(data.decode()), headers))
        return {}

    def iniciar(self):
        r = self.http.post("/lti/login", data={"iss": ISS, "login_hint": "u1", "client_id": CLIENT,
                                               "target_link_uri": "https://d2.test/lti/launch", "lti_message_hint": "m"})
        self.assertEqual(r.status_code, 302)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(r.headers["Location"]).query)
        self.assertEqual(q["redirect_uri"], ["https://d2.test/lti/launch"])
        self.assertEqual(q["response_mode"], ["form_post"])
        return q["state"][0], q["nonce"][0]

    def token(self, nonce, **cambios):
        ahora = int(time.time())
        claims = {
            "iss": ISS, "aud": CLIENT, "sub": "moodle-user-9", "iat": ahora, "exp": ahora + 300, "nonce": nonce,
            "email": "Ana@Ejemplo.edu",
            lti.CLAIM + "version": "1.3.0", lti.CLAIM + "message_type": "LtiResourceLinkRequest",
            lti.CLAIM + "deployment_id": "1",
            lti.CLAIM + "roles": ["http://purl.imsglobal.org/vocab/lis/v2/membership#Learner"],
            lti.CLAIM + "context": {"id": "curso-55", "title": "Comercio electrónico"},
            lti.CLAIM + "resource_link": {"id": "enlace-1"},
            lti.AGS_CLAIM: {"scope": [lti.AGS_SCOPE_SCORE], "lineitem": ISS + "/mod/lti/services.php/2/lineitems/8/lineitem?type_id=1"},
        }
        claims.update(cambios)
        return jwt.encode({k: v for k, v in claims.items() if v is not None}, self.clave_plataforma,
                          algorithm="RS256", headers={"kid": "k1"})

    def lanzar(self, **cambios):
        state, nonce = self.iniciar()
        return self.http.post("/lti/launch", data={"state": state, "id_token": self.token(nonce, **cambios)})

    def test_estudiante_entra_queda_asignado_y_lee_el_aviso(self):
        r = self.lanzar()
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers["Location"].endswith("/lti/privacidad"))
        self.assertEqual(self.asignados, [("ana@ejemplo.edu", 46)])
        with self.db() as c:
            link = dict(c.execute("SELECT * FROM lti_links").fetchone())
            self.assertEqual(c.execute("SELECT count(*) FROM lti_states").fetchone()[0], 0)
        self.assertEqual((link["email"], link["sub"], link["session_id"]), ("ana@ejemplo.edu", "moodle-user-9", 46))
        # Sin confirmar la lectura no avanza; confirmándola, va a su actividad.
        with self.http.session_transaction() as s:
            csrf = s.setdefault("privacy_csrf", "csrf-x")
        from privacy import NOTICE_VERSION
        with mock.patch("privacy.record_ack") as registrar:
            r = self.http.post("/lti/privacidad", data={"privacy_csrf": csrf, "privacy_version": NOTICE_VERSION})
            self.assertEqual(r.status_code, 200)
            r = self.http.post("/lti/privacidad", data={"privacy_csrf": csrf, "privacy_version": NOTICE_VERSION,
                                                       "privacy_read": "yes"})
            self.assertEqual(r.status_code, 303)
            self.assertIn("/alumno?caso_id=7&session_id=46", r.headers["Location"])
            registrar.assert_called_once()

    def test_quien_ya_leyo_el_aviso_entra_directo(self):
        self.leidos.add(("ana@ejemplo.edu", "alumno"))
        r = self.lanzar()
        self.assertIn("/alumno?caso_id=7&session_id=46", r.headers["Location"])

    def test_el_curso_vinculado_manda_sobre_la_actividad_por_defecto(self):
        self.leidos.add(("ana@ejemplo.edu", "alumno"))
        with self.db() as c:
            c.execute("INSERT INTO lti_contexts(platform_id, context_id, titulo, session_id, created_at) VALUES(1,'curso-55','',47,0)")
        self.lanzar()
        self.assertEqual(self.asignados, [("ana@ejemplo.edu", 47)])

    def test_rechazos(self):
        casos = {
            "aud": ("otro-cliente", "No se pudo verificar"),
            "exp": (int(time.time()) - 3600, "No se pudo verificar"),
            lti.CLAIM + "deployment_id": ("9", "no está habilitada"),
            lti.CLAIM + "version": ("1.1", "versión de LTI"),
            "email": (None, "no compartió tu correo"),
        }
        for campo, (valor, mensaje) in casos.items():
            with self.subTest(campo=campo):
                r = self.lanzar(**{campo: valor})
                self.assertEqual(r.status_code, 400)
                self.assertIn(mensaje, r.get_data(as_text=True))
        self.assertEqual(self.asignados, [])

    def test_estado_de_un_solo_uso_y_nonce(self):
        state, nonce = self.iniciar()
        datos = {"state": state, "id_token": self.token(nonce)}
        self.assertEqual(self.http.post("/lti/launch", data=datos).status_code, 303)
        self.assertEqual(self.http.post("/lti/launch", data=datos).status_code, 400)  # el mismo estado no se reutiliza
        state, _ = self.iniciar()
        r = self.http.post("/lti/launch", data={"state": state, "id_token": self.token("otro-nonce")})
        self.assertEqual(r.status_code, 400)

    def test_firma_de_otra_clave(self):
        state, nonce = self.iniciar()
        intrusa = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        falso = jwt.decode(self.token(nonce), options={"verify_signature": False})
        token = jwt.encode(falso, intrusa, algorithm="RS256", headers={"kid": "k1"})
        self.assertEqual(self.http.post("/lti/launch", data={"state": state, "id_token": token}).status_code, 400)

    def test_plataforma_no_registrada(self):
        r = self.http.post("/lti/login", data={"iss": "https://otro.edu", "login_hint": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("no está registrada", r.get_data(as_text=True))

    def test_docente_necesita_cuenta_y_permiso(self):
        rol = [["http://purl.imsglobal.org/vocab/lis/v2/membership#Instructor"]]
        r = self.lanzar(**{lti.CLAIM + "roles": rol[0]})
        self.assertIn("no está habilitada", r.get_data(as_text=True))
        self.cuentas[("ana@ejemplo.edu", "docente")] = {"id": 30, "email": "ana@ejemplo.edu", "role": "docente",
                                                        "enabled": 1, "must_change": 0}
        r = self.lanzar(**{lti.CLAIM + "roles": rol[0]})
        self.assertIn("no tiene permiso", r.get_data(as_text=True))
        self.permisos.add((30, 46))
        self.leidos.add(("ana@ejemplo.edu", "docente"))
        r = self.lanzar(**{lti.CLAIM + "roles": rol[0]})
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers["Location"].endswith("/docente"))
        with self.http.session_transaction() as s:
            self.assertEqual(s["actividad_docente"], 46)
        self.assertEqual(self.asignados, [])  # un docente no queda inscripto como estudiante

    def test_roles(self):
        self.assertEqual(lti.rol_desde_lti(["http://purl.imsglobal.org/vocab/lis/v2/membership#Learner"]), "alumno")
        self.assertEqual(lti.rol_desde_lti(["http://purl.imsglobal.org/vocab/lis/v2/membership/Instructor#TeachingAssistant"]), "docente")
        self.assertEqual(lti.rol_desde_lti(["http://purl.imsglobal.org/vocab/lis/v2/institution/person#Administrator"]), "docente")
        self.assertEqual(lti.rol_desde_lti([]), "alumno")

    def test_la_nota_cerrada_vuelve_al_libro_de_calificaciones(self):
        self.leidos.add(("ana@ejemplo.edu", "alumno"))
        self.lanzar()
        self.assertEqual(lti.enviar_notas(self.db, "ana@ejemplo.edu", 46, 8, "Buen recorrido"), 1)
        token = [e for e in self.enviados if e[0] == "token"][0][1]
        self.assertEqual(token["scope"], lti.AGS_SCOPE_SCORE)
        afirmacion = jwt.decode(token["client_assertion"], options={"verify_signature": False})
        self.assertEqual((afirmacion["iss"], afirmacion["aud"]), (CLIENT, ISS + "/mod/lti/token.php"))
        _, url, cuerpo, cabeceras = [e for e in self.enviados if e[0] == "score"][0]
        self.assertEqual(url, ISS + "/mod/lti/services.php/2/lineitems/8/lineitem/scores?type_id=1")
        self.assertEqual((cuerpo["userId"], cuerpo["scoreGiven"], cuerpo["scoreMaximum"]), ("moodle-user-9", 8, 10))
        self.assertEqual(cuerpo["comment"], "Buen recorrido")
        self.assertEqual(cabeceras["Authorization"], "Bearer tok-ags")
        with self.db() as c:
            self.assertEqual(c.execute("SELECT estado FROM lti_scores").fetchone()[0], "enviada")
        # Otro estudiante u otra actividad: nada que enviar.
        self.assertEqual(lti.enviar_notas(self.db, "otra@ejemplo.edu", 46, 8), 0)
        self.assertEqual(lti.enviar_notas(self.db, "ana@ejemplo.edu", 99, 8), 0)

    def test_sin_lineitem_se_busca_la_columna_en_lineitems(self):
        # Moodle de prueba (17/10/2026): manda 'lineitem' vacío y la lista del curso en 'lineitems'.
        self.leidos.add(("ana@ejemplo.edu", "alumno"))
        lista = ISS + "/mod/lti/services.php/2/lineitems?type_id=1"
        self.lanzar(**{lti.AGS_CLAIM: {"scope": [lti.AGS_SCOPE_SCORE, lti.AGS_SCOPE_LINEITEM_RO],
                                       "lineitems": lista, "lineitem": ""}})
        columna = ISS + "/mod/lti/services.php/2/lineitems/9/lineitem?type_id=1"
        original = self._http_falso

        def con_lista(url, data=None, headers=None, timeout=10):
            if url.startswith(lista):
                self.assertIn("resource_link_id=enlace-1", url)
                return [{"id": ISS + "/otra", "resourceLinkId": "otro"}, {"id": columna, "resourceLinkId": "enlace-1"}]
            return original(url, data, headers, timeout)

        lti._http_json.side_effect = con_lista
        self.assertEqual(lti.enviar_notas(self.db, "ana@ejemplo.edu", 46, 9), 1)
        self.assertEqual([e[1] for e in self.enviados if e[0] == "score"],
                         [ISS + "/mod/lti/services.php/2/lineitems/9/lineitem/scores?type_id=1"])

    def test_sin_permiso_de_notas_queda_registrado_el_error(self):
        self.leidos.add(("ana@ejemplo.edu", "alumno"))
        self.lanzar(**{lti.AGS_CLAIM: {"scope": [], "lineitem": ISS + "/li/1"}})
        self.assertEqual(lti.enviar_notas(self.db, "ana@ejemplo.edu", 46, 6), 0)
        with self.db() as c:
            self.assertEqual(c.execute("SELECT estado FROM lti_scores").fetchone()[0], "error")

    def test_el_estado_se_guarda_tambien_en_postgresql(self):
        # Error real del 17/10/2026: en PostgreSQL se agregaba RETURNING id y lti_states no tiene id.
        import db_backend
        self.assertNotIn("RETURNING", db_backend._translate_sql(lti.SQL_GUARDAR_ESTADO)[0])

    def test_claves_publicas_de_la_herramienta(self):
        claves = self.http.get("/lti/jwks").get_json()["keys"]
        self.assertEqual(len(claves), 1)
        self.assertNotIn("d", claves[0])  # nunca la parte privada
        self.assertEqual(claves[0]["kid"], lti.public_jwk()["kid"])


if __name__ == "__main__":
    unittest.main()
