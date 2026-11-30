"""Aviso de datos sensibles: el detector (qué sí y qué no) y su uso en los chats del estudiante."""
from testing_utils import same_origin_client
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
import account_auth  # noqa: E402
import datos_sensibles as ds  # noqa: E402
import db  # noqa: E402
import privacy  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
ALUMNO = "estudiante.sensible@ejemplo.edu"

DEBEN_DETECTARSE = [
    ("mi tarjeta es 4111 1111 1111 1111", "tarjeta"),
    ("pagué con 4111-1111-1111-1111 ayer", "tarjeta"),
    ("el cbu es 0720000088000012345678", "cuenta"),
    ("transferí a ES91 2100 0418 4502 0005 1332", "cuenta"),
    ("mi contraseña es Hola1234", "clave"),
    ("password: abc12345", "clave"),
    ("el token es sk-abcdefghijklmnopqrstuvwxyz123456", "clave"),
    ("mi dni es 30.123.456", "documento"),
    ("DNI: 12345678", "documento"),
    ("CUIL 20-30123456-7", "documento"),
    ("me diagnosticaron diabetes el año pasado", "salud"),
    ("Tengo diabetes y no sé cómo seguir", "salud"),
    ("estoy embarazada y voy a faltar", "salud"),
    ("tomo medicación para la presión", "salud"),
    ("sufro de ansiedad desde hace años", "salud"),
    ("mi historia clínica dice que", "salud"),
    ("mi contrase&#241;a es abc123", "clave"),  # el servidor guarda el texto escapado
]

NO_DEBEN_DETECTARSE = [
    "El presupuesto es de 9.000 dólares y se desperdicia el 14 % de la madera",
    "Hay unos 3.000 estudiantes y 24 personas en la empresa",
    "Mi teléfono de contacto es 11 2345 6789",
    "4111 1111 1111 1112",  # no pasa la verificación de Luhn
    "El hospital atiende pacientes con diabetes y cáncer",
    "En el caso, el paciente tiene diabetes y el sistema no le avisa",
    "Tengo una duda sobre la regla y tres propuestas",
    "Tengo ansiedad por la entrega",
    "Tengo una discapacidad visual, ¿pueden ampliar el texto del caso?",
    "Soy lesbiana y quiero revisar el estereotipo que aparece en el caso",
    "Estoy preocupada por el plazo de entrega",
    "La clave es medir antes y después",
    "Propongo una contraseña distinta para cada empleado",
    "El documento del caso tiene seis páginas",
    "",
    None,
]


class DetectorTests(unittest.TestCase):
    def test_detecta_lo_que_debe(self):
        for texto, categoria in DEBEN_DETECTARSE:
            self.assertEqual(ds.detectar(texto), categoria, texto)

    def test_no_detecta_lo_que_no_debe(self):
        for texto in NO_DEBEN_DETECTARSE:
            self.assertIsNone(ds.detectar(texto), texto)

    def test_el_aviso_no_repite_lo_escrito(self):
        for texto, categoria in DEBEN_DETECTARSE:
            for canal in ("ia", "grupal"):
                aviso = ds.mensaje_para_estudiante(categoria, canal)
                for pedazo in ("4111", "Hola1234", "30.123.456", "diabetes", "embarazada", "abc12345"):
                    self.assertNotIn(pedazo, aviso)
        self.assertIn("la IA y tu docente", ds.mensaje_para_estudiante("salud", "ia"))
        self.assertIn("toda la clase", ds.mensaje_para_estudiante("salud", "grupal"))

    def test_la_pantalla_avisa_en_los_tres_chats(self):
        plantilla = open(os.path.join(AQUI, "templates", "alumno.html"), encoding="utf-8").read()
        self.assertEqual(plantilla.count('class="text-muted aviso-datos-sensibles"'), 3)
        js = open(os.path.join(AQUI, "static", "js", "alumno_core.js"), encoding="utf-8").read()
        self.assertIn('emit("chat_grupal", {message: msg}, (err, ack)', js)
        # El aviso va en un recuadro propio con role=alert, no en el chat (que se redibuja cada 5 s desde lo guardado).
        self.assertIn('function mostrarAvisoSensible(idCampo, texto)', js)
        self.assertIn('aviso.setAttribute("role", "alert")', js)
        self.assertIn('mostrarAvisoSensible("msg-ia", ack.error);', js)
        self.assertIn('no se envió: la IA no está pensando', js)  # el cartel «La IA está pensando» se oculta
        self.assertIn('if(ack.datos_sensibles) mostrarAvisoSensible("msg-grupal", ack.error)', js)


class ChatsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        for modulo in (account_auth, privacy):
            modulo.ensure_schema(A.DBConn)
        with A.DBConn() as c:
            account_auth.provision(c, ALUMNO, "alumno", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")
        cls.caso = db.guardar_caso(None, "Caso del chat", "Eje", "Descripción", "Consigna", "Guía", "Prompt", "Rúbrica")
        cls.sid = db.crear_sesion("Actividad del chat", caso_id=cls.caso, activar=False)
        with A.DBConn() as c:
            c.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", (ALUMNO, cls.sid, cls.caso))

    @classmethod
    def tearDownClass(cls):
        os.remove(_SQLITE)

    def socket(self):
        cliente = same_origin_client(A.app)
        with A.app.test_request_context("/"):
            with A.DBConn() as c:
                cuenta = dict(c.execute("SELECT * FROM auth_accounts WHERE email=?", (ALUMNO,)).fetchone())
                account_auth._issue(c, cuenta)
            from flask import session as s
            datos = {"username": s["username"], "rol": s["rol"], "auth_token": s["auth_token"], "privacy_version": privacy.NOTICE_VERSION,
                     "caso_id": self.caso, "session_id": self.sid}
        with cliente.session_transaction() as s:
            s.update(datos)
        return A.socketio.test_client(A.app, flask_test_client=cliente)

    def mensajes(self, espacio):
        # El debate grupal se guarda a nombre de «Todos»; los demás chats, a nombre del estudiante.
        with A.DBConn() as c:
            if espacio == "Grupal":
                return c.execute("SELECT COUNT(*) AS n FROM mensajes WHERE espacio='Grupal' AND session_id=?", (self.sid,)).fetchone()["n"]
            return c.execute("SELECT COUNT(*) AS n FROM mensajes WHERE lower(alumno_id)=lower(?) AND espacio=?", (ALUMNO, espacio)).fetchone()["n"]

    def parches(self):
        return [patch.object(A, "get_contexto_alumno_asignado", lambda: ({"id": 1}, self.caso, self.sid)),
                patch.object(A, "estado_recorrido_edid", lambda *a, **k: {"ia_habilitada": True, "mecanismo": "x", "inicial": True}),
                patch.object(A, "get_estado_alumno", lambda *a, **k: {"congelado": False}),
                patch.object(A, "responder_ia_background", Mock())]

    def setUp(self):
        # Los parches se activan ANTES de abrir el socket: al conectarse, la aplicación lanza en segundo plano
        # la respuesta de la IA. Si el parche llegaba tarde, ese hilo hacía una llamada real a OpenAI (rechazada
        # por la clave inválida, pero con el texto de la prueba) y sumaba mensajes de IA que volvían intermitente la suite.
        self._parches = self.parches()
        for p in self._parches:
            p.start()
        self.addCleanup(self._parar_parches)
        with A._ia_pending_lock:
            A._ia_pending.clear()

    def _parar_parches(self):
        for p in self._parches:
            p.stop()
        with A._ia_pending_lock:
            A._ia_pending.clear()

    def con_parches(self, funcion):
        # Al conectarse, la aplicación marca la IA como «respondiendo» hasta que termina; acá la IA es un simulacro
        # y nunca termina, así que se limpia la marca.
        with A._ia_pending_lock:
            A._ia_pending.clear()
        return funcion()

    def test_chat_con_la_ia_no_envia_ni_guarda_datos_sensibles(self):
        sc = self.socket()
        antes = self.mensajes("IA")

        def probar():
            A.responder_ia_background.reset_mock()  # al conectarse ya se llamó una vez (apertura del diálogo)
            ack = sc.emit("chat_ia", {"message": "mi tarjeta es 4111 1111 1111 1111", "ia_provider": "openai"}, callback=True)
            self.assertFalse(ack["ok"])
            self.assertTrue(ack["datos_sensibles"])
            self.assertIn("no se envió", ack["error"])
            self.assertNotIn("4111", ack["error"])
            self.assertEqual(self.mensajes("IA"), antes)
            A.responder_ia_background.assert_not_called()
        self.con_parches(probar)

    def test_chat_con_la_ia_sigue_funcionando_con_un_mensaje_normal(self):
        sc = self.socket()
        antes = self.mensajes("IA")

        def probar():
            ack = sc.emit("chat_ia", {"message": "El presupuesto es de 9.000 dólares: ¿qué evidencia necesito?", "ia_provider": "openai"}, callback=True)
            self.assertTrue(ack["ok"], ack)
            self.assertEqual(self.mensajes("IA"), antes + 1)
        self.con_parches(probar)

    def test_debate_grupal_no_publica_datos_sensibles(self):
        sc = self.socket()
        antes = self.mensajes("Grupal")

        def probar():
            ack = sc.emit("chat_grupal", {"message": "mi contraseña es Hola1234"}, callback=True)
            self.assertFalse(ack["ok"])
            self.assertIn("toda la clase", ack["error"])
            self.assertEqual(self.mensajes("Grupal"), antes)
            ack = sc.emit("chat_grupal", {"message": "Yo pondría una regla simple para los presupuestos"}, callback=True)
            self.assertTrue(ack["ok"], ack)
            self.assertEqual(self.mensajes("Grupal"), antes + 1)
        self.con_parches(probar)

    def test_chat_con_el_docente_no_bloquea(self):
        # Ese chat lo lee una persona y no va a la IA: alguien puede necesitar contar que está enferma o pedir un ajuste.
        sc = self.socket()
        antes = self.mensajes("Docente")

        def probar():
            ack = sc.emit("chat_docente", {"message": "Estoy enferma y voy a entregar tarde"}, callback=True)
            self.assertFalse(isinstance(ack, dict) and ack.get("error"), ack)
            self.assertEqual(self.mensajes("Docente"), antes + 1)
        self.con_parches(probar)


if __name__ == "__main__":
    unittest.main()
