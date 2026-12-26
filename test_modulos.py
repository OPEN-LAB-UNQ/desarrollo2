"""Módulos de la instalación: estado de fábrica, quién puede cambiarlos, efecto inmediato, constancia y aviso."""
import os
from testing_utils import same_origin_client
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
import analisis_estudiante  # noqa: E402
import db  # noqa: E402
import docente_como_ia  # noqa: E402
import modulos  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402

LLAVES = ("EDICION", "ANALISIS_POR_ESTUDIANTE", "ANALISIS_ENTREGA_IA", "DOCENTE_COMO_IA", "DEBATE_GRUPAL_IA",
          "COEVALUACION_IA", "VOZ_ACTIVA")


class ModulosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        account_auth.ensure_schema(A.DBConn)
        permisos.ensure_schema(A.DBConn)
        privacy.ensure_schema(A.DBConn)
        docente_como_ia.ensure_schema(A.DBConn)
        with A.DBConn() as c:
            for email, rol in (("admin@x.edu", "docente"), ("docente@x.edu", "docente"), ("alumno@x.edu", "alumno")):
                account_auth.provision(c, email, rol, account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")
            ids = {r["email"]: int(r["id"]) for r in c.execute("SELECT id, email FROM auth_accounts").fetchall()}
            permisos.alta_administrador(c, ids["admin@x.edu"], "test")

    def setUp(self):
        modulos.configurar(A.DBConn)
        entorno = patch.dict(os.environ)
        entorno.start()
        self.addCleanup(entorno.stop)
        for llave in LLAVES:
            os.environ.pop(llave, None)
        with A.DBConn() as c:
            c.execute("DELETE FROM modulos_instalacion")
            c.execute("DELETE FROM modulos_historial")

    def tearDown(self):
        # Ninguna decisión de estas pruebas puede quedar para las siguientes.
        modulos.configurar(A.DBConn)
        with A.DBConn() as c:
            c.execute("DELETE FROM modulos_instalacion")
            c.execute("DELETE FROM modulos_historial")

    def cliente(self, email):
        cliente = same_origin_client(A.app)
        with A.app.test_request_context("/"):
            with A.DBConn() as c:
                cuenta = dict(c.execute("SELECT * FROM auth_accounts WHERE email=?", (email,)).fetchone())
                account_auth._issue(c, cuenta)
            from flask import session as s
            datos = {"username": s["username"], "rol": s["rol"], "auth_token": s["auth_token"],
                     "privacy_version": privacy.version_actual()}
        with cliente.session_transaction() as s:
            s.update(datos)
        return cliente

    def guardar(self, cliente, clave, activo, confirmo=None):
        return cliente.post(f"/api/admin/modulos/{clave}", json={"activo": activo, "confirmo": confirmo})

    def test_estado_de_fabrica_en_cada_edicion(self):
        self.assertEqual(modulos.estados(), {"analisis_estudiante": False, "analisis_entrega": False, "docente_como_ia": True,
                                             "debate_grupal_ia": True, "coevaluacion_ia": True, "voz": False})
        os.environ.update(ANALISIS_POR_ESTUDIANTE="1", VOZ_ACTIVA="1")
        self.assertTrue(modulos.activo("analisis_estudiante"))
        self.assertTrue(modulos.activo("voz"))
        os.environ["EDICION"] = "formativa"
        os.environ.pop("ANALISIS_POR_ESTUDIANTE")
        self.assertFalse(modulos.activo("analisis_entrega"))
        self.assertFalse(modulos.activo("analisis_estudiante"))
        self.assertFalse(modulos.activo("voz"))
        os.environ["ANALISIS_ENTREGA_IA"] = "1"
        self.assertTrue(modulos.activo("analisis_entrega"))

    def test_solo_la_administracion_cambia(self):
        for email in ("docente@x.edu", "alumno@x.edu"):
            self.assertEqual(self.guardar(self.cliente(email), "debate_grupal_ia", False).status_code, 403, email)
        self.assertIn(self.guardar(A.app.test_client(), "debate_grupal_ia", False).status_code, (401, 403))
        self.assertTrue(modulos.activo("debate_grupal_ia"))
        vista = self.cliente("docente@x.edu").get("/api/docente/modulos").get_json()
        self.assertFalse(vista["puede_editar"])
        self.assertEqual(len(vista["modulos"]), 6)
        self.assertTrue(self.cliente("admin@x.edu").get("/api/docente/modulos").get_json()["puede_editar"])
        self.assertEqual(self.cliente("alumno@x.edu").get("/api/docente/modulos").status_code, 403)

    def test_alto_riesgo_pide_confirmacion_y_deja_constancia(self):
        admin = self.cliente("admin@x.edu")
        for confirmo in (None, False, "si", 1):
            self.assertEqual(self.guardar(admin, "analisis_estudiante", True, confirmo).status_code, 409, confirmo)
        self.assertFalse(analisis_estudiante.activo())
        self.assertTrue(analisis_estudiante.bloqueada("/api/docente/sugerir_devolucion/x"))
        r = self.guardar(admin, "analisis_estudiante", True, True)
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertTrue(analisis_estudiante.activo())
        self.assertFalse(analisis_estudiante.bloqueada("/api/docente/sugerir_devolucion/x"))
        admin = self.cliente("admin@x.edu")
        self.assertEqual(self.guardar(admin, "analisis_estudiante", True, True).status_code, 200)
        self.assertEqual(self.guardar(admin, "analisis_estudiante", False).status_code, 200)
        with A.DBConn() as c:
            filas = [(f["activo"], f["confirmado"], f["usuario"]) for f in
                     c.execute("SELECT * FROM modulos_historial ORDER BY id").fetchall()]
        self.assertEqual(filas, [(1, 1, "admin@x.edu"), (0, 0, "admin@x.edu")])

    def test_pedidos_invalidos(self):
        admin = self.cliente("admin@x.edu")
        self.assertEqual(self.guardar(admin, "otro", True).status_code, 404)
        self.assertEqual(self.guardar(admin, "voz", "si").status_code, 400)
        self.assertEqual(admin.post("/api/admin/modulos/voz", data="activo=1").status_code, 400)
        os.environ["EDICION"] = "formativa"
        self.assertEqual(self.guardar(admin, "voz", True).status_code, 409)

    def test_apagar_corta_la_funcion_sin_reiniciar(self):
        admin = self.cliente("admin@x.edu")
        self.assertEqual(self.guardar(admin, "debate_grupal_ia", False).status_code, 200)
        admin = self.cliente("admin@x.edu")
        r = admin.get("/api/docente/analizar_grupal")
        self.assertEqual(r.status_code, 403)
        self.assertTrue(r.get_json()["desactivado_por_instalacion"])
        self.assertEqual(self.guardar(admin, "coevaluacion_ia", False).status_code, 200)
        with patch.object(A, "completar_ia", side_effect=AssertionError("no debía llamar a la IA")):
            r = self.cliente("alumno@x.edu").post("/api/alumno/validar_feedback", json={"feedback": "una devolución"})
        self.assertEqual((r.status_code, r.get_json()), (200, {"observacion": "", "aviso": ""}))

    def test_docente_como_ia_conserva_lo_de_cada_actividad(self):
        docente_como_ia.guardar_config(A.DBConn, 7, "docente", activo=True)
        self.assertTrue(docente_como_ia.config(A.DBConn, 7)["activo"])
        modulos.guardar(A.DBConn, "docente_como_ia", False, "admin", None, db.ahora)
        self.assertFalse(docente_como_ia.config(A.DBConn, 7)["activo"])
        self.assertEqual(docente_como_ia.guardar_config(A.DBConn, 7, "docente", revelado=True),
                         {"activo": False, "revelado": True})
        modulos.guardar(A.DBConn, "docente_como_ia", True, "admin", None, db.ahora)
        self.assertEqual(docente_como_ia.config(A.DBConn, 7), {"activo": True, "revelado": True})

    def test_el_aviso_cambia_y_vuelve_a_pedir_lectura(self):
        base = privacy.version_actual()
        self.assertEqual(base, privacy.NOTICE_VERSION)
        self.assertNotIn("modulos-instalacion", A.app.test_client().get("/privacidad").get_data(as_text=True))
        alumno = self.cliente("alumno@x.edu")
        self.assertEqual(self.guardar(self.cliente("admin@x.edu"), "analisis_estudiante", True, True).status_code, 200)
        nueva = privacy.version_actual()
        self.assertEqual(nueva, base + "+m.analisis_estudiante=1")
        pagina = A.app.test_client().get("/privacidad").get_data(as_text=True)
        for presente in ('id="modulos-instalacion"', "Análisis por estudiante: encendido", "alto riesgo", nueva):
            self.assertIn(presente, pagina)
        with A.DBConn() as c:
            guardado = c.execute("SELECT template_snapshot FROM privacy_notices WHERE version=?", (nueva,)).fetchone()
        self.assertIn("Análisis por estudiante: encendido", guardado["template_snapshot"])
        with alumno.session_transaction() as s:
            self.assertNotEqual(s["privacy_version"], nueva)
        privacy.ensure_schema(A.DBConn)
        self.assertEqual(self.guardar(self.cliente("admin@x.edu"), "analisis_estudiante", False).status_code, 200)
        self.assertEqual(privacy.version_actual(), base)

    def test_si_no_se_puede_leer_la_decision_queda_apagado(self):
        def roto():
            raise RuntimeError("sin base")

        with patch.object(modulos, "_db", roto), self.assertLogs("modulos", level="ERROR"):
            self.assertFalse(modulos.activo("analisis_entrega"))

    def test_el_panel_tiene_el_apartado(self):
        html = self.cliente("admin@x.edu").get("/docente").get_data(as_text=True)
        for presente in ("Módulos de la instalación", 'id="modulos-lista"', "js/modulos.js"):
            self.assertIn(presente, html)


if __name__ == "__main__":
    unittest.main()
