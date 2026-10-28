"""La presentación dice que el código ya está publicado y enlaza al repositorio."""
import unittest
from pathlib import Path

PRESENTACION = (Path(__file__).resolve().parent / "templates" / "presentacion.html").read_text(encoding="utf-8")


class CodigoPublicadoTests(unittest.TestCase):
    def test_enlace_al_repositorio(self):
        self.assertIn("https://github.com/OPEN-LAB-UNQ/desarrollo2", PRESENTACION)
        self.assertNotIn("se publicará como código abierto", PRESENTACION)


if __name__ == "__main__":
    unittest.main()
