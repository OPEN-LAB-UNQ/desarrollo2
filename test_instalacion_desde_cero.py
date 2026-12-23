# -*- coding: utf-8 -*-
"""Fallas halladas al instalar desde cero (23/12/2026)."""
import ast
import os
import unittest

BASE = os.path.dirname(os.path.abspath(__file__))


def leer(*ruta):
    with open(os.path.join(BASE, *ruta), encoding="utf-8") as f:
        return f.read()


class InstalacionDesdeCero(unittest.TestCase):
    def test_env_se_lee_antes_de_importar_modulos_propios(self):
        cuerpo = ast.parse(leer("app.py")).body
        carga = next(n.lineno for n in cuerpo if isinstance(n, ast.Expr)
                     and isinstance(n.value, ast.Call) and getattr(n.value.func, "id", "") == "load_dotenv")
        propios = []
        for n in cuerpo:
            if isinstance(n, ast.Import):
                nombres = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                nombres = [n.module or ""]
            else:
                continue
            if any(os.path.exists(os.path.join(BASE, x.split(".")[0] + ".py")) for x in nombres):
                propios.append(n.lineno)
        self.assertTrue(propios)
        self.assertLess(carga, min(propios))

    def test_el_caso_de_ejemplo_no_es_relleno(self):
        arbol = ast.parse(leer("db.py"))
        caso = next(ast.literal_eval(n.value) for n in arbol.body if isinstance(n, ast.Assign)
                    and getattr(n.targets[0], "id", "") == "CASO_DE_EJEMPLO")
        self.assertEqual(len(caso), 6)
        for texto in caso:
            self.assertGreater(len(texto), 15)

    def test_sistematizacion_avisa_si_falta_el_modulo(self):
        html = leer("templates", "docente.html")
        self.assertIn("{% if not analisis_estudiante_activo %} disabled{% endif %}", html)
        self.assertIn("requiere el módulo «Análisis por estudiante»", html)


if __name__ == "__main__":
    unittest.main()
