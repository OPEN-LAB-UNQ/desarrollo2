import unittest

from ia_context import es_cierre, sin_preguntas


class CierreTests(unittest.TestCase):
    def test_cierres_reales(self):
        for texto in ("No, cerremos", "No, cerremos y paso a otra área", "no gracias ya estamos bien.",
                      "Seguimos otro día. Gracias, tengo que descansar hoy.", "No, muchas gracias",
                      "esa informacion ya la hablamos, doy por terminda la charla. gracias!", "Nada. Muchas gracias"):
            self.assertTrue(es_cierre(texto), texto)

    def test_no_son_cierre(self):
        for texto in ("Seguimos con otro sector", "Te parece si ya cerramos el dialogo con vos y pasamos a otra area?",
                      "Satisfacción del equipo de trabajo", "Necesito cerrar primero la propuesta comercial con el cliente "
                      "antes de fin de mes porque si no perdemos la cuenta y el presupuesto", ""):
            self.assertFalse(es_cierre(texto), texto)

    def test_sin_preguntas_conserva_encabezado_y_quita_la_pregunta(self):
        salida = sin_preguntas("INTERLOCUTOR ACTUAL: FINANZAS\nAhora te habla FINANZAS.\n"
                               "Cerramos por hoy. Queda pendiente el costo de capacitación. ¿Querés revisar algo más?")
        self.assertIn("INTERLOCUTOR ACTUAL: FINANZAS", salida)
        self.assertIn("Queda pendiente el costo de capacitación.", salida)
        self.assertNotIn("?", salida)

    def test_sin_preguntas_nunca_deja_la_respuesta_vacia(self):
        self.assertEqual(sin_preguntas("¿Seguro?"), "Cerramos acá. Cuando quieras, retomamos.")


if __name__ == "__main__":
    unittest.main()
