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

    def test_distingue_palabras_del_estudiante_de_otra_voz_y_del_caso(self):
        historial = [{"from": "Alumno", "msg": "compraría el sistema &quot;de una&quot; y listo"},
                     {"from": "IA", "msg": "¿Qué podría salir mal?"}]
        propias = vc.palabras_del_estudiante(historial, "Mi entrega propone una planilla.")
        fuente = "Estudiante: compraría el sistema &quot;de una&quot; y listo\nIA: ¿Qué podría salir mal?\nMi entrega propone una planilla."
        d = vc.marcar(sugerencia("«compraría el sistema \"de una\"»", "«propone una planilla»", "«¿Qué podría salir mal?»",
                                 "«3 de cada 10 pedidos»", "«frase inventada»"),
                      fuente, propias, vc.texto_del_caso({"consigna": "Se duplican 3 de cada 10 pedidos."}))
        puntos = d["criterios"]["medicion"]["a_favor"]
        self.assertNotIn("⚠", puntos[0] + puntos[1])
        self.assertTrue(puntos[2].endswith(vc.AVISO_OTRA_VOZ))
        self.assertTrue(puntos[3].endswith(vc.AVISO_CASO))
        self.assertTrue(puntos[4].endswith(vc.AVISO))
        self.assertEqual(d["verificacion_citas"],
                         {"citas": 5, "no_textuales": 1, "otra_voz": 1, "del_caso": 1, "sin_comillas": 0})
        d = vc.marcar(sugerencia("Estudiante: compraría el sistema", "Entrega final: una planilla.",
                                 "No explica qué descartó."), fuente, propias)
        puntos = d["criterios"]["medicion"]["a_favor"]
        self.assertTrue(puntos[0].endswith(vc.AVISO_SIN_COMILLAS) and puntos[1].endswith(vc.AVISO_SIN_COMILLAS))
        self.assertEqual(puntos[2], "No explica qué descartó.")

    def test_las_frases_de_ausencia_inventadas_pierden_las_comillas(self):
        fuente = "Estudiante: no se si conviene comprar ahora\nIA: ¿Qué dato usarías?"
        propias = "no se si conviene comprar ahora"
        d = vc.marcar(sugerencia("«No hay datos específicos del caso»: no los presenta.",
                                 "«No se justifica la decisión de descartar la compra»: falta explicar.",
                                 "«No se si conviene comprar ahora»: duda.",
                                 "«no se bien»: respuesta corta.",
                                 "«No compraría nada todavía»: otra cosa."), fuente, propias)
        puntos = d["criterios"]["medicion"]["a_favor"]
        self.assertEqual(puntos[0], "No hay datos específicos del caso: no los presenta.")
        self.assertEqual(puntos[1], "No se justifica la decisión de descartar la compra: falta explicar.")
        self.assertEqual(puntos[2], "«No se si conviene comprar ahora»: duda.")
        self.assertTrue(puntos[3].startswith("«no se bien»") and puntos[3].endswith(vc.AVISO))
        self.assertTrue(puntos[4].startswith("«No compraría") and puntos[4].endswith(vc.AVISO))
        self.assertEqual(d["verificacion_citas"]["citas"], 3)
        sin_autor = vc.marcar(sugerencia("«No hay datos específicos del caso»"), fuente)
        self.assertTrue(sin_autor["criterios"]["medicion"]["a_favor"][0].endswith(vc.AVISO))

    def test_la_plantilla_sin_completar_no_es_evidencia(self):
        import ast
        arbol = ast.parse(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py"), encoding="utf-8").read())
        nodos = [n for n in arbol.body if (isinstance(n, ast.FunctionDef) and n.name == "_texto_evidencia")]
        entorno = {"MAX_TEXTO_EVIDENCIA": 600}
        exec(compile(ast.Module(body=nodos, type_ignores=[]), "evidencia", "exec"), entorno)
        for vacio in ("…", "«…»: …", "...", "<cita y explicación>",
                      "«<palabras exactas>»: <explicación>", 5, None):
            self.assertEqual(entorno["_texto_evidencia"](vacio), "")
        self.assertEqual(entorno["_texto_evidencia"]("«una cita»:  explica algo"), "«una cita»: explica algo")

    def test_las_comillas_dobles_no_llegan_a_la_ia(self):
        self.assertEqual(vc.para_ia("dijo &quot;de una&quot; y \"listo\""), "dijo 'de una' y 'listo'")

    def test_el_prompt_separa_cita_de_interpretacion(self):
        app_py = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py"), encoding="utf-8").read()
        self.assertIn("solo para copiar palabras exactas que escribió el estudiante", app_py)
        self.assertIn("No cites las preguntas ni las respuestas de la IA", app_py)
        self.assertIn("dejá su lista vacía", app_py)
        self.assertNotIn("y qué muestra", app_py)
        self.assertIn("sin explicación, comentario ni valoración", app_py)
        self.assertIn("No los separes entre favorables y desfavorables", app_py)
        self.assertIn("«es capaz» o «incapaz»", app_py)
        self.assertIn("verificacion_citas.marcar(", app_py)
        self.assertNotIn('"en_contra": ["«cita breve» o qué falta"]', app_py)


if __name__ == "__main__":
    unittest.main()
