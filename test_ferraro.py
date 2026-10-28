"""Distribuidora Galván: tres actores, cada uno con su dato oculto, y el rol de Dirección General."""
import os
import tempfile
import unittest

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

CASO = {"titulo": A.TITULO_FERRARO}


class FerraroTests(unittest.TestCase):
    def test_tres_actores(self):
        self.assertEqual([o["id"] for o in A.opciones_interlocutores_caso(CASO)], ["aldo", "lucia", "ruben"])

    def test_cada_actor_tiene_solo_su_dato_oculto(self):
        aldo = A.contexto_interlocutor_caso(CASO, "aldo")
        lucia = A.contexto_interlocutor_caso(CASO, "lucia")
        ruben = A.contexto_interlocutor_caso(CASO, "ruben")
        self.assertIn("$950 millones", aldo)
        self.assertNotIn("$950 millones", lucia + ruben)
        self.assertIn("software de logística", lucia)
        self.assertNotIn("software de logística", aldo + ruben)
        self.assertIn("30 % ya llega por WhatsApp", ruben)
        self.assertNotIn("30 % ya llega por WhatsApp", aldo + lucia)
        for texto in (aldo, lucia, ruben):
            self.assertIn("$120 millones", texto)  # datos comunes

    def test_el_estudiante_es_director_general(self):
        self.assertIn("Director/a General de Distribuidora Galván", A.contexto_interlocutor_caso(CASO, "ruben"))
        self.assertIn("Director/a General de TecnoSur", A.contexto_interlocutor_caso({"titulo": A.TITULO_TECNOSUR}, "finanzas"))
        self.assertIn("equipo fundador responsable de conducir Origen Cercano",
                      A.contexto_interlocutor_caso({"titulo": A.TITULO_ORIGEN_CERCANO_2}, "camila"))


if __name__ == "__main__":
    unittest.main()
