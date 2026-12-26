"""Etiqueta automática de calidad retirada: no se pide a la IA, no se guarda y no sale en respuestas."""
import ast
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

_fd, _SQLITE = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ.pop("DATABASE_URL", None)

import db_backend  # noqa: E402
import db  # noqa: E402
from flask import Flask, jsonify, session  # noqa: E402

ROOT = Path(__file__).parent
ALUMNA = "alumna.calidad@ejemplo.edu"
COMPANERO = "companero.calidad@ejemplo.edu"


def _rutas(nombres, scope):
    tree = ast.parse((ROOT / "app.py").read_text())
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in nombres]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "rutas", "exec"), scope)


def _consigna_entrega():
    tree = ast.parse((ROOT / "app.py").read_text())
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PROMPT_EVALUAR_ENTREGA" for t in n.targets):
            return ast.literal_eval(n.value)
    raise AssertionError("No se encontró PROMPT_EVALUAR_ENTREGA")


class SinCalidadGeneralTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        cls.caso = db.guardar_caso(None, "Caso calidad", "Eje", "Descripción", "Consigna", "Guía", "Prompt", "")
        cls.sid = db.crear_sesion("Actividad calidad", caso_id=cls.caso, activar=False)
        # Fila histórica con etiqueta, como las guardadas antes del cambio.
        db.guardar_entrega_final(COMPANERO, "Texto de la entrega del compañero", ["c1"], "proceso", "Excelente",
                                 session_id=cls.sid, caso_id=cls.caso)
        db.guardar_entrega_final(ALUMNA, "Mi entrega", [], "", "Adecuada", session_id=cls.sid, caso_id=cls.caso)

    def setUp(self):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        self.app = Flask(__name__)
        self.app.secret_key = "testing-only"
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE estado_alumnos (alumno_id TEXT, caso_id INTEGER, session_id INTEGER, evaluando_a TEXT, alias_asignado TEXT)")
        conn.execute("INSERT INTO estado_alumnos VALUES (?, ?, ?, ?, 'Compañero/a A')", (ALUMNA, self.caso, self.sid, COMPANERO))
        self.addCleanup(conn.close)

        class DB:
            def __enter__(self):
                return conn

            def __exit__(self, *_):
                pass

        self.scope = {
            "app": self.app, "session": session, "jsonify": jsonify, "DBConn": DB,
            "rol_requerido": lambda rol: session.get("rol") == rol,
            "get_contexto_alumno_asignado": lambda: ({"id": 1}, self.caso, self.sid),
            "get_entrega_final": db.get_entrega_final,
            "get_historial": lambda *a, **k: ([], []),
            "docente_como_ia": __import__("docente_como_ia"),
            "registro_accesos": __import__("unittest.mock").mock.MagicMock(),
            "trabajo_coevaluado": lambda *_: {"caso_id": self.caso, "session_id": self.sid,
                                                      "caso_titulo": "Caso calidad", "session_titulo": "Actividad calidad"},
        }
        _rutas({"api_alumno_mi_entrega", "api_charla_asignada"}, self.scope)
        self.http = self.app.test_client()
        with self.http.session_transaction() as s:
            s.update(rol="alumno", username=ALUMNA)

    def test_consigna_no_pide_etiqueta(self):
        consigna = _consigna_entrega()
        self.assertNotIn("calidad_general", consigna)
        self.assertNotIn("Excelente", consigna)
        self.assertNotIn("Insuficiente", consigna)

    def test_get_entrega_final_no_devuelve_etiqueta(self):
        entrega = db.get_entrega_final(COMPANERO, caso_id=self.caso, session_id=self.sid)
        self.assertEqual(entrega["contenido_entrega"], "Texto de la entrega del compañero")
        self.assertNotIn("calidad_general", entrega)

    def test_mi_entrega_no_expone_etiqueta(self):
        r = self.http.get("/api/alumno/mi_entrega")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["contenido_entrega"], "Mi entrega")
        texto = r.get_data(as_text=True)
        self.assertNotIn("calidad_general", texto)
        self.assertNotIn("Adecuada", texto)

    def test_coevaluacion_no_expone_correo_ni_etiqueta(self):
        r = self.http.get("/api/alumno/charla_asignada")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        data = r.get_json()
        self.assertEqual(set(data["entrega"]), {"contenido_entrega", "t"})
        self.assertEqual(data["entrega"]["contenido_entrega"], "Texto de la entrega del compañero")
        self.assertEqual(data["evaluado"], "Compañero/a A")
        texto = r.get_data(as_text=True)
        for prohibido in (COMPANERO, "calidad_general", "Excelente"):
            self.assertNotIn(prohibido, texto)

    def test_entrega_nueva_guarda_etiqueta_vacia_aunque_el_modelo_la_devuelva(self):
        guardar = Mock(return_value=1)
        modelo = json.dumps({"conceptos_incorporados": ["c"], "evidencia_proceso": "p", "calidad_general": "Excelente"})
        cliente = Mock()
        cliente.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=modelo))])
        from flask import request
        import logging
        from ai_privacy import private_completion, educational_history, json_de_respuesta, ProveedorIAError
        recorrido = {"mecanismo": "exploracion_flexible", "requiere_fuentes": False, "requiere_declaracion": False,
                     "evidencias": {}, "declaracion": {}, "reflexion": "", "transferencia": ""}
        self.scope.update({
            "request": request, "json": json, "html": __import__("html"), "logger": logging.getLogger("test"),
            "re": __import__('re'), "actualizar_analisis_entrega": Mock(),
            "client": cliente, "private_completion": private_completion, "educational_history": educational_history,
            "limiter": SimpleNamespace(limit=lambda _: lambda f: f), "guardar_entrega_final": guardar,
            "estado_recorrido_edid": lambda *a: recorrido, "_emit_docentes": lambda *a: None, "contexto_socket": lambda: {},
            "PROMPT_EVALUAR_ENTREGA": _consigna_entrega(),
            "get_config": lambda *a, **k: "", "os": __import__("os"),
            "AI_PROVIDERS": {"openai": {"label": "IA principal", "model": "gpt-4o-mini", "base_url": None}},
            "json_de_respuesta": json_de_respuesta, "ProveedorIAError": ProveedorIAError,
        })
        _rutas({"api_entregar", "resolver_proveedor_ia", "cliente_para_ia", "clave_proveedor_ia", "proveedor_ia_actividad", "completar_ia"}, self.scope)
        r = self.http.post("/api/alumno/entregar", json={"texto": "Entrega nueva"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(guardar.call_args.args[1], "Entrega nueva")
        self.assertEqual(guardar.call_args.args[4], "")


    def test_llave_analisis_entrega_apagada_guarda_sin_llamar_a_la_ia(self):
        guardar = Mock(return_value=1)
        modelo = json.dumps({"conceptos_incorporados": ["c"], "evidencia_proceso": "p", "calidad_general": "Excelente"})
        cliente = Mock()
        cliente.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=modelo))])
        from flask import request
        import logging
        from ai_privacy import private_completion, educational_history, json_de_respuesta, ProveedorIAError
        recorrido = {"mecanismo": "exploracion_flexible", "requiere_fuentes": False, "requiere_declaracion": False,
                     "evidencias": {}, "declaracion": {}, "reflexion": "", "transferencia": ""}
        self.scope.update({
            "request": request, "json": json, "html": __import__("html"), "logger": logging.getLogger("test"),
            "re": __import__('re'), "actualizar_analisis_entrega": Mock(),
            "client": cliente, "private_completion": private_completion, "educational_history": educational_history,
            "limiter": SimpleNamespace(limit=lambda _: lambda f: f), "guardar_entrega_final": guardar,
            "estado_recorrido_edid": lambda *a: recorrido, "_emit_docentes": lambda *a: None, "contexto_socket": lambda: {},
            "PROMPT_EVALUAR_ENTREGA": _consigna_entrega(),
            "get_config": lambda *a, **k: "", "os": __import__("os"),
            "AI_PROVIDERS": {"openai": {"label": "IA principal", "model": "gpt-4o-mini", "base_url": None}},
            "json_de_respuesta": json_de_respuesta, "ProveedorIAError": ProveedorIAError,
        })
        _rutas({"api_entregar", "resolver_proveedor_ia", "cliente_para_ia", "clave_proveedor_ia", "proveedor_ia_actividad", "completar_ia"}, self.scope)
        from unittest.mock import patch
        with patch.dict(os.environ, {"ANALISIS_ENTREGA_IA": "0"}):
            r = self.http.post("/api/alumno/entregar", json={"texto": "Entrega sin IA"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        cliente.chat.completions.create.assert_not_called()
        self.assertEqual(guardar.call_args.args[1], "Entrega sin IA")
        self.assertEqual(guardar.call_args.args[2], [])
        self.assertEqual(guardar.call_args.args[3], "")
        self.assertEqual(r.get_json().get("aviso_ia"), "")


if __name__ == "__main__":
    unittest.main()
