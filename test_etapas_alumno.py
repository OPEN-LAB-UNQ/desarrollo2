"""La pantalla del estudiante se recorre en etapas, de izquierda a derecha, y la IA lee el punto de partida."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ALUMNO = (ROOT / "templates" / "alumno.html").read_text(encoding="utf-8")


class EtapasAlumnoTests(unittest.TestCase):
    def test_etapas_en_orden(self):
        nav = ALUMNO.split('<nav class="quick-nav etapas"', 1)[1].split("</nav>", 1)[0]
        orden = re.findall(r"abrirPestana\(event, '(\w+)'\)", nav)
        self.assertEqual(orden, ["resumen", "partida", "individual", "debate", "entrega", "pares"])
        for nombre in ("Caso", "Punto de partida", "Diálogo con la IA", "Debate grupal", "Entrega"):
            self.assertIn(nombre, nav)

    def test_punto_de_partida_en_su_propia_etapa(self):
        caso = ALUMNO.split('id="pestana-resumen"', 1)[1].split('id="pestana-partida"', 1)[0]
        partida = ALUMNO.split('id="pestana-partida"', 1)[1].split('id="pestana-debate"', 1)[0]
        entrega = ALUMNO.split('id="pestana-entrega"', 1)[1]
        self.assertIn('id="evidencia-inicial"', partida)
        self.assertNotIn('id="evidencia-inicial"', caso)
        self.assertNotIn('id="evidencia-inicial"', entrega)
        self.assertEqual(ALUMNO.count('id="evidencia-inicial"'), 1)

    def test_cada_etapa_lleva_a_la_siguiente(self):
        self.assertIn("abrirPestanaDesdeRecorrido('partida')\">Siguiente: Punto de partida", ALUMNO)
        self.assertIn("abrirPestanaDesdeRecorrido('individual')\">Siguiente: Diálogo con la IA", ALUMNO)
        self.assertIn("abrirPestanaDesdeRecorrido('debate')\">Siguiente: Debate grupal", ALUMNO)
        self.assertIn("abrirPestanaDesdeRecorrido('entrega')\">Siguiente: Entrega", ALUMNO)

    def test_la_ia_lee_el_punto_de_partida(self):
        fuente = (ROOT / "app.py").read_text(encoding="utf-8")
        inicio = fuente.index("def responder_ia_background")
        cuerpo = fuente[inicio:inicio + 9000]
        self.assertIn('get("produccion_inicial")', cuerpo)
        self.assertIn("PUNTO DE PARTIDA QUE EL ESTUDIANTE ESCRIBIÓ", cuerpo)

    def test_la_etapa_se_recuerda_al_recargar(self):
        js = (ROOT / "static" / "js" / "alumno_core.js").read_text(encoding="utf-8")
        self.assertIn("history.replaceState(null, '', '#' + pestanaId)", js)
        self.assertIn("location.hash", js)


if __name__ == "__main__":
    unittest.main()
