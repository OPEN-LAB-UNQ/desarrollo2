"""Responde el actor elegido en el selector, aunque antes hayan hablado otros (actividades 46, 51 y 53, 27-28/10)."""
import os
import tempfile
import unittest
from pathlib import Path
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
from ia_context import conversation_messages  # noqa: E402

ROOT = Path(__file__).resolve().parent
COMERCIAL = {"interlocutor": "comercial_marketing", "area": "COMERCIAL Y MARKETING"}
FINANZAS = {"interlocutor": "finanzas", "area": "FINANZAS"}


def encabezado(area):
    return f"INTERLOCUTOR ACTUAL: {area}  \nAhora te habla {area}.\n\n"


class Respuesta:
    def __init__(self, texto):
        self.choices = [type("C", (), {"message": type("M", (), {"content": texto})()})()]


class EncabezadoTests(unittest.TestCase):
    def test_lee_el_actor_del_encabezado(self):
        self.assertEqual(A.area_del_encabezado(encabezado("CAMILA · COFUNDADORA, FINANZAS") + "Claro. ¿Qué precio?"), "CAMILA · COFUNDADORA, FINANZAS")
        self.assertEqual(A.area_del_encabezado("**INTERLOCUTOR ACTUAL: Finanzas**\nTexto"), "FINANZAS")
        self.assertEqual(A.area_del_encabezado("INTERLOCUTOR ACTUAL: FINANZAS Ahora te habla FINANZAS. Texto"), "FINANZAS")
        self.assertIsNone(A.area_del_encabezado("Sin encabezado. ¿Qué pensás?"))
        self.assertIsNone(A.area_del_encabezado(None))

    def test_reemplaza_el_encabezado_de_otro_actor(self):
        texto = encabezado("COMERCIAL Y MARKETING") + "No hay partida aprobada. ¿Cuánto querés invertir?"
        self.assertEqual(A.con_encabezado_interlocutor(texto, "FINANZAS"),
                         encabezado("FINANZAS") + "No hay partida aprobada. ¿Cuánto querés invertir?")

    def test_agrega_el_encabezado_si_falta_y_no_lo_duplica(self):
        self.assertEqual(A.con_encabezado_interlocutor("Texto. ¿Pregunta?", "FINANZAS"), encabezado("FINANZAS") + "Texto. ¿Pregunta?")
        correcto = encabezado("FINANZAS") + "Texto. ¿Pregunta?"
        self.assertEqual(A.con_encabezado_interlocutor(correcto, "FINANZAS"), correcto)

    def test_aviso_en_la_misma_linea_que_el_texto(self):
        texto = "**INTERLOCUTOR ACTUAL: CAMILA · COFUNDADORA, FINANZAS**\nAhora te habla CAMILA · COFUNDADORA, FINANZAS. Claro, hablemos. ¿Qué precio?"
        self.assertEqual(A.con_encabezado_interlocutor(texto, "GERENTE DE COMPRAS DE LA EMPRESA CLIENTE"),
                         encabezado("GERENTE DE COMPRAS DE LA EMPRESA CLIENTE") + "Claro, hablemos. ¿Qué precio?")


class HistorialTests(unittest.TestCase):
    def test_cada_mensaje_del_estudiante_dice_a_quien_va(self):
        historial = [
            {"from": "Alumno", "msg": "escucho tu propuesta", "area_interlocutor": "COMERCIAL Y MARKETING"},
            {"from": "IA", "msg": encabezado("COMERCIAL Y MARKETING") + "¿Qué esperás?", "area_interlocutor": "COMERCIAL Y MARKETING"},
            {"from": "Alumno", "msg": "cual es el riesgo", "area_interlocutor": "FINANZAS"},
        ]
        msgs = conversation_messages(historial, "Sistema")
        self.assertEqual(msgs[1]["content"], "[Para COMERCIAL Y MARKETING] escucho tu propuesta")
        self.assertTrue(msgs[2]["content"].startswith("INTERLOCUTOR ACTUAL: COMERCIAL"))  # la IA no se marca
        self.assertEqual(msgs[3]["content"], "[Para FINANZAS] cual es el riesgo")

    def test_sin_actores_no_se_marca(self):
        msgs = conversation_messages([{"from": "Alumno", "msg": "Hola"}], "Sistema")
        self.assertEqual(msgs[1]["content"], "Hola")

    def test_las_instrucciones_del_turno_no_siguen_la_voz_anterior(self):
        texto = A.contexto_interlocutor_caso({"titulo": A.TITULO_TECNOSUR}, "finanzas")
        self.assertIn("en este turno respondés solo como FINANZAS", texto)
        self.assertIn("no continúes la voz ni el encabezado de respuestas anteriores", texto)
        self.assertIn("[Para …]", texto)
        self.assertIn("«¿Con quién querés conversar ahora?»", texto)
        self.assertNotIn("No cambies de área por tu cuenta", texto)

    def test_el_selector_recuerda_el_ultimo_actor(self):
        plantilla = (ROOT / "templates" / "alumno.html").read_text(encoding="utf-8")
        self.assertIn('{% if interlocutor.id == interlocutor_actual %} selected{% endif %}', plantilla)
        self.assertIn("Responde solo el actor que elijas acá", plantilla)
        fuente = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("interlocutor_actual=interlocutor_actual,", fuente)


class RespuestaDelActorElegidoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        cls.caso = db.guardar_caso(None, A.TITULO_TECNOSUR, "Eje", "Descripción", "Consigna", "Guía", "Prompt", "Rúbrica")
        cls.sid = db.crear_sesion("Actividad ficticia con actores", caso_id=cls.caso, activar=False)

    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def conversar(self, usuario, respuestas):
        """Una charla con Comercial y después un mensaje a Finanzas; el modelo devuelve `respuestas` en orden."""
        db.guardar(usuario, "Alumno", "IA", "escucho tu propuesta", espacio="IA", tipo_evento="consulta_ia", metadatos=COMERCIAL, caso_id=self.caso, session_id=self.sid)
        db.guardar(usuario, "IA", "Alumno", encabezado("COMERCIAL Y MARKETING") + "La presión competitiva es alta. ¿Qué esperás?",
                   espacio="IA", tipo_evento="respuesta_ia", metadatos=COMERCIAL, caso_id=self.caso, session_id=self.sid)
        msg = "te escucho cual es la necesidad el beneficio y el riesgo"
        db.guardar(usuario, "Alumno", "IA", msg, espacio="IA", tipo_evento="consulta_ia", metadatos=FINANZAS, caso_id=self.caso, session_id=self.sid)
        cliente = Mock()
        cliente.with_options.return_value = cliente
        cliente.chat.completions.create.side_effect = [Respuesta(t) for t in respuestas]
        with patch.object(A, "cliente_para_ia", return_value=(cliente, "modelo-de-prueba", "Prueba")), \
             patch.object(A.socketio, "emit"), patch.object(A, "_emit_docentes"), \
             patch.object(A.bibliografia, "bloque_para_ia", return_value=""):
            A.responder_ia_background(usuario, self.caso, self.sid, msg, "openai", None, "finanzas")
        hia, _ = db.get_historial(usuario, caso_id=self.caso, session_id=self.sid)
        return cliente.chat.completions.create.call_args_list, hia[-1]

    def test_si_responde_otro_actor_se_vuelve_a_pedir(self):
        llamadas, guardada = self.conversar("uno@ejemplo.edu", [
            encabezado("COMERCIAL Y MARKETING") + "La necesidad es vender más. ¿Qué plazo te parece?",
            encabezado("FINANZAS") + "No hay partida aprobada para IA. ¿Cuánto querés invertir?",
        ])
        self.assertEqual(len(llamadas), 2)
        primera = llamadas[0].kwargs["messages"]
        self.assertIn("en este turno respondés solo como FINANZAS", primera[0]["content"])
        self.assertEqual(primera[1]["content"], "[Para COMERCIAL Y MARKETING] escucho tu propuesta")
        self.assertTrue(primera[-1]["content"].startswith("[Para FINANZAS] te escucho"))
        aviso = llamadas[1].kwargs["messages"][-1]
        self.assertEqual(aviso["role"], "user")
        self.assertIn("Respondiste como COMERCIAL Y MARKETING", aviso["content"])
        self.assertTrue(guardada["msg"].startswith("INTERLOCUTOR ACTUAL: FINANZAS"))
        self.assertIn("No hay partida aprobada", guardada["msg"])
        self.assertEqual(guardada["area_interlocutor"], "FINANZAS")
        self.assertEqual(db.get_ultimo_interlocutor("uno@ejemplo.edu", self.caso, self.sid), "finanzas")

    def test_si_insiste_el_encabezado_queda_con_el_actor_elegido(self):
        otra = encabezado("COMERCIAL Y MARKETING") + "Hay que vender más. ¿Qué plazo te parece?"
        llamadas, guardada = self.conversar("dos@ejemplo.edu", [otra, otra])
        self.assertEqual(len(llamadas), 2)
        self.assertTrue(guardada["msg"].startswith("INTERLOCUTOR ACTUAL: FINANZAS"))
        self.assertNotIn("COMERCIAL Y MARKETING", guardada["msg"])

    def test_si_responde_el_actor_elegido_no_hay_segundo_pedido(self):
        llamadas, guardada = self.conversar("tres@ejemplo.edu", [encabezado("FINANZAS") + "No hay partida aprobada. ¿Cuánto querés invertir?"])
        self.assertEqual(len(llamadas), 1)
        self.assertTrue(guardada["msg"].startswith("INTERLOCUTOR ACTUAL: FINANZAS"))

    def test_sin_mensajes_no_hay_actor_previo(self):
        self.assertIsNone(db.get_ultimo_interlocutor("nadie@ejemplo.edu", self.caso, self.sid))


if __name__ == "__main__":
    unittest.main()
