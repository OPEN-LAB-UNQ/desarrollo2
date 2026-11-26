"""Aviso 2026-11-21.1: voz opcional, datos sensibles; sin afirmar más de lo que se hace."""
import os
import unittest

import privacy

AQUI = os.path.dirname(os.path.abspath(__file__))


def aviso():
    with open(os.path.join(AQUI, "templates", "privacidad.html"), encoding="utf-8") as f:
        return f.read()


class AvisoVozTests(unittest.TestCase):
    def test_version_nueva(self):
        self.assertEqual(privacy.NOTICE_VERSION, "2026-11-21.1")
        self.assertIn("21 de noviembre de 2026", aviso())

    def test_dice_que_la_voz_es_opcional_y_que_el_audio_va_a_un_proveedor(self):
        t = aviso()
        for frase in ("solo si tu docente la habilita", "OpenAI", "no guarda el audio", "no analiza la voz",
                      "no hay hoy un acuerdo de retención cero", "dictar es siempre opcional"):
            self.assertIn(frase, t)

    def test_dice_lo_de_datos_sensibles(self):
        t = aviso()
        self.assertIn("no envía ni guarda ese mensaje", t)
        self.assertIn("puede fallar", t)

    def test_no_promete_garantias_que_no_hay(self):
        t = aviso().lower()
        for frase in ("cumple con el rgpd", "retención cero garantizada", "totalmente anónimo", "100 % seguro"):
            self.assertNotIn(frase, t)


if __name__ == "__main__":
    unittest.main()
