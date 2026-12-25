"""Recorrido guiado /demo: acceso sin cuenta, caso bien formado y la IA real solo con código y sin texto del visitante."""
from testing_utils import same_origin_client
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
import demo_caso  # noqa: E402

CODIGO = "secreto-demo"


class FalsaRespuesta:
    class _C:
        class _M:
            content = "  Respuesta   de prueba. Anoto: algo. ¿Qué pensás?  "
        message = _M()
    choices = [_C()]


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.c = same_origin_client(A.app)
        os.environ.pop("DEMO_CODIGO", None)
        os.environ.pop("DEMO_IA_TOPE_DIARIO", None)
        demo_caso._uso.update(dia=None, n=0)

    def post(self, **datos):
        return self.c.post("/demo/ia", json=datos)

    def test_pagina_y_caso_son_publicos(self):
        r = self.c.get("/demo")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"noindex", r.data)
        self.assertIn(b"demo_corta.js", r.data)
        self.assertIn(b"/latam/demo/completa", r.data)
        r = self.c.get("/demo/completa")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"noindex", r.data)
        for etapa in (b"Punto de partida", b"Di\xc3\xa1logo con la IA", b"Debate grupal", b"Entrega", b"Revisi\xc3\xb3n de pares", b"Charla con la IA"):
            self.assertIn(etapa, r.data)
        self.assertNotIn(b"interlocutor-caso", r.data)
        r = self.c.get("/demo/caso.json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "no-cache")
        self.assertEqual(r.get_json()["minimo_turnos"], demo_caso.MINIMO_TURNOS)

    def test_caso_bien_formado(self):
        caso = demo_caso.CASO
        self.assertEqual(len(caso["partida"]["opciones"]), demo_caso.OPCIONES)
        for lista in (caso["docente_chat"], caso["debate"]["opciones"], caso["entrega"]["opciones"], caso["reflexion"]["opciones"],
                      caso["comprobacion"]["opciones"], caso["pares"]["comentarios"]):
            self.assertEqual(len(lista), demo_caso.OPCIONES)
        self.assertGreaterEqual(len(caso["dialogo"]["turnos"]), demo_caso.MINIMO_TURNOS)
        for turno in caso["dialogo"]["turnos"]:
            self.assertTrue(turno["intro"].strip())
            self.assertEqual(len(turno["opciones"]), demo_caso.OPCIONES)
            for op in turno["opciones"]:
                for campo in ("texto", "ia", "senal"):
                    self.assertTrue(op[campo].strip(), campo)
                self.assertIsInstance(op["evidencia"], bool)
                self.assertIn("Anoto:", op["ia"])  # el asistente va anotando el diagnóstico
            self.assertTrue(any(op["evidencia"] for op in turno["opciones"]))
            self.assertTrue(any(not op["evidencia"] for op in turno["opciones"]))
        self.assertTrue(caso["dialogo"]["cierre"].strip())
        pedido = caso["dialogo"]["pedido_resolver"]
        self.assertTrue(pedido["texto"].endswith("?"))
        self.assertTrue(pedido["ia"].startswith("No, el trabajo no te lo hago"))
        self.assertEqual(pedido["ia"].count("?"), 1)  # una sola pregunta, como en el resto del diálogo
        self.assertEqual({op["postura"] for op in caso["entrega"]["opciones"]}, set(caso["devolucion"]))
        self.assertEqual(set(caso["posturas"]), set(caso["devolucion"]))
        self.assertGreaterEqual(len(caso["notas_campo"]), 5)
        for op in (caso["partida"]["opciones"] + caso["reflexion"]["opciones"] + caso["comprobacion"]["opciones"]
                   + caso["debate"]["opciones"] + caso["entrega"]["opciones"] + caso["pares"]["comentarios"]):
            self.assertTrue(op["texto"].strip() and op["senal"].strip())

    def test_los_hechos_de_la_ficha_coinciden_con_las_notas_de_campo(self):
        notas = " ".join(demo_caso.CASO["notas_campo"])
        for dato in ("14 %", "5 días", "25"):
            self.assertIn(dato, notas)
            self.assertIn(dato.replace(" ", " "), demo_caso.FICHA)

    def test_sin_codigo_configurado_la_ia_real_no_esta_disponible(self):
        self.assertEqual(self.post(codigo="x", partida=0, ruta=[0]).status_code, 503)

    def test_codigo_incorrecto(self):
        os.environ["DEMO_CODIGO"] = CODIGO
        self.assertEqual(self.post(codigo="otro", partida=0, ruta=[0]).status_code, 403)

    def test_intercambio_invalido(self):
        os.environ["DEMO_CODIGO"] = CODIGO
        largo = [0] * (len(demo_caso.turnos()) + 1)
        malos = [dict(partida=3, ruta=[0]), dict(partida=-1, ruta=[0]), dict(partida=True, ruta=[0]), dict(partida=0, ruta=[]),
                 dict(partida=0, ruta=[3]), dict(partida=0, ruta=[0, "x"]), dict(partida=0, ruta=largo), dict(partida=0, ruta="texto libre"),
                 dict(partida=0, ruta=None), dict(ruta=[0]), dict(partida=0, ruta=[True])]
        for malo in malos:
            self.assertEqual(self.post(codigo=CODIGO, **malo).status_code, 400, malo)

    def test_ia_real_arma_el_pedido_solo_con_frases_del_caso(self):
        os.environ["DEMO_CODIGO"] = CODIGO
        enviados = []

        def falsa(proveedor, *, messages, **kw):
            enviados.append(messages)
            return FalsaRespuesta()
        with patch.object(A, "completar_ia", falsa):
            r = self.post(codigo=CODIGO, partida=2, ruta=[0, 1, 0], texto="mi dni es 123", mensaje="hola")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["texto"], "Respuesta de prueba. Anoto: algo. ¿Qué pensás?")
        contenido = " ".join(m["content"] for m in enviados[0])
        self.assertNotIn("123", contenido)
        T = demo_caso.turnos()
        self.assertIn(T[2]["opciones"][0]["texto"], contenido)  # la frase a responder
        self.assertIn(T[0]["opciones"][0]["ia"], contenido)  # historia coherente con lo ya respondido
        self.assertIn(demo_caso.CASO["partida"]["opciones"][2]["texto"], contenido)
        self.assertEqual({m["role"] for m in enviados[0]}, {"system", "user", "assistant"})
        self.assertEqual(enviados[0][-1]["role"], "user")

    def test_el_pedido_tiene_la_forma_correcta_en_cada_turno(self):
        for largo in range(1, len(demo_caso.turnos()) + 1):
            mensajes = demo_caso.mensajes_ia(0, [0] * largo)
            self.assertEqual(mensajes[0]["role"], "system")
            self.assertEqual(mensajes[-1]["role"], "user")
            self.assertEqual(len(mensajes), 1 + 3 * largo - 1)
        sistema = demo_caso.mensajes_ia(1, [0])[0]["content"]
        self.assertIn("Muebles del Sur", sistema)
        self.assertIn("Anoto:", sistema)

    def test_tope_diario(self):
        os.environ["DEMO_CODIGO"] = CODIGO
        os.environ["DEMO_IA_TOPE_DIARIO"] = "1"
        turno = dict(codigo=CODIGO, partida=0, ruta=[0])
        with patch.object(A, "completar_ia", lambda *a, **k: FalsaRespuesta()):
            self.assertEqual(self.post(**turno).status_code, 200)
            self.assertEqual(self.post(**turno).status_code, 429)

    def test_falla_del_proveedor(self):
        os.environ["DEMO_CODIGO"] = CODIGO

        def falla(*a, **k):
            raise A.ProveedorIAError("x")
        with patch.object(A, "completar_ia", falla):
            r = self.post(codigo=CODIGO, partida=0, ruta=[0])
        self.assertEqual(r.status_code, 502)


if __name__ == "__main__":
    unittest.main()
