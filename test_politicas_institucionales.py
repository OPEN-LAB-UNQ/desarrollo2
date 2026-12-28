"""Políticas de la institución: solo las carga la administración y llegan a toda consulta a la IA."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_permisos_rutas as base  # prepara la base temporal antes de importar la app

A, db = base.A, base.db


class PoliticasTests(unittest.TestCase):
    setUpClass = classmethod(base.PermisosRutasTests.setUpClass.__func__)
    cliente = base.PermisosRutasTests.cliente

    def tearDown(self):
        db.set_politicas_institucionales("")

    def test_sin_politicas_los_mensajes_no_cambian(self):
        m = [{"role": "system", "content": "base"}, {"role": "user", "content": "hola"}]
        self.assertEqual(A.con_politicas_institucionales(m), m)

    def test_se_suman_a_la_instruccion_de_sistema_o_se_crea(self):
        db.set_politicas_institucionales("  Norma 7: no opinar sobre sanciones.  ")
        original = [{"role": "system", "content": "base"}]
        nuevo = A.con_politicas_institucionales(original)
        self.assertTrue(nuevo[0]["content"].startswith("base\n\n"))
        self.assertTrue(nuevo[0]["content"].endswith("Norma 7: no opinar sobre sanciones."))
        self.assertEqual(original[0]["content"], "base")
        solo = A.con_politicas_institucionales([{"role": "user", "content": "hola"}])
        self.assertEqual([x["role"] for x in solo], ["system", "user"])

    def test_la_llamada_al_proveedor_las_incluye(self):
        db.set_politicas_institucionales("Norma 7")
        with patch.object(A, "cliente_para_ia", return_value=(object(), "m", "IA")), \
             patch.object(A, "resolver_proveedor_ia", return_value="openai"), \
             patch.object(A, "private_completion", return_value="ok") as envio:
            A.completar_ia("openai", messages=[{"role": "user", "content": "hola"}])
        self.assertIn("Norma 7", envio.call_args.kwargs["messages"][0]["content"])

    def test_el_chat_con_el_estudiante_las_incluye_tambien_al_reescribir(self):
        db.set_politicas_institucionales("Norma 7")
        # Dos preguntas obligan a la segunda llamada, la que reescribe el borrador.
        respuesta = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="¿Uno? ¿Dos?"))])
        with patch.object(A, "private_completion", return_value=respuesta) as envio, \
             patch.object(A, "guardar"), patch.object(A.socketio, "emit"), patch.object(A, "_emit_docentes"):
            A.responder_ia_background("a@x.edu", 1, 1, "", history=[{"from": "Alumno", "msg": "hola"}])
        self.assertEqual(envio.call_count, 2)
        for llamada in envio.call_args_list:
            self.assertIn("Norma 7", llamada.kwargs["messages"][0]["content"])

    def test_solo_la_administracion_las_carga_y_docentes_las_leen(self):
        a, admin = self.cliente("a@x.edu"), self.cliente("admin@x.edu")
        self.assertEqual(a.post("/docente", data={"politicas_institucionales": "de A"}).status_code, 403)
        self.assertEqual(db.get_politicas_institucionales(), "")
        admin.post("/docente", data={"politicas_institucionales": "Reglamento 12"})
        self.assertEqual(db.get_politicas_institucionales(), "Reglamento 12")
        self.assertIn("name=\"politicas_institucionales\"", admin.get("/docente").get_data(as_text=True))
        vista = a.get("/docente").get_data(as_text=True)
        self.assertIn("Reglamento 12", vista)
        self.assertNotIn("name=\"politicas_institucionales\"", vista)
        admin.post("/docente", data={"prompt_coevaluacion": "otra cosa"})
        self.assertEqual(db.get_politicas_institucionales(), "Reglamento 12")
        admin.post("/docente", data={"politicas_institucionales": ""})
        self.assertEqual(db.get_politicas_institucionales(), "")


