"""Transparencia de la coevaluación: el compañero asignado no ve el chat con el docente, y así se informa."""
import re
import unittest
from pathlib import Path

import privacy

ROOT = Path(__file__).parent
TEMPLATES = ROOT / "templates"


def _texto(nombre):
    return (TEMPLATES / nombre).read_text(encoding="utf-8")


class AvisoCoevaluacionTests(unittest.TestCase):
    def test_version_nueva_del_aviso(self):
        self.assertNotIn(privacy.NOTICE_VERSION, ("2026-09-30.10", "2026-10-12.1"))
        self.assertIn("28 de diciembre de 2026", _texto("privacidad.html"))

    def test_el_aviso_informa_lo_que_lee_el_compañero(self):
        aviso = _texto("privacidad.html")
        parrafo = re.search(r"<strong>Coevaluación\.</strong>(.*?)</p>", aviso, re.S)
        self.assertIsNotNone(parrafo)
        for parte in ("diálogo con la IA", "entrega final", "chat con el docente no se le muestra", "devoluciones de pares", "alias"):
            self.assertIn(parte, parrafo.group(1))
        self.assertIn("chat con el docente ya no se le muestra", _texto("_privacy_notice.html"))

    def test_el_aviso_describe_los_permisos_por_actividad(self):
        aviso = _texto("privacidad.html")
        self.assertNotIn("no está segmentado", aviso)
        for parte in ("actividades que tiene asignadas", "responsable", "codocente", "administración"):
            self.assertIn(parte, aviso)
        self.assertNotIn("plataforma", aviso)

    def test_la_guia_lo_aclara_en_una_linea(self):
        lineas = [l for l in _texto("guia_alumno.html").splitlines() if "Coevaluación:" in l]
        self.assertEqual(len(lineas), 1)
        self.assertIn("chat con el docente no se le muestra", lineas[0])

    def test_la_interfaz_no_lo_presenta_como_privado(self):
        for nombre in ("alumno.html", "docente.html", "privacidad.html", "guia_alumno.html"):
            self.assertNotRegex(_texto(nombre), r"(?i)chat privado|en privado", nombre)
        self.assertIn("Chat con el docente", _texto("alumno.html"))


if __name__ == "__main__":
    unittest.main()
