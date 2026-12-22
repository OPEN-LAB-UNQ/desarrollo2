"""La IA señala, no califica: coevaluación y análisis grupal sin niveles ni calificaciones."""
import ast
import json
import logging
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from flask import Flask, jsonify, request, session

from ai_privacy import private_completion, json_de_respuesta, ProveedorIAError
from ia_grupal import analizar_chat_grupal
from prompts_pedagogicos import PROMPT_ANALISIS_GRUPAL, PROMPT_COEVALUACION

ROOT = Path(__file__).parent
PROHIBIDAS = ("Alta/Media/Baja", "Buena/Regular/Pobre", "participacion_general", '"calidad"', "Insuficiente")


def _cliente(contenido):
    cliente = Mock()
    cliente.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=contenido))])
    return cliente


# Elección de proveedor real de app.py; en estas pruebas, sin configuración: OpenAI (cliente simulado).
IA_ELEGIDA = ("resolver_proveedor_ia", "cliente_para_ia", "clave_proveedor_ia", "proveedor_ia_actividad", "completar_ia", "con_politicas_institucionales")


class ConsignasTests(unittest.TestCase):
    def test_las_consignas_no_piden_niveles_ni_calificaciones(self):
        for consigna in (PROMPT_ANALISIS_GRUPAL, PROMPT_COEVALUACION):
            for prohibida in PROHIBIDAS:
                self.assertNotIn(prohibida, consigna)
        self.assertIn("no calificás", PROMPT_ANALISIS_GRUPAL)
        self.assertIn("sin calificar", PROMPT_COEVALUACION)


class AnalisisGrupalTests(unittest.TestCase):
    def test_conteos_sin_ia_y_sin_nivel_aunque_el_modelo_lo_devuelva(self):
        modelo = {"participacion_general": "Alta", "nivel": "Bajo", "puntaje": 8,
                  "participacion_descripcion": "El intercambio se concentró en dos voces.",
                  "temas": ["costos", 3, None], "dudas": ["plazos"], "desacuerdos": [], "sugerencias_docente": ["¿Qué falta?"]}
        historial = [{"from": "Caso", "msg": "Contexto"}, {"from": "Ana", "msg": "Uno"},
                     {"from": "Beto", "msg": "Dos"}, {"from": "Ana", "msg": "Tres"}]
        data = analizar_chat_grupal(historial, _cliente(json.dumps(modelo)))
        self.assertEqual(data["participacion"], {"participantes": 2, "mensajes": 3,
                                                 "descripcion": "El intercambio se concentró en dos voces."})
        self.assertEqual(data["temas"], ["costos"])
        texto = json.dumps(data, ensure_ascii=False)
        for prohibida in ("participacion_general", "Alta", "nivel", "Bajo", "puntaje"):
            self.assertNotIn(prohibida, texto)


class CoevaluacionTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "testing-only"
        self.client = _cliente("{}")
        scope = {"app": self.app, "request": request, "session": session, "jsonify": jsonify, "json": json,
                 "logger": logging.getLogger("test"), "client": self.client, "private_completion": private_completion,
                 "rol_requerido": lambda rol: session.get("rol") == rol,
                 "limiter": SimpleNamespace(limit=lambda _: lambda f: f),
                 "PROMPT_COEVALUACION": PROMPT_COEVALUACION, "get_prompt_coevaluacion": lambda: "Que sea concreta.",
                 "get_contexto_alumno_asignado": lambda: ({"id": 1}, 1, 10), "get_config": lambda *a, **k: "", "get_politicas_institucionales": lambda: "",
                 "AI_PROVIDERS": {"openai": {"label": "IA principal", "model": "gpt-4o-mini", "base_url": None}},
                 "os": __import__("os"), "json_de_respuesta": json_de_respuesta, "ProveedorIAError": ProveedorIAError}
        tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("api_validar_feedback",) + IA_ELEGIDA]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "rutas", "exec"), scope)
        self.http = self.app.test_client()
        with self.http.session_transaction() as s:
            s.update(rol="alumno", username="alumna@example.org")

    def test_solo_devuelve_la_observacion_sin_calificacion(self):
        self.client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({"calidad": "Pobre", "nivel": "Bajo", "observacion": "Podrías sumar un ejemplo concreto."})))])
        r = self.http.post("/api/alumno/validar_feedback", json={"feedback": "Está bien."})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"observacion": "Podrías sumar un ejemplo concreto.", "aviso": ""})

    def test_si_la_ia_falla_no_hay_error_ni_bloqueo(self):
        self.client.chat.completions.create.side_effect = RuntimeError("proveedor caído")
        r = self.http.post("/api/alumno/validar_feedback", json={"feedback": "Está bien."})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["observacion"], "")
        # Se avisa qué IA falló, sin detalles del proveedor ni reemplazo por otra IA.
        self.assertIn("IA principal no respondió", r.get_json()["aviso"])
        self.assertNotIn("caído", r.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
