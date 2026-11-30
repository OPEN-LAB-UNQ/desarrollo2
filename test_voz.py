"""Voz opcional: llaves apagadas por defecto, permisos, límites y que el audio no se guarde ni se registre."""
from testing_utils import same_origin_client
import io
import logging
import os
import tempfile
import unittest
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

os.environ.clear()
os.environ.update(_ENTORNO)
import account_auth  # noqa: E402
import db  # noqa: E402
import voz  # noqa: E402

CUENTA = {"email": "prueba@x.edu", "must_change": 0}


def con_sesion():
    """Pasa el guardián de sesión de la aplicación sin iniciar sesión de verdad."""
    return patch.object(account_auth, "current_account", lambda ready=False: CUENTA)


DICHO = "  Creo que   hay que escuchar a los estudiantes. "


class ClienteFalso:
    def __init__(self, texto=DICHO, falla=False):
        self.texto, self.falla, self.llamadas = texto, falla, []
        self.audio = self
        self.transcriptions = self

    def create(self, **kw):
        self.llamadas.append(kw)
        if self.falla:
            raise RuntimeError("falla simulada")

        class R:
            pass
        r = R()
        r.text = self.texto
        return r


def audio(nombre="voz", tipo="audio/webm", contenido=b"\x1aE\xdf\xa3audio-de-prueba"):
    return {"audio": (io.BytesIO(contenido), nombre, tipo)}


class VozTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()

    def setUp(self):
        self.c = same_origin_client(A.app)
        os.environ.pop("VOZ_ACTIVA", None)
        db.set_config("voz:sesion:1", "0")
        db.set_config("voz:sesion:2", "0")

    # --- llaves
    def test_apagada_por_defecto(self):
        self.assertFalse(voz.activa_en_la_instalacion())
        db.set_config("voz:sesion:1", "1")
        self.assertTrue(voz.marcada(1))
        self.assertFalse(voz.habilitada(1))  # falta la llave de la instalación

    def test_doble_llave(self):
        os.environ["VOZ_ACTIVA"] = "1"
        self.assertFalse(voz.habilitada(1))
        voz.fijar(1, True)
        self.assertTrue(voz.habilitada(1))
        self.assertFalse(voz.habilitada(2))  # otra actividad sigue apagada
        voz.fijar(1, False)
        self.assertFalse(voz.habilitada(1))
        self.assertFalse(voz.habilitada(None))

    def test_tipos_de_audio(self):
        self.assertEqual(voz.tipo_valido("audio/webm;codecs=opus"), "audio/webm")
        self.assertEqual(voz.tipo_valido("AUDIO/MP4"), "audio/mp4")
        for malo in ("text/html", "application/x-sh", "", None, "video/webm"):
            self.assertIsNone(voz.tipo_valido(malo))

    # --- ruta del estudiante
    def post(self, **kw):
        return self.c.post("/api/voz/transcribir", data=audio(**kw), content_type="multipart/form-data")

    def con_alumno(self, sesion=1, cliente=None):
        cliente = cliente or ClienteFalso()
        return cliente, [
            con_sesion(),
            patch.object(A, "rol_requerido", lambda rol: rol == "alumno"),
            patch.object(A, "get_contexto_alumno_asignado", lambda: ("trabajo", 1, sesion)),
            patch.object(A, "cliente_para_ia", lambda proveedor: (cliente, "m", "OpenAI")),
        ]

    def correr(self, parches, funcion):
        for p in parches:
            p.start()
        try:
            return funcion()
        finally:
            for p in parches:
                p.stop()

    def test_sin_sesion_no_entra(self):
        self.assertEqual(self.post().status_code, 401)
        self.assertEqual(self.c.get("/api/docente/voz").status_code, 401)

    def test_actividad_sin_voz(self):
        os.environ["VOZ_ACTIVA"] = "1"
        _, parches = self.con_alumno()
        self.assertEqual(self.correr(parches, self.post).status_code, 403)

    def test_instalacion_sin_llave(self):
        voz.fijar(1, True)
        _, parches = self.con_alumno()
        self.assertEqual(self.correr(parches, self.post).status_code, 403)

    def habilitar(self):
        os.environ["VOZ_ACTIVA"] = "1"
        voz.fijar(1, True)

    def test_transcribe_y_devuelve_solo_texto(self):
        self.habilitar()
        cliente, parches = self.con_alumno()
        r = self.correr(parches, self.post)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"texto": "Creo que hay que escuchar a los estudiantes."})
        self.assertEqual(len(cliente.llamadas), 1)
        enviado = cliente.llamadas[0]
        self.assertEqual(enviado["language"], "es")
        self.assertEqual(enviado["file"][0], "voz.webm")
        self.assertEqual(enviado["file"][2], "audio/webm")

    def test_formato_no_admitido_y_audio_faltante(self):
        self.habilitar()
        _, parches = self.con_alumno()
        self.assertEqual(self.correr(parches, lambda: self.post(tipo="text/html")).status_code, 415)
        self.assertEqual(self.correr(parches, lambda: self.c.post("/api/voz/transcribir", data={}, content_type="multipart/form-data")).status_code, 400)
        self.assertEqual(self.correr(parches, lambda: self.post(contenido=b"")).status_code, 400)

    def test_audio_demasiado_grande(self):
        self.habilitar()
        cliente, parches = self.con_alumno()
        r = self.correr(parches, lambda: self.post(contenido=b"x" * (voz.MAX_BYTES + 100)))
        self.assertEqual(r.status_code, 413)
        self.assertEqual(cliente.llamadas, [])

    def test_falla_del_proveedor(self):
        self.habilitar()
        _, parches = self.con_alumno(cliente=ClienteFalso(falla=True))
        r = self.correr(parches, self.post)
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("simulada", r.get_data(as_text=True))

    def test_sin_texto_entendido(self):
        self.habilitar()
        _, parches = self.con_alumno(cliente=ClienteFalso(texto=""))
        r = self.correr(parches, self.post)
        self.assertEqual((r.status_code, r.get_json()["texto"]), (200, ""))

    def test_no_se_registra_ni_el_audio_ni_el_texto(self):
        self.habilitar()
        _, parches = self.con_alumno()
        with self.assertLogs(level=logging.INFO) as registro:
            self.correr(parches, self.post)
        todo = " ".join(registro.output)
        self.assertNotIn("escuchar a los estudiantes", todo)
        self.assertNotIn("audio-de-prueba", todo)

    # --- pantalla real del estudiante
    def pagina_alumno(self, sesion):
        parches = [
            con_sesion(),
            patch.object(A, "rol_requerido", lambda rol: rol == "alumno"),
            patch.object(A, "get_contexto_alumno_asignado", lambda: ("trabajo", 1, sesion)),
        ]
        for p in parches:
            p.start()
        try:
            with self.c.session_transaction() as s:
                s["username"] = "alumno@x.edu"
            return self.c.get("/alumno")
        finally:
            for p in parches:
                p.stop()

    def test_la_pantalla_del_estudiante_no_cambia_con_la_voz_apagada(self):
        r = self.pagina_alumno(1)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("voz.js", r.get_data(as_text=True))
        self.assertIn("microphone=()", r.headers["Permissions-Policy"])

    def test_la_pantalla_del_estudiante_carga_la_voz_si_esta_habilitada(self):
        self.habilitar()
        r = self.pagina_alumno(1)
        self.assertEqual(r.status_code, 200)
        self.assertIn("js/voz.js", r.get_data(as_text=True))
        self.assertIn("microphone=(self)", r.headers["Permissions-Policy"])
        self.assertIn("camera=()", r.headers["Permissions-Policy"])
        r2 = self.pagina_alumno(2)  # otra actividad sin voz
        self.assertNotIn("voz.js", r2.get_data(as_text=True))
        self.assertIn("microphone=()", r2.headers["Permissions-Policy"])

    # --- ruta del docente
    def con_docente(self, edita=True):
        return [
            con_sesion(),
            patch.object(A, "rol_requerido", lambda rol: rol == "docente"),
            patch.object(A, "exigir_actividad", lambda accion, **kw: (1, 1)),
            patch.object(A, "sesion_docente_actual_id", lambda: 1),
            patch.object(A, "docente_autorizado", lambda sid, accion: edita),
        ]

    def test_docente_ve_y_cambia_el_interruptor(self):
        os.environ["VOZ_ACTIVA"] = "1"
        parches = self.con_docente()
        r = self.correr(parches, lambda: self.c.get("/api/docente/voz"))
        self.assertEqual(r.get_json(), {"instalacion": True, "habilitada": False, "puede_editar": True})
        r = self.correr(parches, lambda: self.c.post("/api/docente/voz", json={"habilitada": True}))
        self.assertTrue(r.get_json()["habilitada"])
        self.assertTrue(voz.habilitada(1))
        r = self.correr(parches, lambda: self.c.post("/api/docente/voz", json={"habilitada": False}))
        self.assertFalse(voz.habilitada(1))

    def test_docente_sin_llave_de_instalacion(self):
        parches = self.con_docente()
        r = self.correr(parches, lambda: self.c.post("/api/docente/voz", json={"habilitada": True}))
        self.assertEqual(r.status_code, 409)
        self.assertFalse(voz.marcada(1))

    def test_codocente_sin_permiso_de_edicion_no_cambia(self):
        os.environ["VOZ_ACTIVA"] = "1"
        parches = self.con_docente(edita=False)
        r = self.correr(parches, lambda: self.c.post("/api/docente/voz", json={"habilitada": True}))
        self.assertEqual(r.status_code, 403)
        self.assertFalse(voz.marcada(1))

    def test_un_estudiante_no_toca_el_interruptor(self):
        os.environ["VOZ_ACTIVA"] = "1"
        parches = [con_sesion(), patch.object(A, "rol_requerido", lambda rol: rol == "alumno")]
        r = self.correr(parches, lambda: self.c.post("/api/docente/voz", json={"habilitada": True}))
        self.assertEqual(r.status_code, 403)
        self.assertFalse(voz.marcada(1))


if __name__ == "__main__":
    unittest.main()
