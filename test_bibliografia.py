"""Bibliografía de marco por actividad: lectura de archivos, fragmentos para la IA, permisos y vista del estudiante."""
import io
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

from flask import Flask, jsonify, session

import bibliografia as B

ROOT = Path(__file__).parent
PARRAFO = ("La cadena de suministro coordina proveedores, inventario y distribución. "
           "Cuando los pedidos llegan por varios canales, la falta de un registro único genera demoras y quiebres de stock. ")


def _pdf(texto):
    """PDF mínimo de una página con texto extraíble (Helvetica, ASCII)."""
    contenido = ("BT /F1 10 Tf 40 760 Td (%s) Tj ET" % texto).encode("latin-1")
    objetos = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n" % len(contenido) + contenido + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    salida, posiciones = b"%PDF-1.4\n", []
    for i, objeto in enumerate(objetos, start=1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n" % i + objeto + b"\nendobj\n"
    xref = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objetos) + 1, xref)
    return salida


def _docx(parrafos):
    cuerpo = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in parrafos)
    xml = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f"<w:body>{cuerpo}</w:body></w:document>")
    datos = io.BytesIO()
    with zipfile.ZipFile(datos, "w") as z:
        z.writestr("word/document.xml", xml)
    return datos.getvalue()


class _DB:
    def __init__(self, ruta):
        self.ruta = ruta

    def __call__(self):
        return self

    def __enter__(self):
        self.conn = sqlite3.connect(self.ruta)
        self.conn.row_factory = sqlite3.Row
        return self.conn

    def __exit__(self, tipo, *_):
        if tipo is None:
            self.conn.commit()
        self.conn.close()


class ExtraccionTests(unittest.TestCase):
    def test_texto_word_y_pdf(self):
        self.assertEqual(B.extraer_texto("apunte.txt", (PARRAFO * 3).encode("utf-8"))[0], "texto")
        tipo, texto = B.extraer_texto("capitulo.docx", _docx([PARRAFO, PARRAFO, "Inventario &amp; pedidos"]))
        self.assertEqual(tipo, "docx")
        self.assertIn("Inventario & pedidos", texto)
        tipo, texto = B.extraer_texto("articulo.pdf", _pdf("Supply chain coordination requires a single order record. " * 6))
        self.assertEqual(tipo, "pdf")
        self.assertIn("single order record", texto)

    def test_rechazos_con_mensaje_claro(self):
        casos = {("foto.png", b"x" * 500): "Formato no admitido",
                 ("vacio.txt", b""): "vacío",
                 ("corto.txt", b"Muy corto"): "No se encontró texto",
                 ("falso.pdf", b"no es un pdf" * 50): "no parece un PDF",
                 ("escaneado.pdf", _pdf("")): "No se encontró texto",
                 ("grande.txt", b"a" * (B.MAX_BYTES + 1)): "8 MB"}
        for (nombre, datos), mensaje in casos.items():
            with self.subTest(nombre=nombre):
                with self.assertRaises(B.BibliografiaError) as error:
                    B.extraer_texto(nombre, datos)
                self.assertIn(mensaje, str(error.exception))

    def test_fragmentos_con_solapamiento(self):
        texto = " ".join(f"palabra{i}" for i in range(2000))
        fragmentos = B.fragmentar(texto)
        self.assertGreater(len(fragmentos), 5)
        self.assertTrue(all(len(f) <= B.FRAGMENTO for f in fragmentos))
        self.assertTrue(set(fragmentos[0].split()[-5:]) & set(fragmentos[1].split()))  # comparten el borde
        self.assertIn("palabra1999", fragmentos[-1])


