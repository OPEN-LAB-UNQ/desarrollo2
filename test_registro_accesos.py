"""Registro de accesos a recorridos, y destino de la IA en el aviso."""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import test_modulos as M
import db
import privacy
import registro_accesos

A = M.A


class RegistroAccesosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        M.ModulosTests.setUpClass.__func__(M.ModulosTests)
        registro_accesos.ensure_schema(A.DBConn)
        with A.DBConn() as c:
            caso = c.execute("SELECT id FROM casos ORDER BY id LIMIT 1").fetchone()["id"]
        cls.sid = db.crear_sesion("Actividad registro", caso_id=caso, activar=False)

    def setUp(self):
        with A.DBConn() as c:
            c.execute("DELETE FROM accesos_dialogos")

    def filas(self):
        with A.DBConn() as c:
            return [dict(f) for f in c.execute("SELECT * FROM accesos_dialogos").fetchall()]

    def test_la_consulta_del_docente_queda_registrada_una_vez(self):
        admin = M.ModulosTests.cliente(self, "admin@x.edu")
        for _ in range(3):
            self.assertEqual(admin.get(f"/api/docente/historial/alumno@x.edu?session_id={self.sid}").status_code, 200)
        filas = self.filas()
        self.assertEqual(len(filas), 1)
        self.assertEqual((filas[0]["usuario"], filas[0]["alumno_id"], filas[0]["via"]),
                         ("admin@x.edu", "alumno@x.edu", registro_accesos.PANEL))
        self.assertEqual(filas[0]["session_id"], self.sid)

    def test_un_pedido_rechazado_no_se_registra(self):
        alumno = M.ModulosTests.cliente(self, "alumno@x.edu")
        self.assertEqual(alumno.get(f"/api/docente/historial/alumno@x.edu?session_id={self.sid}").status_code, 403)
        self.assertEqual(self.filas(), [])

    def test_pasada_la_ventana_se_vuelve_a_anotar(self):
        antes = datetime.now(timezone.utc) - timedelta(minutes=11)
        registro_accesos.anotar(A.DBConn, "d@x.edu", "a@x.edu", 1, registro_accesos.PANEL, ahora=antes)
        registro_accesos.anotar(A.DBConn, "d@x.edu", "a@x.edu", 1, registro_accesos.PANEL)
        self.assertEqual(len(self.filas()), 2)

    def test_descarga_solo_para_la_administracion(self):
        registro_accesos.anotar(A.DBConn, "d@x.edu", "=a@x.edu", 1, registro_accesos.PANEL)
        r = M.ModulosTests.cliente(self, "admin@x.edu").post("/docente/registro_accesos", data={"email": ""})
        self.assertEqual(r.status_code, 200)
        self.assertIn("'=a@x.edu", r.get_data(as_text=True))
        r = M.ModulosTests.cliente(self, "docente@x.edu").post("/docente/registro_accesos", data={"email": ""})
        self.assertEqual(r.status_code, 403)

    def test_todas_las_vistas_de_la_lista_existen(self):
        nombres = {e.split(".")[-1] for e in A.app.view_functions}
        self.assertEqual(set(registro_accesos.VISTAS) - nombres, set())


class DestinoIATests(unittest.TestCase):
    def aviso(self, destino):
        with patch.dict(os.environ, {"OPENAI_BASE_URL": destino}):
            return A.app.test_client().get("/privacidad").get_data(as_text=True)

    def test_muestra_el_servidor_propio(self):
        self.assertIn("ia.universidad.edu", self.aviso("https://ia.universidad.edu/v1"))

    def test_el_servicio_general_de_openai_no_se_anuncia(self):
        self.assertNotIn("Dónde se procesa la IA", self.aviso("https://api.openai.com/v1"))


if __name__ == "__main__":
    unittest.main()
