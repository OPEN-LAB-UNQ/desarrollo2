"""IA elegida por actividad o institución para las funciones sin selector; si falla, se avisa y no se usa otra."""
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

_fd, _SQLITE = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DESARROLLO2_SQLITE_PATH"] = _SQLITE
os.environ["DESARROLLO2_TESTING"] = "1"
os.environ.pop("DATABASE_URL", None)

import db_backend  # noqa: E402

db_backend.DATABASE_URL = ""

_ENTORNO = dict(os.environ)
import app as A  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)
import db  # noqa: E402
from ai_privacy import ProveedorIAError, json_de_respuesta  # noqa: E402
from ia_grupal import analizar_chat_grupal  # noqa: E402

LOCAL_CAIDA = dict(A.AI_PROVIDERS["renderix"], base_url="http://127.0.0.1:9/v1")


class Respuesta:
    def __init__(self, texto):
        self.choices = [type("C", (), {"message": type("M", (), {"content": texto})()})()]


class ProveedorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        caso = db.guardar_caso(None, "Caso ficticio", "Eje", "Descripción", "Consigna", "Guía", "Prompt", "Rúbrica")
        cls.sid = db.crear_sesion("Actividad ficticia", caso_id=caso, activar=False)
        cls.otra = db.crear_sesion("Otra actividad ficticia", caso_id=caso, activar=False)

    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def setUp(self):
        with A.DBConn() as c:
            c.execute("DELETE FROM configuracion WHERE clave LIKE 'ia_proveedor%'")
        os.environ.pop("IA_PROVEEDOR", None)

    def test_sin_eleccion_es_openai(self):
        self.assertEqual(A.proveedor_ia_actividad(self.sid), "openai")
        self.assertEqual(A.proveedor_ia_actividad(None), "openai")

    def test_actividad_institucion_entorno(self):
        with patch.dict(os.environ, {"IA_PROVEEDOR": "renderix"}):
            self.assertEqual(A.proveedor_ia_actividad(self.sid), "renderix")
        db.set_config(A.clave_proveedor_ia(), "renderix")
        self.assertEqual(A.proveedor_ia_actividad(self.sid), "renderix")
        db.set_config(A.clave_proveedor_ia(self.sid), "openai")
        self.assertEqual(A.proveedor_ia_actividad(self.sid), "openai")
        self.assertEqual(A.proveedor_ia_actividad(self.otra), "renderix")
        db.set_config(A.clave_proveedor_ia(self.otra), "desconocida")  # valor inválido: se ignora
        self.assertEqual(A.proveedor_ia_actividad(self.otra), "renderix")

    def test_openai_sigue_igual(self):
        with patch.object(A.client.chat.completions, "create", return_value=Respuesta("ok")) as create:
            A.completar_ia("openai", messages=[{"role": "user", "content": "Hola"}])
        self.assertEqual(create.call_args.kwargs["model"], "gpt-4o-mini")
        self.assertIs(create.call_args.kwargs["store"], False)

    def test_el_puntaje_usa_su_propio_modelo_y_nada_mas(self):
        with patch.object(A.client.chat.completions, "create", return_value=Respuesta("ok")) as create:
            A.completar_ia("openai", uso="puntaje", temperature=0, messages=[{"role": "user", "content": "Hola"}])
        self.assertEqual(create.call_args.kwargs["model"], "gpt-5.4-mini")
        self.assertEqual(create.call_args.kwargs["reasoning_effort"], "low")
        self.assertNotIn("temperature", create.call_args.kwargs)
        self.assertNotIn("uso", create.call_args.kwargs)
        with patch.object(A.client.chat.completions, "create", return_value=Respuesta("ok")) as create:
            A.completar_ia("openai", temperature=0, messages=[{"role": "user", "content": "Hola"}])
        self.assertEqual(create.call_args.kwargs["temperature"], 0)
        self.assertNotIn("reasoning_effort", create.call_args.kwargs)
        sin_propio = {"label": "IA principal", "model": "otro-modelo", "base_url": None}
        with patch.dict(A.AI_PROVIDERS, {"openai": sin_propio}),                 patch.object(A.client.chat.completions, "create", return_value=Respuesta("ok")) as create:
            A.completar_ia("openai", uso="puntaje", temperature=0, messages=[{"role": "user", "content": "Hola"}])
        self.assertEqual(create.call_args.kwargs["model"], "otro-modelo")
        self.assertEqual(create.call_args.kwargs["temperature"], 0)
        self.assertNotIn("reasoning_effort", create.call_args.kwargs)
        self.assertNotIn("modelo_puntaje", A.AI_PROVIDERS["renderix"])

    def test_local_caida_avisa_y_no_usa_openai(self):
        with patch.dict(A.AI_PROVIDERS, {"renderix": LOCAL_CAIDA}), \
                patch.object(A, "_leer_secreto_archivo", return_value="solo-prueba"), \
                patch.object(A.client.chat.completions, "create") as openai_create:
            with self.assertRaises(ProveedorIAError) as e:
                A.completar_ia("renderix", messages=[{"role": "user", "content": "Hola"}])
            self.assertIn("Renderix local no respondió", str(e.exception))
            self.assertIn("No se usó otra IA", str(e.exception))
            resultado = analizar_chat_grupal([{"from": "Ana", "msg": "Hola"}],
                                             completar=lambda **kw: A.completar_ia("renderix", **kw))
            self.assertIn("Renderix local no respondió", resultado["error"])
        openai_create.assert_not_called()

    def test_local_sin_clave_avisa(self):
        with patch.object(A, "_leer_secreto_archivo", return_value=""), patch.dict(os.environ, {}, clear=False):
            os.environ.pop("RENDERIX_API_KEY", None)
            with self.assertRaises(ProveedorIAError) as e:
                A.completar_ia("renderix", messages=[{"role": "user", "content": "Hola"}])
        self.assertIn("no está configurada", str(e.exception))

    def test_local_recibe_pedido_explicito_de_json_y_minimizado(self):
        local = Mock()
        local.with_options.return_value = local
        local.chat.completions.create.return_value = Respuesta('{"ok": true}')
        with patch.object(A, "cliente_para_ia", return_value=(local, "renderix-es:latest", "Renderix local")):
            A.completar_ia("renderix", identifiers=("ana@ejemplo.edu",), response_format={"type": "json_object"},
                           messages=[{"role": "system", "content": "Moderá."}, {"role": "user", "content": "Soy ana@ejemplo.edu"}])
        enviado = local.chat.completions.create.call_args.kwargs
        self.assertTrue(enviado["messages"][0]["content"].startswith("Moderá."))
        self.assertIn(A.SOLO_JSON, enviado["messages"][0]["content"])
        self.assertNotIn("ana@ejemplo.edu", enviado["messages"][1]["content"])
        self.assertNotIn("store", enviado)
        self.assertEqual(enviado["model"], "renderix-es:latest")

    def test_json_de_modelos_locales(self):
        self.assertEqual(json_de_respuesta('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(json_de_respuesta('Acá va: {"a": 1}'), {"a": 1})
        for malo in ("", None, "sin json", "[1, 2]"):
            with self.assertRaises(ProveedorIAError):
                json_de_respuesta(malo)


if __name__ == "__main__":
    unittest.main()
