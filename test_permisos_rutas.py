"""Aislamiento entre docentes en todas las superficies: la app real sobre una base SQLite temporal.

Docente A (responsable de la actividad 1), B (responsable de la 2), C (codocente de la 1),
ADMIN (administrador). La actividad 3 no tiene asignación: solo la ve el administrador.
"""
from testing_utils import same_origin_client
import os
import tempfile
import unittest
from unittest.mock import patch

_fd, _SQLITE = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DESARROLLO2_SQLITE_PATH"] = _SQLITE  # antes de importar la app: nunca la base real
os.environ["DESARROLLO2_TESTING"] = "1"
os.environ.pop("DATABASE_URL", None)

import db_backend  # noqa: E402

db_backend.DATABASE_URL = ""

_ENTORNO = dict(os.environ)  # app.py carga .env con override: no debe afectar a las demás pruebas
import app as A  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)
import account_auth  # noqa: E402
import db  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402

ALUMNO = "estudiante.prueba@ejemplo.edu"

# (método, ruta, acción mínima necesaria). {sid} se reemplaza por la actividad consultada.
SUPERFICIES = [
    ("GET", "/api/docente/entrega/" + ALUMNO + "?session_id={sid}", "ver"),
    ("GET", "/api/docente/evidencias/" + ALUMNO + "?session_id={sid}", "ver"),
    ("GET", "/api/docente/historial/" + ALUMNO + "?session_id={sid}", "ver"),
    ("GET", "/api/docente/eventos/" + ALUMNO + "?session_id={sid}", "ver"),
    ("GET", "/api/docente/ficha_estado/" + ALUMNO + "?session_id={sid}", "ver"),
    ("GET", "/api/docente/evaluacion/" + ALUMNO + "?session_id={sid}", "ver"),
    ("GET", "/api/docente/evaluacion_coevaluacion/" + ALUMNO + "?session_id={sid}", "ver"),
    ("GET", "/api/docente/validacion/" + ALUMNO + "?session_id={sid}", "ver"),
    ("GET", "/api/docente/metricas_edid?session_id={sid}", "ver"),
    ("GET", "/api/docente/codigo_acceso?session_id={sid}", "ver"),
    ("GET", "/api/docente/diversidad?session_id={sid}", "ver"),
    ("GET", "/api/docente/resumen_sesion?session_id={sid}", "ver"),
    ("GET", "/api/docente/limpieza_alumnos?session_id={sid}", "ver"),
    ("GET", "/api/docente/alumnos?session_id={sid}", "ver"),
    ("GET", "/rebuild?session_id={sid}", "ver"),
    ("POST", "/api/docente/evaluacion/" + ALUMNO + "?session_id={sid}", "editar"),
    ("POST", "/api/docente/validacion/" + ALUMNO + "?session_id={sid}", "editar"),
    ("POST", "/api/docente/mecanismo_edid", "editar"),
    ("POST", "/api/docente/alumno_visibilidad", "editar"),
    ("POST", "/api/docente/codigo_acceso", "editar"),
    ("POST", "/api/docente/trabajos_contactos/activar", "administrar"),
    ("POST", "/docente/sesiones/activar", "global"),  # cambia la actividad activa de todos
    ("POST", "/docente/borrar_alumno", "administrar"),
    ("POST", "/docente/borrar", "administrar"),
]
CUERPOS = {
    "/api/docente/evaluacion/": {"comprension_problema": 1, "estado": "borrador"},
    "/api/docente/validacion/": {"correspondencia": "alta"},
    "/api/docente/mecanismo_edid": {"mecanismo": "exploracion_flexible"},
    "/api/docente/alumno_visibilidad": {"alumno_id": ALUMNO, "oculto": True},
    "/api/docente/codigo_acceso": {"enabled": False},
    "/api/docente/trabajos_contactos/activar": {},
    "/docente/sesiones/activar": {},
    "/docente/borrar_alumno": {"alumno_id": ALUMNO},
    "/docente/borrar": {"confirmacion": "BORRAR SESION"},
}
PERMITE = {"responsable": {"ver", "editar", "administrar"}, "codocente": {"ver", "editar"}, "admin": {"ver", "editar", "administrar", "global"}}


class PermisosRutasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Otros módulos de prueba pudieron importar db antes con otra base temporal: fijar la nuestra.
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        account_auth.ensure_schema(A.DBConn)
        permisos.ensure_schema(A.DBConn)
        privacy.ensure_schema(A.DBConn)
        A.hitos.ensure_schema(A.DBConn)
        A.lista_curso.ensure_schema(A.DBConn)
        from rebuild import ensure_schema as ensure_rebuild_schema
        ensure_rebuild_schema(A.DBConn)
        from public_readiness import ensure_schema as ensure_public_schema
        ensure_public_schema()
        with A.DBConn() as c:
            for email in ("a@x.edu", "b@x.edu", "c@x.edu", "admin@x.edu"):
                account_auth.provision(c, email, "docente", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")
            cls.cuentas = {r["email"]: int(r["id"]) for r in c.execute("SELECT id, email FROM auth_accounts").fetchall()}
        caso = db.guardar_caso(None, "Caso de prueba", "Eje", "Descripción", "Consigna", "Guía", "Prompt", "Rúbrica")
        cls.s1 = db.crear_sesion("Actividad A", caso_id=caso, activar=False)
        cls.s2 = db.crear_sesion("Actividad B", caso_id=caso, activar=False)
        cls.s3 = db.crear_sesion("Sin asignación", caso_id=caso, activar=False)
        with A.DBConn() as c:
            permisos.asignar(c, cls.cuentas["a@x.edu"], cls.s1, "responsable", "test")
            permisos.asignar(c, cls.cuentas["b@x.edu"], cls.s2, "responsable", "test")
            permisos.asignar(c, cls.cuentas["c@x.edu"], cls.s1, "codocente", "test")
            permisos.alta_administrador(c, cls.cuentas["admin@x.edu"], "test")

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
            datos = {"username": s["username"], "rol": s["rol"], "auth_token": s["auth_token"], "privacy_version": privacy.NOTICE_VERSION}
        with cliente.session_transaction() as s:
            s.update(datos)
        return cliente

    def pedir(self, cliente, metodo, ruta, sid):
        ruta = ruta.replace("{sid}", str(sid))
        if metodo == "GET":
            return cliente.get(ruta)
        cuerpo = dict(next(v for k, v in CUERPOS.items() if ruta.startswith(k)))
        cuerpo["session_id"] = sid
        if ruta.startswith("/docente/sesiones/"):
            return cliente.post(ruta, data=cuerpo)  # formulario clásico, no JSON
        return cliente.post(ruta, json=cuerpo)

    def _recorrer(self, email, permiso, sid, mensaje):
        cliente = self.cliente(email)
        for metodo, ruta, accion in SUPERFICIES:
            if ruta.startswith("/docente/borrar") and permiso and accion in PERMITE[permiso]:
                continue  # no vaciar la base de prueba a mitad del recorrido
            with self.subTest(usuario=email, metodo=metodo, ruta=ruta):
                r = self.pedir(cliente, metodo, ruta, sid)
                if permiso and accion in PERMITE[permiso]:
                    self.assertNotEqual(r.status_code, 403, mensaje + f": {metodo} {ruta} -> {r.status_code}")
                    self.assertLess(r.status_code, 500, mensaje + f": {metodo} {ruta} -> {r.status_code} {r.get_data(as_text=True)[:120]}")
                else:
                    self.assertEqual(r.status_code, 403, mensaje + f": {metodo} {ruta} -> {r.status_code} {r.get_data(as_text=True)[:80]}")

    def test_responsable_accede_a_lo_suyo(self):
        self._recorrer("a@x.edu", "responsable", self.s1, "A sobre su actividad")

    def test_docente_no_ve_ni_modifica_la_actividad_de_otro(self):
        self._recorrer("a@x.edu", None, self.s2, "A sobre la actividad de B")
        self._recorrer("b@x.edu", None, self.s1, "B sobre la actividad de A")

    def test_actividad_sin_asignacion_solo_administrador(self):
        self._recorrer("a@x.edu", None, self.s3, "A sobre actividad sin dueño")
        self._recorrer("admin@x.edu", "admin", self.s3, "administrador sobre actividad sin dueño")

    def test_codocente_ve_y_edita_pero_no_administra(self):
        self._recorrer("c@x.edu", "codocente", self.s1, "C codocente de A")

    def test_administrador_accede_a_todo(self):
        for sid in (self.s1, self.s2):
            self._recorrer("admin@x.edu", "admin", sid, "administrador")

    def test_listados_filtrados(self):
        a = self.cliente("a@x.edu")
        sesiones = a.get("/api/docente/sesiones").get_json()["sesiones"]
        self.assertEqual({s["id"] for s in sesiones}, {self.s1})
        trabajos = a.get("/api/docente/trabajos_contactos").get_json()
        self.assertEqual({t["session_id"] for t in trabajos if t["session_id"]}, {self.s1})
        self.assertEqual(a.get("/pendientes-docentes").status_code, 200)
        admin = self.cliente("admin@x.edu")
        self.assertTrue({self.s1, self.s2, self.s3} <= {s["id"] for s in admin.get("/api/docente/sesiones").get_json()["sesiones"]})
        rebuild = a.get("/rebuild").get_data(as_text=True)
        self.assertIn("Actividad A", rebuild)
        self.assertNotIn("Actividad B", rebuild)

    def test_panel_usa_la_actividad_propia_sin_tocar_la_global(self):
        # Caso real (16/10/2026): un docente cuya única actividad no es la activa global veía todo el panel en 403.
        db.activar_sesion(self.s1)
        b = self.cliente("b@x.edu")
        with A.DBConn() as c:
            propias = set(permisos.actividades_de(c, self.cuentas["b@x.edu"]))
        datos = b.get("/api/docente/sesiones").get_json()
        self.assertIn(datos["activa"]["id"], propias)
        self.assertEqual(datos["activa_global_id"], self.s1)
        for ruta in ("/api/docente/alumnos", "/api/docente/resumen_sesion", "/api/docente/limpieza_alumnos"):
            self.assertEqual(b.get(ruta).status_code, 200, ruta)
        self.assertIn(f'id="mecanismo-session-id" value="{datos["activa"]["id"]}"', b.get("/docente").get_data(as_text=True))
        # Elegir: solo entre las propias, y sin cambiar la actividad activa global.
        self.assertEqual(b.post("/api/docente/actividad_actual", json={"session_id": self.s1}).status_code, 403)
        self.assertEqual(b.post("/api/docente/actividad_actual", json={}).status_code, 400)
        self.assertEqual(b.post("/api/docente/actividad_actual", json={"session_id": self.s2}).status_code, 200)
        self.assertEqual(b.get("/api/docente/resumen_sesion").get_json()["sesion_titulo"], "Actividad B")
        self.assertEqual(db.get_sesion_activa_id(), self.s1)
        # El administrador también puede trabajar en otra actividad sin cambiarla para los demás.
        admin = self.cliente("admin@x.edu")
        self.assertEqual(admin.get("/api/docente/sesiones").get_json()["activa"]["id"], self.s1)
        self.assertEqual(admin.post("/api/docente/actividad_actual", json={"session_id": self.s3}).status_code, 200)
        self.assertEqual(admin.get("/api/docente/resumen_sesion").get_json()["sesion_titulo"], "Sin asignación")
        self.assertEqual(db.get_sesion_activa_id(), self.s1)
        # El debate grupal que ve cada docente es el de su actividad, nunca el de la global ajena.
        with A.DBConn() as c:
            caso = c.execute("SELECT caso_id FROM sesiones_actividad WHERE id=?", (self.s1,)).fetchone()["caso_id"]
        db.guardar("Todos", "alguien@x.edu", "Grupal", "DEBATE_DE_A", espacio="Grupal", tipo_evento="mensaje_grupal", caso_id=caso, session_id=self.s1)
        db.guardar("Todos", "otro@x.edu", "Grupal", "DEBATE_DE_B", espacio="Grupal", tipo_evento="mensaje_grupal", caso_id=caso, session_id=self.s2)
        grupal_b = b.get("/api/grupal/historial").get_data(as_text=True)
        self.assertIn("DEBATE_DE_B", grupal_b)
        self.assertNotIn("DEBATE_DE_A", grupal_b)
        # Un docente sin actividades sigue sin ver nada.
        with A.DBConn() as c:
            account_auth.provision(c, "sin@x.edu", "docente", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0 WHERE email='sin@x.edu'")
        sin = self.cliente("sin@x.edu")
        self.assertIsNone(sin.get("/api/docente/sesiones").get_json()["activa"])
        self.assertEqual(sin.get("/api/docente/alumnos").status_code, 403)
        self.assertEqual(sin.get("/api/grupal/historial").get_json(), [])

    def test_banco_de_casos_por_docente(self):
        # Caso real (16/10/2026): un docente veía los 40 casos del catálogo y podía editar o archivar cualquiera.
        with A.DBConn() as c:
            compartido = c.execute("SELECT caso_id FROM sesiones_actividad WHERE id=?", (self.s1,)).fetchone()["caso_id"]
        with A.DBConn() as c:
            account_auth.provision(c, "d@x.edu", "docente", account_auth.password_hash("x"))
            otro = int(c.execute("SELECT id FROM auth_accounts WHERE email='d@x.edu'").fetchone()["id"])
        ajeno = db.guardar_caso(None, "Caso ajeno de A", "Eje", "D", "C", "G", "P", "R")
        db.crear_sesion("Actividad ajena", caso_id=ajeno, activar=False, responsable_id=otro)
        propia = db.crear_sesion("Actividad propia de B", caso_id=compartido, activar=False, responsable_id=self.cuentas["b@x.edu"])
        b = self.cliente("b@x.edu")
        self.assertEqual(b.post("/api/docente/actividad_actual", json={"session_id": propia}).status_code, 200)
        pagina = b.get("/docente").get_data(as_text=True)
        self.assertNotIn("Caso ajeno de A", pagina)
        self.assertNotIn("Usar en esta actividad</button>", pagina)
        self.assertIn("Duplicar para editar mi versión", pagina)  # el caso lo comparte con actividades de A
        # Lo compartido o ajeno no se edita, no se archiva ni se duplica desde afuera.
        formulario = {"titulo": "Cambiado por B", "eje": "", "descripcion": "", "consigna": "", "preguntas_guia": "", "prompt_ia": "", "rubrica": ""}
        self.assertEqual(b.post("/docente/casos/guardar", data=dict(formulario, caso_id=str(compartido))).status_code, 403)
        self.assertEqual(b.post("/docente/casos/archivar", data={"caso_id": str(compartido)}).status_code, 403)
        self.assertEqual(b.post("/docente/casos/duplicar", data={"caso_id": str(ajeno)}).status_code, 403)
        self.assertNotEqual(db.get_caso(compartido)["titulo"], "Cambiado por B")
        self.assertEqual(db.get_caso(compartido)["activo"], 1)
        # Duplicar deja la copia como caso de su actividad, y esa copia sí la puede editar.
        self.assertEqual(b.post("/docente/casos/duplicar", data={"caso_id": str(compartido)}).status_code, 302)
        with A.DBConn() as c:
            copia = c.execute("SELECT caso_id FROM sesiones_actividad WHERE id=?", (propia,)).fetchone()["caso_id"]
            self.assertEqual(c.execute("SELECT caso_id FROM sesiones_actividad WHERE id=?", (self.s1,)).fetchone()["caso_id"], compartido)
        self.assertNotEqual(copia, compartido)
        self.assertIn("Guardar Caso", b.get("/docente").get_data(as_text=True))
        self.assertEqual(b.post("/docente/casos/guardar", data=dict(formulario, caso_id=str(copia), titulo="Mi versión de B")).status_code, 302)
        self.assertEqual(db.get_caso(copia)["titulo"], "Mi versión de B")
        # Con estudiantes inscriptos, la actividad no cambia de caso.
        with A.DBConn() as c:
            c.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", ("alguien@x.edu", propia, copia))
        self.assertEqual(b.post("/docente/casos/duplicar", data={"caso_id": str(copia)}).status_code, 403)
        # La administración conserva el catálogo completo y los controles globales.
        admin = self.cliente("admin@x.edu").get("/docente").get_data(as_text=True)
        self.assertIn("Usar en esta actividad</button>", admin)
        self.assertIn("Caso ajeno de A", admin)

    def _caso_de(self, sid):
        with A.DBConn() as c:
            return c.execute("SELECT caso_id FROM sesiones_actividad WHERE id=?", (sid,)).fetchone()["caso_id"]

    def test_los_casos_solo_cambian_en_la_actividad_abierta_y_sin_estudiantes(self):
        original = db.guardar_caso(None, "Caso global", "Eje", "D", "C", "G", "P", "R")
        mundial = db.crear_sesion("Global con estudiantes", caso_id=original, activar=True)
        abierta = db.crear_sesion("Abierta sin estudiantes", caso_id=original, activar=False)
        with A.DBConn() as c:
            c.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", ("inscripta@x.edu", mundial, original))
        admin = self.cliente("admin@x.edu")
        self.assertEqual(admin.post("/api/docente/actividad_actual", json={"session_id": abierta}).status_code, 200)
        # Duplicar cambia solo la actividad abierta.
        self.assertEqual(admin.post("/docente/casos/duplicar", data={"caso_id": str(original)}).status_code, 302)
        copia = self._caso_de(abierta)
        self.assertNotEqual(copia, original)
        self.assertEqual(self._caso_de(mundial), original)
        self.assertEqual(db.get_sesion_activa_id(), mundial)
        # Guardar con la casilla y «usar en esta actividad» tampoco tocan la global.
        formulario = {"titulo": "Editado", "eje": "", "descripcion": "", "consigna": "", "preguntas_guia": "", "prompt_ia": "", "rubrica": "", "activar_caso": "1"}
        admin.post("/docente/casos/guardar", data=dict(formulario, caso_id=str(copia)))
        admin.post("/docente/casos/activar", data={"caso_id": str(copia)})
        self.assertEqual((self._caso_de(abierta), self._caso_de(mundial)), (copia, original))
        # Con estudiantes inscriptos la actividad conserva su caso y se avisa.
        admin.post("/api/docente/actividad_actual", json={"session_id": mundial})
        for ruta, datos, aviso in (("/docente/casos/duplicar", {"caso_id": str(original)}, "copia_en_banco"),
                                   ("/docente/casos/activar", {"caso_id": str(copia)}, "caso_no_aplicado"),
                                   ("/docente/casos/guardar", dict(formulario, caso_id=str(copia)), "caso_no_aplicado")):
            r = admin.post(ruta, data=datos)
            self.assertIn("aviso=" + aviso, r.headers["Location"], ruta)
            self.assertEqual(self._caso_de(mundial), original, ruta)
        self.assertIn("no cambió de caso", admin.get("/docente?tab=admin&aviso=caso_no_aplicado").get_data(as_text=True))

    def test_supervisar_abre_la_actividad_sin_cambiar_la_global(self):
        caso = db.guardar_caso(None, "Caso supervisado", "Eje", "D", "C", "G", "P", "R")
        mundial = db.crear_sesion("Global", caso_id=caso, activar=True)
        otra = db.crear_sesion("A supervisar", caso_id=caso, activar=False)
        admin = self.cliente("admin@x.edu")
        r = admin.post("/api/docente/trabajos_contactos/activar", json={"session_id": otra})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["activa"]["id"], otra)
        self.assertEqual(db.get_sesion_activa_id(), mundial)
        with admin.session_transaction() as s:
            self.assertEqual(s["actividad_docente"], otra)

    def test_lti_con_la_base_real(self):
        # Pedido (17/10/2026): ingreso desde Moodle con LTI 1.3; las piezas que tocan cuentas y actividades.
        import lti
        from werkzeug.security import check_password_hash
        lti.ensure_schema(A.DBConn)
        email = "lti.alumna@ejemplo.edu"
        cuenta = A._lti_crear_alumno(email)
        self.assertEqual((cuenta["role"], cuenta["must_change"]), ("alumno", 0))
        caso = A._lti_asignar_alumno(email, self.s1)
        self.assertTrue(caso)
        self.assertEqual(A._lti_asignar_alumno(email, self.s1), caso)  # no duplica
        A._lti_asignar_alumno(email, self.s2)  # otro curso: suma la actividad sin perder la anterior
        self.assertEqual({int(t["session_id"]) for t in A.trabajos_disponibles_alumno(email)}, {self.s1, self.s2})
        self.assertTrue(A._lti_docente_puede(self.cuentas["a@x.edu"], self.s1))
        self.assertFalse(A._lti_docente_puede(self.cuentas["a@x.edu"], self.s2))
        # Una cuenta que nunca se activó deja de aceptar la clave inicial compartida.
        with A.DBConn() as c:
            account_auth.provision(c, "sin.activar@ejemplo.edu", "alumno", account_auth.password_hash("compartida"))
        self.assertEqual(A._lti_cuenta("sin.activar@ejemplo.edu", "alumno")["must_change"], 0)
        with A.DBConn() as c:
            fila = c.execute("SELECT password_hash FROM auth_accounts WHERE email='sin.activar@ejemplo.edu'").fetchone()
        self.assertFalse(check_password_hash(fila["password_hash"], "compartida"))
        self.assertFalse(A._lti_privacidad_leida(email, "alumno"))
        # Rutas públicas: sin plataforma registrada ni clave, no hacen nada.
        http = same_origin_client(A.app)
        self.assertEqual(http.post("/lti/login", data={"iss": "https://no.registrada", "login_hint": "x"}).status_code, 400)
        self.assertEqual(http.post("/lti/launch", data={"state": "x", "id_token": "y"}).status_code, 400)
        self.assertIn(http.get("/lti/jwks").status_code, (200, 503))

    def test_vista_basica_y_avanzada_del_panel(self):
        # Pedido (16/10/2026): el panel resultaba complejo; cada docente elige vista básica o avanzada.
        b = self.cliente("b@x.edu")
        pagina = b.get("/docente").get_data(as_text=True)
        self.assertIn('class="ux-aula-v2 vista-basica"', pagina)            # sin elegir: básica para docentes
        self.assertIn('data-abrir="1"', pagina)                              # y se le explica la diferencia
        self.assertIn('class="box solo-avanzado" id="validacion-autonoma"', pagina)
        self.assertEqual(b.post("/api/docente/vista", json={"vista": "experta"}).status_code, 400)
        self.assertEqual(b.post("/api/docente/vista", json={"vista": "avanzada"}).status_code, 200)
        pagina = b.get("/docente").get_data(as_text=True)
        self.assertIn('class="ux-aula-v2 vista-avanzada"', pagina)
        self.assertIn('data-abrir="0"', pagina)                              # ya eligió: no se vuelve a abrir
        self.assertEqual(b.post("/api/docente/vista", json={"vista": "basica"}).status_code, 200)
        self.assertIn("vista-basica", b.get("/docente").get_data(as_text=True))
        # La elección es de cada docente; la administración arranca en la avanzada.
        admin = self.cliente("admin@x.edu").get("/docente").get_data(as_text=True)
        self.assertIn('class="ux-aula-v2 vista-avanzada"', admin)
        # Sin sesión docente no se guarda nada.
        self.assertIn(same_origin_client(A.app).post("/api/docente/vista", json={"vista": "basica"}).status_code, (302, 401, 403))

    def test_global_y_casos_solo_administrador(self):
        a = self.cliente("a@x.edu")
        self.assertEqual(a.post("/docente/modo_caso", data={"modo_caso_activo": "1"}).status_code, 403)
        self.assertEqual(a.post("/docente", data={"prompt_marco": "x"}).status_code, 403)
        admin = self.cliente("admin@x.edu")
        self.assertNotEqual(admin.post("/docente/modo_caso", data={"modo_caso_activo": "1"}).status_code, 403)

    def test_crear_actividad_deja_responsable(self):
        db.activar_sesion(self.s1)
        b = self.cliente("b@x.edu")
        r = b.post("/docente/sesiones/crear", data={"titulo": "Nueva de B", "caso_id": "2"})
        self.assertIn(r.status_code, (302, 200))
        with A.DBConn() as c:
            nueva = c.execute("SELECT id FROM sesiones_actividad WHERE titulo='Nueva de B'").fetchone()["id"]
            self.assertEqual(permisos.permiso_en(c, self.cuentas["b@x.edu"], nueva), "responsable")
            self.assertFalse(permisos.docente_puede(c, self.cuentas["a@x.edu"], nueva, "ver"))
        # Hallazgo del 06/11/2026: la actividad nueva de un docente pasaba a ser la activa de todas las personas.
        self.assertEqual(db.get_sesion_activa_id(), self.s1)
        # Con un caso que no usa en ninguna de sus actividades, no.
        ajeno = db.guardar_caso(None, "Caso de otra persona", "Eje", "Descripción", "Consigna", "Guía", "Prompt", "Rúbrica")
        self.assertEqual(b.post("/docente/sesiones/crear", data={"titulo": "Con caso ajeno", "caso_id": str(ajeno)}).status_code, 403)
        with A.DBConn() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM sesiones_actividad WHERE titulo='Con caso ajeno'").fetchone())
        # La administración la crea y la activa, como hasta ahora.
        admin = self.cliente("admin@x.edu")
        self.assertIn(admin.post("/docente/sesiones/crear", data={"titulo": "Nueva de admin", "caso_id": "2"}).status_code, (302, 200))
        with A.DBConn() as c:
            de_admin = c.execute("SELECT id FROM sesiones_actividad WHERE titulo='Nueva de admin'").fetchone()["id"]
        self.assertEqual(db.get_sesion_activa_id(), de_admin)
        db.activar_sesion(self.s1)

    def test_panel_de_docentes_de_la_actividad(self):
        a, c = self.cliente("a@x.edu"), self.cliente("c@x.edu")
        datos = a.get(f"/api/docente/actividad_docentes?session_id={self.s1}").get_json()
        self.assertTrue(datos["puede_administrar"])
        self.assertEqual({d["permiso"] for d in datos["docentes"]}, {"responsable", "codocente"})
        self.assertFalse(c.get(f"/api/docente/actividad_docentes?session_id={self.s1}").get_json()["puede_administrar"])
        # El codocente no gestiona asignaciones; el responsable sí, y solo con cuentas docentes existentes.
        self.assertEqual(c.post("/api/docente/actividad_docentes", json={"accion": "agregar", "correo": "b@x.edu", "session_id": self.s1}).status_code, 403)
        self.assertEqual(a.post("/api/docente/actividad_docentes", json={"accion": "agregar", "correo": "nadie@x.edu", "session_id": self.s1}).status_code, 400)
        self.assertEqual(a.post("/api/docente/actividad_docentes", data={"accion": "agregar", "correo": "b@x.edu", "session_id": self.s1}).status_code, 400)
        r = a.post("/api/docente/actividad_docentes", json={"accion": "agregar", "correo": "B@X.EDU", "session_id": self.s1})
        self.assertEqual(r.status_code, 200)
        with A.DBConn() as conn:
            self.assertEqual(permisos.permiso_en(conn, self.cuentas["b@x.edu"], self.s1), "codocente")
        # No se quita al responsable desde el panel; sí a un codocente.
        self.assertEqual(a.post("/api/docente/actividad_docentes", json={"accion": "quitar", "docente_id": self.cuentas["a@x.edu"], "session_id": self.s1}).status_code, 400)
        self.assertEqual(a.post("/api/docente/actividad_docentes", json={"accion": "quitar", "docente_id": self.cuentas["b@x.edu"], "session_id": self.s1}).status_code, 200)
        with A.DBConn() as conn:
            self.assertIsNone(permisos.permiso_en(conn, self.cuentas["b@x.edu"], self.s1))
        self.assertEqual(a.post("/api/docente/actividad_docentes", json={"accion": "agregar", "correo": "c@x.edu", "session_id": self.s2}).status_code, 403)

    def test_salas_por_actividad(self):
        with patch.object(A.socketio, "emit") as emit:
            A._emit_docentes("notificacion_docente", {"html": "x", "session_id": self.s1})
            salas = {kw.get("room") for _, kw in emit.call_args_list}
        self.assertEqual(salas, {f"docentes:{self.s1}", "docentes:admin"})
        with A.app.test_request_context("/"):
            from flask import session as s
            with A.DBConn() as c:
                cuenta = dict(c.execute("SELECT * FROM auth_accounts WHERE email='a@x.edu'").fetchone())
                account_auth._issue(c, cuenta)
            with patch.object(A, "join_room") as join:
                A.handle_connect()
            self.assertEqual({call.args[0] for call in join.call_args_list}, {f"docentes:{self.s1}"})
            with A.DBConn() as c:
                cuenta = dict(c.execute("SELECT * FROM auth_accounts WHERE email='admin@x.edu'").fetchone())
                account_auth._issue(c, cuenta)
            with patch.object(A, "join_room") as join:
                A.handle_connect()
            self.assertEqual({call.args[0] for call in join.call_args_list}, {"docentes:admin"})


if __name__ == "__main__":
    unittest.main()
