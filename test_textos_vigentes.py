"""Los textos para estudiantes y el correo de acceso no mencionan pestañas ni pasos que ya no existen."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class TextosVigentesTests(unittest.TestCase):
    def test_guia_con_las_etapas_actuales(self):
        guia = (ROOT / "templates" / "guia_alumno.html").read_text(encoding="utf-8")
        for viejo in ("Resumen y Caso", "Trabajo Individual", "Entrega Final", "pestaña de entrega"):
            self.assertNotIn(viejo, guia)
        for etapa in ("Caso:", "Punto de partida:", "Diálogo con la IA:", "Debate grupal:", "Entrega:"):
            self.assertIn(etapa, guia)

    def test_acceso_sin_rol(self):
        fuente = (ROOT / "email_access.py").read_text(encoding="utf-8")
        self.assertNotIn("seleccioná tu rol", fuente)
        self.assertNotIn("rol seleccionado", fuente)


if __name__ == "__main__":
    unittest.main()
