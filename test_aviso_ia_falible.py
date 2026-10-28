"""El estudiante ve, junto al chat con la IA, que sus respuestas pueden equivocarse."""
import re
import unittest
from pathlib import Path

ALUMNO = (Path(__file__).resolve().parent / "templates" / "alumno.html").read_text(encoding="utf-8")


class AvisoIAFalibleTests(unittest.TestCase):
    def test_aviso_junto_al_chat_y_siempre_visible(self):
        panel = ALUMNO.split('class="box panel-ia-principal"', 1)[1].split('class="box panel-docente-secundario"', 1)[0]
        aviso = re.search(r'<p[^>]*id="aviso-ia-falible"[^>]*>(.*?)</p>', panel)
        self.assertIsNotNone(aviso)
        self.assertIn("pueden equivocarse", aviso.group(1))
        # No depende de ninguna condición: el párrafo no queda dentro de un bloque {% if %} abierto.
        previo = panel[:aviso.start()]
        self.assertEqual(previo.count("{% if"), previo.count("{% endif %}"))


if __name__ == "__main__":
    unittest.main()
