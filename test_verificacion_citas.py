"""Verificación de citas de la IA y límites del prompt de evaluación integral."""
import os
import re
import unittest

import verificacion_citas as vc

REGISTRO = "Estudiante: Mediría el tiempo por presupuesto y cuántos tienen errores, antes y después.\nIA: Buen punto."


def sugerencia(*puntos):
    return {"criterios": {"medicion": {"a_favor": list(puntos), "en_contra": [], "comprobar": "x"}}, "limites": "x"}


class VerificacionCitasTests(unittest.TestCase):
    def test_cita_textual_no_se_marca(self):
        d = vc.marcar(sugerencia("«Mediría el tiempo por presupuesto» y qué muestra"), REGISTRO)
        self.assertNotIn(vc.AVISO, d["criterios"]["medicion"]["a_favor"][0])
        self.assertEqual(d["verificacion_citas"], {"citas": 1, "no_textuales": 0})

    def test_mayusculas_tildes_y_puntuacion_no_cuentan(self):
        d = vc.marcar(sugerencia("«mediria el tiempo por presupuesto y cuantos tienen errores»"), REGISTRO)
        self.assertEqual(d["verificacion_citas"]["no_textuales"], 0)

    def test_cita_corregida_resumida_o_inventada_se_marca(self):
        d = vc.marcar(sugerencia("«Medirá el tiempo por presupuesto»", "«hoy no sé cuánto tarda» y qué muestra", "«no se menciona cómo se medirá»"), REGISTRO)
        puntos = d["criterios"]["medicion"]["a_favor"]
        self.assertTrue(all(p.endswith(vc.AVISO) for p in puntos))
        self.assertEqual(d["verificacion_citas"], {"citas": 3, "no_textuales": 3})

    def test_sin_comillas_no_se_toca(self):
        d = vc.marcar(sugerencia("No hay evidencia en el registro sobre cómo se medirá."), REGISTRO)
        self.assertEqual(d["criterios"]["medicion"]["a_favor"], ["No hay evidencia en el registro sobre cómo se medirá."])
        self.assertEqual(d["verificacion_citas"], {"citas": 0, "no_textuales": 0})

    def test_no_duplica_el_aviso(self):
        d = vc.marcar(vc.marcar(sugerencia("«inventada»"), REGISTRO), REGISTRO)
        self.assertEqual(d["criterios"]["medicion"]["a_favor"][0].count(vc.AVISO), 1)

    def test_tolera_estructuras_inesperadas(self):
        for raro in (None, [], "x", {"criterios": None}, {"criterios": {"a": "texto"}}, {"criterios": {"a": {"a_favor": [3, None]}}}):
            vc.marcar(raro, REGISTRO)  # no debe lanzar

    def test_el_prompt_separa_cita_de_interpretacion(self):
        app_py = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py"), encoding="utf-8").read()
        self.assertIn("solo para copiar palabras exactas del registro", app_py)
        self.assertIn("Lo que falta, o tu interpretación, va sin comillas", app_py)
        self.assertIn("«es capaz» o «incapaz»", app_py)
        self.assertIn("verificacion_citas.marcar(", app_py)
        self.assertNotIn('"en_contra": ["«cita breve» o qué falta"]', app_py)


if __name__ == "__main__":
    unittest.main()
