"""El rol sale de la cuenta: un correo tiene un solo rol y las pantallas de ingreso no lo preguntan."""
from testing_utils import same_origin_client
import os
import tempfile
import time
import unittest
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
import account_auth  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)

ROOT = Path(__file__).resolve().parent


class RolPorCuentaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        account_auth.ensure_schema(A.DBConn)

    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def _cuenta(self, email, rol, habilitada=1):
        with A.DBConn() as c:
            account_auth.provision(c, email, rol, account_auth.password_hash("clave-de-prueba-larga"))
            c.execute("UPDATE auth_accounts SET enabled=? WHERE email=? AND role=?", (habilitada, email, rol))

    def test_el_rol_sale_de_la_cuenta(self):
        self._cuenta("profe@ejemplo.edu", "docente")
        self._cuenta("alumna@ejemplo.edu", "alumno")
        with A.app.test_request_context("/"):
            self.assertEqual(account_auth.role_for("profe@ejemplo.edu"), "docente")
            self.assertEqual(account_auth.role_for("ALUMNA@ejemplo.edu"), "alumno")
            self.assertEqual(account_auth.role_for("nadie@ejemplo.edu"), "alumno")
            self.assertEqual(account_auth.role_for(""), "alumno")

    def test_con_dos_cuentas_prima_la_docente_aunque_este_de_baja(self):
        self._cuenta("doble@ejemplo.edu", "alumno")
        self._cuenta("doble@ejemplo.edu", "docente")
        self._cuenta("baja@ejemplo.edu", "docente", habilitada=0)
        self._cuenta("baja@ejemplo.edu", "alumno")
        with A.app.test_request_context("/"):
            self.assertEqual(account_auth.role_for("doble@ejemplo.edu"), "docente")
            # Un docente dado de baja sigue siendo docente (y no entra): no se lo convierte en estudiante.
            self.assertEqual(account_auth.role_for("baja@ejemplo.edu"), "docente")

    def test_las_pantallas_no_preguntan_el_rol_ni_el_codigo(self):
        login = (ROOT / "templates" / "login.html").read_text(encoding="utf-8")
        enlace = (ROOT / "templates" / "email_access.html").read_text(encoding="utf-8")
        self.assertNotIn('name="rol"', login)
        self.assertNotIn('name="rol"', enlace)
        self.assertNotIn('id="codigo-acceso"', login)
        # El código de la invitación sigue viajando oculto desde /unirse.
        self.assertIn('<input type="hidden" name="codigo_acceso" value="{{ codigo_value or \'\' }}">', login)

    def test_la_pantalla_de_ingreso_se_muestra(self):
        r = same_origin_client(A.app).get("/latam")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertNotIn("<select", html)


if __name__ == "__main__":
    unittest.main()
