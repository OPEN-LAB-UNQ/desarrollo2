"""La aplicación no clasifica el estado emocional ni la conducta del estudiante (Reglamento (UE) 2024/1689, art. 5.1.f).

Antes existía un «moderador» que etiquetaba mensajes como Agresivo, Frustrado o Tramposo. Se retiró del código el 21/11/2026
(estaba apagado por defecto, pero el código es público y cualquiera podía encenderlo). Esta prueba evita que vuelva sin que se note.
"""
import glob
import os
import re
import unittest

import ai_privacy

AQUI = os.path.dirname(os.path.abspath(__file__))
ESTADOS = re.compile(r"\b(frustrad[oa]s?|aburrid[oa]s?|agresiv[oa]s?|enojad[oa]s?|ansios[oa]s?|estado (?:de [aá]nimo|emocional)|emoci[oó]n(?:es)?)\b", re.I)
NEGACION = re.compile(r"\b(no|ni|sin|nunca|tampoco|prohib\w+)\b", re.I)


def archivos_de_codigo():
    patrones = ("*.py", "templates/*.html", "static/js/*.js", "prompts.json")
    for patron in patrones:
        for ruta in sorted(glob.glob(os.path.join(AQUI, patron))):
            nombre = os.path.basename(ruta)
            if nombre.startswith("test_"):
                continue
            yield ruta


class SinInferenciaEmocionalTests(unittest.TestCase):
    def test_no_existe_el_moderador(self):
        for ruta in archivos_de_codigo():
            texto = open(ruta, encoding="utf-8").read()
            for rastro in ("PROMPT_MODERADOR", "moderar_mensaje_background", "MODERADOR_IA"):
                self.assertNotIn(rastro, texto, "%s reintrodujo %s" % (os.path.basename(ruta), rastro))

    def test_ninguna_instruccion_clasifica_estados_emocionales(self):
        # Toda línea del código que nombre un estado emocional tiene que ser una negación («no atribuyas emociones»).
        for ruta in archivos_de_codigo():
            for numero, linea in enumerate(open(ruta, encoding="utf-8"), 1):
                if ESTADOS.search(linea):
                    self.assertTrue(NEGACION.search(linea),
                                    "%s:%d nombra un estado emocional sin negarlo: %s" % (os.path.basename(ruta), numero, linea.strip()[:120]))

    def test_los_registros_heredados_se_muestran_neutros(self):
        for tipo in ("ALERTA_IA", "ALERTA_IA_AUTOMATICA"):
            mostrado = ai_privacy.public_event({"tipo": tipo, "detalle": "frustrado, agresivo", "actor": "ficticio"})
            self.assertEqual(mostrado["tipo"], "REGISTRO_AUTOMATICO_NO_VALIDADO")
            self.assertNotIn("frustrado", str(mostrado))
            self.assertTrue(mostrado["clasificacion_automatica"])
        self.assertEqual(ai_privacy.public_event({"tipo": "entrega", "detalle": "Lista"}), {"tipo": "entrega", "detalle": "Lista"})


if __name__ == "__main__":
    unittest.main()
