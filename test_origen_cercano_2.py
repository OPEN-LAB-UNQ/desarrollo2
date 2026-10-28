"""Origen Cercano, seis meses después: actores propios y fichas separadas por actor."""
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


class OrigenCercano2Tests(unittest.TestCase):
    def test_actores_del_caso(self):
        caso = {"titulo": A.TITULO_ORIGEN_CERCANO_2}
        ids = [o["id"] for o in A.opciones_interlocutores_caso(caso)]
        self.assertEqual(ids, ["camila", "lucia", "operaciones", "gerente_compras", "productores", "banco", "programa_municipal"])

    def test_cada_actor_recibe_solo_su_ficha(self):
        caso = {"titulo": A.TITULO_ORIGEN_CERCANO_2}
        gerente = A.contexto_interlocutor_caso(caso, "gerente_compras")
        self.assertIn("INTERLOCUTOR ACTUAL: GERENTE DE COMPRAS", gerente)
        self.assertIn("hasta $32.000", gerente)
        self.assertIn("Nunca digas esa cifra", gerente)
        self.assertNotIn("$700.000", gerente)  # dato de Operaciones
        operaciones = A.contexto_interlocutor_caso(caso, "operaciones")
        self.assertIn("$700.000", operaciones)
        self.assertNotIn("$32.000", operaciones)
        self.assertIn("450 cajas minoristas", operaciones)  # datos comunes para todos

    def test_los_otros_casos_no_cambian(self):
        self.assertEqual(len(A.opciones_interlocutores_caso({"titulo": A.TITULO_ORIGEN_CERCANO})), 12)
        self.assertEqual(A.ficha_interlocutor_caso({"titulo": A.TITULO_ORIGEN_CERCANO}, "finanzas"), "")
        self.assertIn("USD 15.000", A.ficha_interlocutor_caso({"titulo": A.TITULO_TECNOSUR}, "comite_ejecutivo"))
        self.assertIn("USD 15.000", A.ficha_interlocutor_caso({"titulo": A.TITULO_TECNOSUR}, "finanzas"))
        self.assertEqual(A.opciones_interlocutores_caso({"titulo": "Origen Cercano"}), [])


if __name__ == "__main__":
    unittest.main()
