"""Ida y vuelta del trabajo sin conexión, sin IA ni red."""
import io
import json
import os
import re
import tempfile
import unittest
import uuid

os.environ.setdefault("DESARROLLO2_TESTING", "1")
os.environ.setdefault("DESARROLLO2_SQLITE_PATH", os.path.join(tempfile.mkdtemp(prefix="d2sc_"), "p.db"))
os.environ.setdefault("FLASK_SECRET_KEY", "prueba")

import app as A  # noqa: E402
import db  # noqa: E402
import sin_conexion as S  # noqa: E402
from testing_utils import same_origin_client  # noqa: E402

INICIAL = "Creo que el problema es que no hay reglas para usar la IA con datos de clientes."
ENTREGA = "Diagnóstico: se usa IA sin reglas. Propongo dos reglas y medir los errores antes y después."


class SinConexion(unittest.TestCase):
    def setUp(self):
        db.init_db()
        self.viejos = (A.rol_requerido, A.exigir_actividad, A.account_auth.current_account, os.environ.get("SIN_CONEXION"))
        titulo = "Caso " + uuid.uuid4().hex[:8]
        db.guardar_caso(None, titulo, "tema", "Descripción </script> con <b>marcas</b>.", "Consigna", "", "SECRETO PARA LA IA", "Criterios")
        with A.DBConn() as c:
            self.caso = c.execute("SELECT id FROM casos WHERE titulo=?", (titulo,)).fetchone()["id"]
        db.crear_sesion(titulo, self.caso, "", False)
        with A.DBConn() as c:
            self.sid = c.execute("SELECT id FROM sesiones_actividad WHERE titulo=?", (titulo,)).fetchone()["id"]
            self.alumno = uuid.uuid4().hex[:8] + "@ejemplo.invalid"
            c.execute("INSERT INTO estado_alumnos (alumno_id,caso_id,session_id,congelado) VALUES (?,?,?,0)", (self.alumno, self.caso, self.sid))
        # Se reemplazan solo la sesión y el permiso: las rutas, la base y la protección CSRF son las reales.
        os.environ["SIN_CONEXION"] = "1"
        self.deps = {"rol": True}
        cuenta = {"email": "docente@ejemplo.invalid", "must_change": 0, "role": "docente", "id": 1}
        A.account_auth.current_account = lambda ready=False: cuenta
        self.cliente = same_origin_client(A.app)
        with self.cliente.session_transaction() as s:
            s.update(username=cuenta["email"], rol="docente", auth_token="x", _csrf="t")
        self.permiso = True
        self.parches = []
        for nombre, valor in (("rol_requerido", lambda rol: True), ("exigir_actividad", self._exigir)):
            vista = A.app.view_functions["sin_conexion_panel"]
            celdas = dict(zip(vista.__code__.co_freevars, vista.__closure__))
            deps = dict(zip(celdas["actividad"].cell_contents.__code__.co_freevars,
                            celdas["actividad"].cell_contents.__closure__))["d"].cell_contents
            self.parches.append((deps, nombre, deps[nombre]))
            deps[nombre] = valor

    def _exigir(self, accion, alumno_id=None, session_id=None):
        if not self.permiso:
            raise A._SinPermiso()
        return self.caso, int(session_id)

    def tearDown(self):
        for deps, nombre, valor in self.parches:
            deps[nombre] = valor
        A.account_auth.current_account = self.viejos[2]
        if self.viejos[3] is None:
            os.environ.pop("SIN_CONEXION", None)
        else:
            os.environ["SIN_CONEXION"] = self.viejos[3]

    def paquete(self):
        r = self.cliente.get(f"/docente/sin_conexion/actividad.html?session_id={self.sid}")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        return html, json.loads(re.search(r'id="actividad">(.*?)</script>', html, re.S).group(1))

    def importar(self, datos, origen="http://localhost"):
        return self.cliente.post("/docente/sin_conexion/importar", content_type="multipart/form-data",
                                 headers={"Origin": origen}, data={"_csrf": "t", "session_id": str(self.sid),
                                       "archivo": (io.BytesIO(json.dumps(datos).encode()), "t.json")})

    def trabajo(self, **cambios):
        _, a = self.paquete()
        return {"formato": a["formato"], "version": 1, "sello": a["sello"], "correo": self.alumno.upper(),
                "inicial": INICIAL, "entrega": ENTREGA, "reflexion": "", "uuid": "u1", **cambios}

    def evidencias(self):
        return db.get_evidencias_aprendizaje(self.alumno, caso_id=self.caso, session_id=self.sid)

    def test_el_archivo_no_lleva_instrucciones_de_la_ia_ni_rompe_la_pagina(self):
        html, a = self.paquete()
        self.assertNotIn("SECRETO PARA LA IA", html)
        self.assertNotIn("<b>marcas</b>", html)
        self.assertEqual(a["descripcion"], "Descripción </script> con <b>marcas</b>.")
        self.assertNotIn("http://", html.replace("http-equiv", ""))

    def test_ida_y_vuelta_y_no_pisa_lo_guardado(self):
        self.assertEqual(self.importar(self.trabajo()).status_code, 200)
        self.assertEqual(self.evidencias()["produccion_inicial"], INICIAL)
        self.assertEqual(db.get_entrega_final(self.alumno, caso_id=self.caso, session_id=self.sid)["contenido_entrega"], ENTREGA)
        r = self.importar(self.trabajo(entrega="Otra entrega distinta", uuid="u2"))
        self.assertIn("se conservó lo que ya estaba", r.get_data(as_text=True))
        self.assertEqual(db.get_entrega_final(self.alumno, caso_id=self.caso, session_id=self.sid)["contenido_entrega"], ENTREGA)

    def test_el_boton_del_panel_sigue_a_la_llave(self):
        def marca():
            with A.app.test_request_context("/"):
                contexto = {}
                for funcion in A.app.template_context_processors[None]:
                    if funcion.__module__ == "sin_conexion":
                        contexto.update(funcion())
                return contexto["sin_conexion_activo"]
        self.assertTrue(marca())
        os.environ["SIN_CONEXION"] = ""
        self.assertFalse(marca())
        plantilla = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "docente.html"), encoding="utf-8").read()
        self.assertIn("{% if sin_conexion_activo and sesion_activa %}", plantilla)

    def test_texto_corto_no_guarda_nada_y_vacio_si_se_admite(self):
        for cambios in ({"inicial": "x" * 39}, {"reflexion": "x" * 39}):
            r = self.importar(self.trabajo(**cambios))
            self.assertEqual(r.status_code, 400, cambios)
            self.assertIn("No se importó nada", r.get_data(as_text=True))
        self.assertFalse(db.get_entrega_final(self.alumno, caso_id=self.caso, session_id=self.sid))
        self.assertEqual(self.importar(self.trabajo(inicial="", reflexion="x" * 40)).status_code, 200)
        self.assertEqual(self.evidencias()["reflexion_metacognitiva"], "x" * 40)

    def test_la_pagina_permite_no_guardar_y_borrar(self):
        html, a = self.paquete()
        self.assertEqual(a["minimo"], S.MINIMO)
        self.assertNotIn("__MINIMO__", html)
        for marca in ('id="compartido"', 'id="borrar"', "localStorage.removeItem", "Recuperar mi borrador",
                      "Comenzar sin recuperar el borrador anterior"):
            self.assertIn(marca, html)

    def test_rechazos(self):
        for cambios, frase in (({"sello": "0" * 64}, "otra actividad"), ({"correo": "nadie@ejemplo.invalid"}, "no está en esta actividad"),
                               ({"formato": "otro"}, "no es un archivo"), ({"entrega": "mi tarjeta 4111 1111 1111 1111"}, "datos sensibles")):
            r = self.importar(self.trabajo(**cambios))
            self.assertEqual(r.status_code, 400, cambios)
            self.assertIn(frase, r.get_data(as_text=True))
        self.assertEqual(self.evidencias()["produccion_inicial"], "")

    def test_sin_csrf_sin_permiso_o_apagado_no_pasa_nada(self):
        datos = self.trabajo()
        self.assertEqual(self.importar(datos, origen="https://otro.example").status_code, 403)
        self.permiso = False
        self.assertEqual(self.importar(datos).status_code, 403)
        self.permiso = True
        os.environ["SIN_CONEXION"] = ""
        self.assertEqual(self.importar(datos).status_code, 404)
        self.assertEqual(self.evidencias()["produccion_inicial"], "")


if __name__ == "__main__":
    unittest.main()