class BibliografiaTests(unittest.TestCase):
    def setUp(self):
        fd, ruta = tempfile.mkstemp(suffix=".db")
        import os
        os.close(fd)
        self.addCleanup(os.remove, ruta)
        self.db = _DB(ruta)
        B.ensure_schema(self.db)
        with self.db() as c:  # actividades 1 (de A) y 2 (de B)
            c.execute("CREATE TABLE permisos_prueba (docente TEXT, session_id INTEGER, accion TEXT)")
            for docente, sid in (("a@x.edu", 1), ("b@x.edu", 2)):
                for accion in ("ver", "editar"):
                    c.execute("INSERT INTO permisos_prueba VALUES (?, ?, ?)", (docente, sid, accion))
        self.app = Flask(__name__)
        self.app.secret_key = "testing-only"

        class SinPermiso(Exception):
            pass

        @self.app.errorhandler(SinPermiso)
        def _sin_permiso(_):
            return jsonify({"error": "No autorizado"}), 403

        def exigir_actividad(accion, alumno_id=None, session_id=None):
            with self.db() as c:
                ok = c.execute("SELECT 1 FROM permisos_prueba WHERE docente=? AND session_id=? AND accion=?",
                               (session.get("username"), int(session_id or 0), accion)).fetchone()
            if not ok:
                raise SinPermiso()
            return 1, int(session_id)

        B.register(self.app, self.db, SimpleNamespace(limit=lambda _: lambda f: f), exigir_actividad,
                   lambda: 1 if session.get("username") == "alumna@x.edu" else None)
        self.http = self.app.test_client()

    def como(self, usuario, rol="docente"):
        with self.http.session_transaction() as s:
            s.update(username=usuario, rol=rol)

    def subir(self, sid, nombre, datos, titulo="", autor=""):
        return self.http.post("/api/docente/bibliografia", data={"session_id": str(sid), "titulo": titulo, "autor": autor,
                                                                 "archivo": (io.BytesIO(datos), nombre)},
                              content_type="multipart/form-data")

    def test_docente_sube_lista_y_quita_solo_en_su_actividad(self):
        self.como("a@x.edu")
        r = self.subir(1, "logistica.txt", (PARRAFO * 4).encode("utf-8"), "Logística de pedidos", "Ana Autora")
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        documentos = self.http.get("/api/docente/bibliografia?session_id=1").get_json()["documentos"]
        self.assertEqual([(d["titulo"], d["autor"]) for d in documentos], [("Logística de pedidos", "Ana Autora")])
        self.assertNotIn("texto", documentos[0])
        # Otro docente no ve, no sube ni quita en la actividad 1.
        self.como("b@x.edu")
        self.assertEqual(self.http.get("/api/docente/bibliografia?session_id=1").status_code, 403)
        self.assertEqual(self.subir(1, "ajeno.txt", (PARRAFO * 4).encode("utf-8")).status_code, 403)
        self.assertEqual(self.http.delete(f"/api/docente/bibliografia/{documentos[0]['id']}").status_code, 403)
        # Un archivo inválido devuelve el mensaje para el docente.
        self.como("a@x.edu")
        r = self.subir(1, "escaneado.pdf", _pdf(""))
        self.assertEqual(r.status_code, 400)
        self.assertIn("escaneado", r.get_json()["error"])
        self.assertEqual(self.http.delete(f"/api/docente/bibliografia/{documentos[0]['id']}").status_code, 200)
        self.assertEqual(self.http.get("/api/docente/bibliografia?session_id=1").get_json()["documentos"], [])

    def test_estudiante_ve_titulo_y_autor_de_su_actividad(self):
        self.como("a@x.edu")
        self.subir(1, "logistica.txt", (PARRAFO * 4).encode("utf-8"), "Logística de pedidos", "Ana Autora")
        self.como("alumna@x.edu", rol="alumno")
        self.assertEqual(self.http.get("/api/alumno/bibliografia").get_json(),
                         {"documentos": [{"titulo": "Logística de pedidos", "autor": "Ana Autora"}]})
        self.como("otro@x.edu", rol="alumno")  # sin actividad asignada
        self.assertEqual(self.http.get("/api/alumno/bibliografia").get_json(), {"documentos": []})
        self.como("a@x.edu")
        self.assertEqual(self.http.get("/api/alumno/bibliografia").status_code, 403)

    def test_la_ia_recibe_solo_fragmentos_relacionados(self):
        relleno = "Historia del arte renacentista y pintura al fresco en Florencia. " * 40
        clave = "La trazabilidad de pedidos exige un registro unico de canales de venta. " * 3
        B.guardar_documento(self.db, 1, "Manual mixto", "Ana Autora", "manual.txt", (relleno + clave + relleno).encode(), "a@x.edu")
        bloque = B.bloque_para_ia(self.db, 1, "¿Cómo ordeno los pedidos que llegan por distintos canales de venta?")
        self.assertIn("BIBLIOGRAFÍA DE MARCO", bloque)
        self.assertIn("«Manual mixto» — Ana Autora", bloque)
        self.assertIn("registro unico de canales", bloque)
        self.assertLessEqual(bloque.count("[") , B.MAX_FRAGMENTOS_IA)
        self.assertLess(len(bloque), B.MAX_CARACTERES_IA + 1200)
        self.assertEqual(B.bloque_para_ia(self.db, 2, "pedidos canales"), "")  # otra actividad: nada

    def test_la_respuesta_de_la_ia_usa_la_bibliografia(self):
        fuente = (ROOT / "app.py").read_text(encoding="utf-8")
        inicio = fuente.index("def responder_ia_background")
        self.assertIn("bibliografia.bloque_para_ia(DBConn, session_id", fuente[inicio:inicio + 6000])


if __name__ == "__main__":
    unittest.main()
