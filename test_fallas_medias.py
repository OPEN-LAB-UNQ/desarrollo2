"""Fallas del recorrido del 29/11/2026: listados sin filtro por número de caso, archivo de casos en uso,
vaciado de la actividad según el permiso y panel docente en el celular. La app real sobre una base SQLite temporal."""
import re
from testing_utils import same_origin_client
import os
import tempfile
import unittest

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

ANA, BETO = "ana.medias@ejemplo.edu", "beto.medias@ejemplo.edu"
RESPONSABLE, CODOCENTE, OTRO, ADMIN = ("resp@medias.edu", "codo@medias.edu", "otro@medias.edu", "admin@medias.edu")
AVISO = "El caso no se archivó porque lo usa al menos una actividad."


class FallasMediasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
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
            for email in (RESPONSABLE, CODOCENTE, OTRO, ADMIN):
                account_auth.provision(c, email, "docente", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")
            cls.cuentas = {r["email"]: int(r["id"]) for r in c.execute("SELECT id, email FROM auth_accounts").fetchall()}
        # El caso 1 es el que trae una instalación nueva.
        cls.segundo = db.guardar_caso(None, "Segundo caso", "Eje", "Descripción", "Consigna", "Guía", "Prompt", "Rúbrica")
        cls.sin_actividad = db.guardar_caso(None, "Caso sin actividad", "Eje", "D", "C", "G", "P", "R")
        cls.s1 = db.crear_sesion("Actividad con el caso 1", caso_id=1, activar=True)
        cls.s2 = db.crear_sesion("Actividad con el segundo", caso_id=cls.segundo, activar=False)
        with A.DBConn() as c:
            permisos.asignar(c, cls.cuentas[RESPONSABLE], cls.s1, "responsable", "test")
            permisos.asignar(c, cls.cuentas[CODOCENTE], cls.s1, "codocente", "test")
            permisos.asignar(c, cls.cuentas[OTRO], cls.s2, "responsable", "test")
            permisos.alta_administrador(c, cls.cuentas[ADMIN], "test")
            # Ana revisa a Beto en la actividad 1; Beto además cursa la 2, con otro caso.
            for alumno, caso, sid in ((ANA, 1, cls.s1), (BETO, 1, cls.s1), (BETO, cls.segundo, cls.s2)):
                c.execute("INSERT INTO estado_alumnos (alumno_id, caso_id, session_id, congelado) VALUES (?,?,?,0)", (alumno, caso, sid))
            c.execute("UPDATE estado_alumnos SET evaluando_a=?, alias_asignado=? WHERE alumno_id=? AND session_id=?",
                      (BETO, "Caso de compañero/a", ANA, cls.s1))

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

    def activo(self, caso_id):
        return int(db.get_caso(caso_id)["activo"])

    def test_trabajos_muestra_cualquier_caso_y_solo_actividades(self):
        admin = self.cliente(ADMIN).get("/api/docente/trabajos_contactos").get_json()
        self.assertTrue({(1, self.s1), (self.segundo, self.s2)} <= {(t["caso_id"], t["session_id"]) for t in admin})
        self.assertTrue(all(t["session_id"] for t in admin), "no se listan casos sin actividad")
        self.assertNotIn(self.sin_actividad, {t["caso_id"] for t in admin})
        for email, esperada in ((RESPONSABLE, self.s1), (CODOCENTE, self.s1), (OTRO, self.s2)):
            trabajos = self.cliente(email).get("/api/docente/trabajos_contactos").get_json()
            self.assertEqual([t["session_id"] for t in trabajos], [esperada], email)

    def test_coevaluaciones_del_caso_1_con_destino_en_la_misma_actividad(self):
        for email in (ADMIN, RESPONSABLE, CODOCENTE):
            filas = self.cliente(email).get("/api/docente/coevaluaciones_asignadas").get_json()
            self.assertEqual(len(filas), 1, email)
            fila = filas[0]
            self.assertEqual((fila["evaluador"], fila["evaluando_a"]), (ANA, BETO))
            self.assertEqual((fila["caso_propio_id"], fila["session_propia_id"]), (1, self.s1))
            # El destino es el de esta actividad, nunca el de otra que cursa la misma persona.
            self.assertEqual((fila["caso_destino_id"], fila["session_destino_id"]), (1, self.s1))
            self.assertEqual(fila["caso_destino"], db.get_caso(1)["titulo"])
        self.assertEqual(self.cliente(OTRO).get("/api/docente/coevaluaciones_asignadas").get_json(), [])

    def test_no_se_archiva_un_caso_en_uso(self):
        admin = self.cliente(ADMIN)
        for caso in (1, self.segundo):
            r = admin.post("/docente/casos/archivar", data={"caso_id": str(caso)})
            self.assertEqual(r.status_code, 302)
            self.assertIn("aviso=caso_en_uso", r.headers["Location"])
            self.assertIn("tab=admin", r.headers["Location"])
            self.assertEqual(self.activo(caso), 1)
        self.assertIn(AVISO, admin.get("/docente?tab=admin&aviso=caso_en_uso").get_data(as_text=True))
        self.assertNotIn(AVISO, admin.get("/docente?tab=admin").get_data(as_text=True))

    def test_se_archiva_un_caso_sin_actividad(self):
        libre = db.guardar_caso(None, "Libre", "E", "D", "C", "G", "P", "R")
        r = self.cliente(ADMIN).post("/docente/casos/archivar", data={"caso_id": str(libre)})
        self.assertNotIn("aviso=", r.headers["Location"])
        self.assertEqual(self.activo(libre), 0)

    def test_vaciar_solo_se_ofrece_a_quien_puede(self):
        for email, puede in ((RESPONSABLE, True), (ADMIN, True), (CODOCENTE, False)):
            html = self.cliente(email).get("/docente").get_data(as_text=True)
            self.assertEqual('id="btn-borrar-seguro"' in html, puede, email)
            self.assertEqual("Zona peligrosa" in html, puede, email)
        r = self.cliente(CODOCENTE).post("/docente/borrar", json={"confirmacion": "BORRAR SESION", "session_id": self.s1})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.get_json()["error"], "No autorizado")

    def test_panel_docente_declara_el_ancho_del_dispositivo(self):
        html = self.cliente(ADMIN).get("/docente").get_data(as_text=True)
        self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1">', html)
        self.assertRegex(html, r"js/docente_core\.js\?v=[\w-]+")


