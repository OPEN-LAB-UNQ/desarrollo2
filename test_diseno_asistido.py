import unittest

from flask import Flask

import diseno_asistido as d
from evaluation_contract import criterios_desde_rubrica


def criterio(nombre):
    return {"nombre": nombre, "descripcion": "Qué evalúa " + nombre,
            "niveles": {"Inicial": "a", "En proceso": "b", "Logrado": "c", "Destacado": "d"}}


class Propuesta(unittest.TestCase):
    def test_la_rubrica_propuesta_la_lee_la_aplicacion(self):
        p = d.normalizar_criterios({"criterios": [criterio("Fundamentación"), criterio("Revisión"), criterio("Relación")]})
        leidos = criterios_desde_rubrica(p["rubrica"])
        self.assertEqual([c["nombre"] for c in leidos], ["Fundamentación", "Revisión", "Relación"])
        self.assertIn("Destacado: d.", leidos[0]["descripcion"])

    def test_la_actividad_y_los_criterios_van_por_separado(self):
        actividad = d.normalizar_actividad({"consigna": "Analizá el caso.", "criterios": [criterio("Uno")]})
        self.assertNotIn("rubrica", actividad)
        self.assertIsNone(d.normalizar_criterios({"criterios": [criterio("Uno"), criterio("Dos")]}))
        self.assertIsNone(d.normalizar_actividad("no es un objeto"))


class Ruta(unittest.TestCase):
    def setUp(self):
        self.apagados, self.docente, self.pedidos = set(), True, []
        original = d.activo
        d.activo = lambda clave: clave not in self.apagados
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
        self.apagados = {"diseno_ia"}
        self.assertEqual(self.pedir(**completos).status_code, 403)
        self.apagados, self.docente = set(), False
        self.assertEqual(self.pedir(**completos).status_code, 403)
        self.assertEqual(self.pedidos, [])

    def test_pide_los_datos_y_devuelve_el_borrador(self):
        self.assertEqual(self.pedir(tema="t").status_code, 400)
        r = self.pedir(tema="Inflación", proposito="p", objetivos="o")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["consigna"], "c")
        self.assertIn("Inflación", self.pedidos[0])

    def test_cada_ayuda_tiene_su_interruptor(self):
        actividad = {"tema": "t", "proposito": "p", "objetivos": "o"}
        criterios = {"consigna": "c"}
        for apagado, esperado in (("diseno_ia", (403, 200)), ("criterios_ia", (200, 403))):
            self.apagados = {apagado}
            self.assertEqual((self.pedir(**actividad).status_code,
                              self.cliente.post("/api/docente/disenar_criterios", json=criterios).status_code), esperado)

    def test_los_criterios_se_piden_sobre_la_consigna(self):
        ruta = "/api/docente/disenar_criterios"
        self.assertEqual(self.cliente.post(ruta, json={}).status_code, 400)
        r = self.cliente.post(ruta, json={"consigna": "Analizá la inflación."})
        self.assertEqual(r.status_code, 200)
        self.assertIn("- Uno:", r.get_json()["rubrica"])
        self.assertIn("Analizá la inflación.", self.pedidos[-1])


if __name__ == "__main__":
    unittest.main()
