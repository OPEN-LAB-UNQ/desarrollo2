"""Rúbricas con pesos: niveles 0 a 4 y puntaje = peso × nivel ÷ 4 llevado a la escala del caso."""
import unittest

from evaluation_contract import calcular_puntaje_rubrica, criterios_desde_rubrica, nivel_maximo_rubrica

PONDERADA = """Puntaje máximo: 10 puntos.
- Diagnóstico, público y propuesta de valor (peso 15): prioriza problemas con datos del caso.
- Presencia web y usabilidad (peso 20): dominio, secciones y navegación móvil.
- Promoción y retención (peso 20): canales, SEO, SEM y retención.
- Plataforma, catálogo y experiencia (peso 20): compara alternativas con evidencia.
- Viabilidad e implementación (peso 10): fases, responsables y presupuesto.
- Fundamentación, revisión y autonomía (peso 15): bibliografía y revisiones."""


class RubricaPonderadaTests(unittest.TestCase):
    def setUp(self):
        self.crit = criterios_desde_rubrica(PONDERADA)
        self.ids = [c["id"] for c in self.crit]

    def test_lee_pesos_y_limpia_el_nombre(self):
        self.assertEqual([c["peso"] for c in self.crit], [15, 20, 20, 20, 10, 15])
        self.assertEqual(self.crit[0]["nombre"], "Diagnóstico, público y propuesta de valor")
        self.assertEqual(nivel_maximo_rubrica(self.crit), 4)

    def test_formula_del_documento(self):
        todo = lambda n: {i: n for i in self.ids}
        self.assertEqual(calcular_puntaje_rubrica(todo(4), self.crit, 10), 10)
        self.assertEqual(calcular_puntaje_rubrica(todo(0), self.crit, 10), 0)
        self.assertEqual(calcular_puntaje_rubrica(todo(2), self.crit, 10), 5)
        # 15·4 + 20·3 + 20·3 + 20·2 + 10·4 + 15·3 = 305 → 305/400 = 7,625 → 8
        valores = dict(zip(self.ids, [4, 3, 3, 2, 4, 3]))
        self.assertEqual(calcular_puntaje_rubrica(valores, self.crit, 10), 8)

    def test_nivel_5_no_vale_con_pesos(self):
        with self.assertRaises(ValueError):
            calcular_puntaje_rubrica({i: 5 for i in self.ids}, self.crit, 10)

    def test_sin_pesos_todo_sigue_igual(self):
        sin = criterios_desde_rubrica("- Uno: a\n- Dos: b\n- Tres: c")
        self.assertEqual(nivel_maximo_rubrica(sin), 5)
        self.assertNotIn("peso", sin[0])
        self.assertEqual(calcular_puntaje_rubrica({c["id"]: 5 for c in sin}, sin, 10), 10)

    def test_pesos_incompletos_se_ignoran(self):
        mezcla = criterios_desde_rubrica("- Uno (peso 50): a\n- Dos: b\n- Tres: c")
        self.assertEqual(nivel_maximo_rubrica(mezcla), 5)
        self.assertTrue(all("peso" not in c for c in mezcla))


if __name__ == "__main__":
    unittest.main()
