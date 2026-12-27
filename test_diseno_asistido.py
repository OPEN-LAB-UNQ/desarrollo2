import unittest

from flask import Flask

import diseno_asistido as d
from evaluation_contract import criterios_desde_rubrica


def criterio(nombre):
    return {"nombre": nombre, "descripcion": "Qué evalúa " + nombre,
            "niveles": {"Inicial": "a", "En proceso": "b", "Logrado": "c", "Destacado": "d"}}


class Propuesta(unittest.TestCase):
    def test_la_rubrica_propuesta_la_lee_la_aplicacion(self):
        p = d.normalizar({"consigna": "Analizá el caso.", "preguntas_guia": ["¿Por qué?"],
                          "criterios": [criterio("Fundamentación: uso"), criterio("Revisión"), criterio("Relación")]})
        leidos = criterios_desde_rubrica(p["rubrica"])
        self.assertEqual([c["nombre"] for c in leidos], ["Fundamentación  uso".replace("  ", " "), "Revisión", "Relación"])
        self.assertIn("Destacado: d.", leidos[0]["descripcion"])

    def test_con_menos_de_tres_criterios_no_hay_propuesta(self):
        self.assertIsNone(d.normalizar({"consigna": "x", "criterios": [criterio("Uno"), criterio("Dos")]}))
        self.assertIsNone(d.normalizar("no es un objeto"))


class Ruta(unittest.TestCase):
    def setUp(self):
        self.encendido, self.docente, self.pedidos = True, True, []
        original = d.activo
        d.activo = lambda: self.encendido
        self.addCleanup(setattr, d, "activo", original)
        app = Flask(__name__)

        class SinLimite:
            def limit(self, *_):
                return lambda f: f

        def completar(proveedor, **kwargs):
            self.pedidos.append(kwargs["messages"][0]["content"])
            mensaje = type("M", (), {"content": "{}"})
            return type("R", (), {"choices": [type("C", (), {"message": mensaje})]})

        d.register(app, SinLimite(), rol_requerido=lambda rol: self.docente, actividad_actual=lambda: 1,
                   proveedor_de=lambda sid: "openai", completar=completar,
                   leer_json=lambda t: {"consigna": "c", "criterios": [criterio(n) for n in ("Uno", "Dos", "Tres")]},
                   log_evento=lambda *a: None, usuario=lambda: "docente")
        self.cliente = app.test_client()

    def pedir(self, **datos):
        return self.cliente.post("/api/docente/disenar_actividad", json=datos)

    def test_apagado_o_sin_ser_docente_no_llama_a_la_ia(self):
        completos = {"tema": "t", "proposito": "p", "objetivos": "o"}
        self.encendido = False
        self.assertEqual(self.pedir(**completos).status_code, 403)
        self.encendido, self.docente = True, False
        self.assertEqual(self.pedir(**completos).status_code, 403)
        self.assertEqual(self.pedidos, [])

    def test_pide_los_datos_y_devuelve_el_borrador(self):
        self.assertEqual(self.pedir(tema="t").status_code, 400)
        r = self.pedir(tema="Inflación", proposito="p", objetivos="o")
        self.assertEqual(r.status_code, 200)
        self.assertIn("- Uno:", r.get_json()["rubrica"])
        self.assertIn("Inflación", self.pedidos[0])


if __name__ == "__main__":
    unittest.main()