class AjustesDelPanelTests(unittest.TestCase):
    """Archivar el caso elegido, notas internas fuera del boletín y borrado solo para quien administra."""

    def setUp(self):
        with open("templates/docente.html", encoding="utf-8") as archivo:
            self.plantilla = archivo.read()

    def test_archivar_toma_el_caso_elegido_y_lo_nombra(self):
        formulario = re.search(r"<form[^>]*docente_activar_caso.*?</form>", self.plantilla, re.S).group(0)
        for parte in ('name="caso_id"', "docente_archivar_caso", "selectedOptions[0]", "Archivar el elegido"):
            self.assertIn(parte, formulario)
        self.assertEqual(self.plantilla.count("docente_archivar_caso"), 1)

    def test_las_notas_internas_no_van_al_boletin(self):
        for campo in ("coeval-observaciones", "eval-observaciones"):
            self.assertRegex(self.plantilla, r'id="%s" data-fuera-del-boletin' % campo)
        self.assertEqual(self.plantilla.count("data-fuera-del-boletin>Notas internas"), 2)
        with open("static/js/docente_core.js", encoding="utf-8") as archivo:
            self.assertIn("querySelectorAll('[data-fuera-del-boletin]')", archivo.read())

    def test_el_juicio_y_las_observaciones_docentes_no_van_al_boletin(self):
        self.assertIn('data-seccion="juicio" data-fuera-del-boletin>', self.plantilla)
        for etiqueta in ('<label for="val-observaciones" data-fuera-del-boletin>', '<textarea id="val-observaciones" data-fuera-del-boletin '):
            self.assertIn(etiqueta, self.plantilla)

    def test_borrar_alumno_solo_para_quien_administra(self):
        self.assertRegex(self.plantilla, r'\{% if puede_vaciar %\}<button type="button" id="btn-borrar-alumno"')


if __name__ == "__main__":
    unittest.main()
