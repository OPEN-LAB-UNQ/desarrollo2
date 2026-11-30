"""Lista del curso por criterios: citas y qué comprobar para cada estudiante, sin calificar."""
from testing_utils import same_origin_client
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_fd, _SQLITE = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DESARROLLO2_SQLITE_PATH"] = _SQLITE
os.environ["DESARROLLO2_TESTING"] = "1"
os.environ.pop("DATABASE_URL", None)

import db_backend  # noqa: E402

db_backend.DATABASE_URL = ""

_ENTORNO = dict(os.environ)
import app as A  # noqa: E402
import analisis_estudiante  # noqa: E402
import lista_curso  # noqa: E402
import privacy_export  # noqa: E402
import privacy_retention  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)

ROOT = Path(__file__).resolve().parent


class CriteriosTests(unittest.TestCase):
    def test_una_linea_por_criterio(self):
        c = lista_curso.leer_criterios("- Datos: usa datos del caso\n\n2) Alternativas\nRiesgos: cuáles ve: y cuáles no")
        self.assertEqual([(x["id"], x["nombre"], x["descripcion"]) for x in c], [
            ("c1", "Datos", "usa datos del caso"), ("c2", "Alternativas", "Alternativas"),
            ("c3", "Riesgos", "cuáles ve: y cuáles no")])
        self.assertEqual(lista_curso.leer_criterios("  \n "), [])

    def test_limites(self):
        for malo in ("a\n" * 800, "\n".join(f"C{i}" for i in range(9)), "x" * 81, "Datos\ndatos", ": sin nombre"):
            with self.assertRaises(ValueError):
                lista_curso.leer_criterios(malo)


class MuestraTests(unittest.TestCase):
    def historial(self, n):
        salida = [{"id": 1, "from": "IA", "msg": "bienvenida"}]
        for i in range(n):
            salida += [{"id": 10 + 2 * i, "from": "Alumno", "msg": f"p{i}"}, {"id": 11 + 2 * i, "from": "IA", "msg": f"r{i}"}]
        return salida

    def test_recientes_mas_los_marcados(self):
        ids = [m["id"] for m in lista_curso.muestra(self.historial(30), marcados=[10, 14])]
        self.assertEqual(ids[:4], [10, 11, 14, 15])
        self.assertEqual(ids[4], 10 + 2 * (30 - lista_curso.RECIENTES))
        self.assertEqual(ids[-1], 11 + 2 * 29)
        self.assertEqual(len(ids), 2 * (lista_curso.RECIENTES + 2))

    def test_la_huella_cambia_con_criterios_mensajes_o_entrega(self):
        c = lista_curso.leer_criterios("Datos: uno")
        base = lista_curso.huella(c, self.historial(2), "entrega")
        self.assertEqual(base, lista_curso.huella(c, self.historial(2), "entrega"))
        self.assertNotEqual(base, lista_curso.huella(lista_curso.leer_criterios("Datos: otro"), self.historial(2), "entrega"))
        self.assertNotEqual(base, lista_curso.huella(c, self.historial(3), "entrega"))
        self.assertNotEqual(base, lista_curso.huella(c, self.historial(2), "entrega nueva"))


class ReglasTests(unittest.TestCase):
    def test_la_consigna_prohibe_calificar_y_no_incluye_el_correo(self):
        c = lista_curso.leer_criterios("Datos: usa datos")
        texto = A._consigna_evidencias({"titulo": "Caso"}, "persona@example.org", "Estudiante: hola", "mi entrega", c, "",
                                       lista_curso.NOTA_MUESTRA)
        self.assertIn("No pongas notas, puntajes, totales, niveles ni calificaciones", texto)
        self.assertIn(lista_curso.NOTA_MUESTRA, texto)
        self.assertIn("- c1: Datos — usa datos", texto)
        self.assertNotIn("persona@example.org", texto)

    def test_lo_que_devuelve_la_ia_con_puntajes_se_descarta(self):
        c = lista_curso.leer_criterios("Datos: usa datos")
        crudo = json.dumps({"criterios": {"c1": {"pasajes": ["«hola» muestra algo"], "puntaje": 5, "nivel": "alto"}},
                            "total": 10, "nota": 10})

        class R:
            choices = [type("C", (), {"message": type("M", (), {"content": crudo})()})()]

        with patch.object(A, "completar_ia", return_value=R()):
            salida = A._analizar_para_lista("persona@example.org", 1, {}, c, "Estudiante: hola", "entrega", "", "muestra")
        self.assertEqual(set(salida["criterios"]["c1"]), {"pasajes", "comprobar"})
        self.assertNotIn("nota", salida)
        self.assertNotIn("total", salida)

    def test_los_motivos_y_respuestas_del_estudiante_no_van_a_la_ia(self):
        fuente = (ROOT / "lista_curso.py").read_text(encoding="utf-8")
        self.assertIn("SELECT mensaje_id FROM hitos_dialogo", fuente)
        for prohibido in ("motivo", "hitos_aprendizaje", "hitos.leer("):
            self.assertNotIn(prohibido, fuente)

    def test_preparar_se_bloquea_con_el_analisis_apagado(self):
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "0"}):
            self.assertTrue(analisis_estudiante.bloqueada("/api/docente/lista_curso/preparar"))
            self.assertFalse(analisis_estudiante.bloqueada("/api/docente/lista_curso"))
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "1"}):
            self.assertFalse(analisis_estudiante.bloqueada("/api/docente/lista_curso/preparar"))

    def test_privacidad_y_borrado(self):
        self.assertIn("lista_evidencias", privacy_export.SUBJECT_TABLES)
        self.assertIn("lista_evidencias", privacy_retention.TRANSIENT)
        from activity_cleanup import SUBJECT_TABLES
        self.assertIn('lista_evidencias', SUBJECT_TABLES)

    def test_sin_ingreso_no_hay_lista(self):
        cliente = same_origin_client(A.app)
        self.assertIn(cliente.get("/api/docente/lista_curso").status_code, (302, 400, 401, 403))

    def test_la_pantalla_no_ordena_por_la_ia(self):
        js = (ROOT / "static" / "js" / "lista_curso.js").read_text(encoding="utf-8")
        self.assertIn("[['nombre', 'Nombre'], ['pendientes', 'Falta evaluar primero'], ['nota', 'Tu nota']]", js)
        self.assertNotIn("innerHTML", js)


if __name__ == "__main__":
    unittest.main()
