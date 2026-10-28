import ast
import unittest
from pathlib import Path

NOMBRES = {"INTERLOCUTORES_TECNOSUR", "INTERLOCUTORES_ORIGEN_CERCANO", "POSTURA_INTERLOCUTOR", "FICHA_TECNOSUR",
           "ficha_interlocutor_caso", "mapa_interlocutores_caso", "resolver_interlocutor_caso", "contexto_interlocutor_caso",
           "TITULO_TECNOSUR", "TITULO_ORIGEN_CERCANO", "TITULO_ORIGEN_CERCANO_2", "INTERLOCUTORES_ORIGEN_CERCANO_2",
           "FICHA_ORIGEN_CERCANO_2", "FICHAS_POR_TITULO", "TITULO_FERRARO", "INTERLOCUTORES_FERRARO",
           "FICHA_FERRARO", "ROL_ESTUDIANTE_POR_TITULO"}
TECNOSUR = {"titulo": "¿Acelerar, esperar o aprender a gobernar?"}
ORIGEN = {"titulo": "Origen Cercano: ¿crecer, digitalizarse o aprender primero?"}


def cargar():
    """Toma de app.py solo las definiciones de la simulación, sin importar la app."""
    tree = ast.parse((Path(__file__).parent / "app.py").read_text(encoding="utf-8"))
    nodos = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in NOMBRES) or
             (isinstance(n, ast.Assign) and any(getattr(t, "id", None) in NOMBRES for t in n.targets))]
    ns = {}
    exec(compile(ast.Module(body=nodos, type_ignores=[]), "interlocutores", "exec"), ns)
    return ns


class InterlocutoresTests(unittest.TestCase):
    def setUp(self):
        self.ns = cargar()
        self.ctx = self.ns["contexto_interlocutor_caso"]

    def test_toda_area_recibe_postura_no_complaciente(self):
        for caso, clave in ((TECNOSUR, "finanzas"), (ORIGEN, "lucia")):
            texto = self.ctx(caso, clave)
            self.assertIn("POSTURA DEL INTERLOCUTOR", texto)
            self.assertIn("no expreses acuerdo", texto)

    def test_cada_area_ve_solo_su_ficha(self):
        texto = self.ctx(TECNOSUR, "finanzas")
        self.assertIn("USD 15.000", texto)
        self.assertIn("180 empleados", texto)
        self.assertNotIn("convenio colectivo", texto)
        self.assertIn("convenio colectivo", self.ctx(TECNOSUR, "recursos_humanos"))

    def test_comite_ejecutivo_ve_todas_las_fichas(self):
        texto = self.ctx(TECNOSUR, "comite_ejecutivo")
        for k, v in self.ns["FICHA_TECNOSUR"].items():
            if k != "_comun":
                self.assertIn(v.splitlines()[0], texto)

    def test_ficha_cubre_todas_las_areas_elegibles(self):
        faltan = set(self.ns["INTERLOCUTORES_TECNOSUR"]) - set(self.ns["FICHA_TECNOSUR"]) - {"comite_ejecutivo"}
        self.assertEqual(faltan, set())

    def test_origen_cercano_y_otros_casos_sin_ficha_de_tecnosur(self):
        self.assertNotIn("DATOS DEL CASO QUE CONOCE", self.ctx(ORIGEN, "lucia"))
        self.assertEqual(self.ctx({"titulo": "Otro caso"}, None), "")


if __name__ == "__main__":
    unittest.main()
