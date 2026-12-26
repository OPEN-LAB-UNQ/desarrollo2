"""Aviso 2026-10-28.1: contacto institucional, rol por cuenta, aula virtual, juicio docente, Colombia."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AVISO = (ROOT / "templates" / "privacidad.html").read_text(encoding="utf-8")


class Aviso20261028Tests(unittest.TestCase):
    def test_contacto_institucional(self):
        self.assertNotIn("gmail.com", AVISO)
        self.assertNotIn("maximiliano", AVISO)  # cada institución pone su contacto
        self.assertEqual(AVISO.count("{{ inst.correo }}"), 4)

    def test_rol_por_cuenta(self):
        self.assertNotIn("seleccionar ese rol", AVISO)
        self.assertIn("no se elige al ingresar", AVISO)

    def test_funciones_nuevas_informadas(self):
        for texto in ("aula virtual", "Juicio docente.", "Respuestas del docente en lugar de la IA.", "Bibliografía de la actividad.", "1581 de 2012"):
            self.assertIn(texto, AVISO)

    def test_juicio_docente_en_la_depuracion(self):
        import privacy_retention
        self.assertIn("juicio_docente_dialogos", privacy_retention.TRANSIENT)


if __name__ == "__main__":
    unittest.main()
