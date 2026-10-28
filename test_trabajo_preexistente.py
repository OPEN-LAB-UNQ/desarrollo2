import os
import tempfile
import unittest

_fd, _SQLITE = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DESARROLLO2_SQLITE_PATH"] = _SQLITE  # antes de importar db: nunca tocar la base real

import db  # noqa: E402
import db_backend  # noqa: E402


class TrabajoPreexistenteTests(unittest.TestCase):
    """El circuito EDID solo exime a quien ya había escrito o entregado."""

    def setUp(self):
        self._url, self._path = db_backend.DATABASE_URL, db.DB_PATH
        db_backend.DATABASE_URL = ""  # nunca tocar la base real
        fd, db.DB_PATH = tempfile.mkstemp(suffix=".db"); os.close(fd)
        with db.DBConn() as c:
            c.execute("CREATE TABLE mensajes (alumno_id, remitente, canal, mensaje, t, caso_id, espacio, tipo_evento, metadatos, session_id)")
            c.execute("CREATE TABLE entregas_finales (alumno_id, caso_id, session_id, t, contenido_entrega)")

    def tearDown(self):
        os.remove(db.DB_PATH)
        db_backend.DATABASE_URL, db.DB_PATH = self._url, self._path

    def msg(self, remitente, canal, espacio, tipo):
        with db.DBConn() as c:
            c.execute("INSERT INTO mensajes VALUES ('a@x.edu',?,?,'texto','2026-09-29',38,?,?,NULL,46)", (remitente, canal, espacio, tipo))

    def test_bienvenida_automatica_no_convierte_en_legado(self):
        self.msg('IA', 'Alumno', 'IA', 'bienvenida_automatica')
        self.assertFalse(db.tiene_trabajo_preexistente('a@x.edu', 38, 46))

    def test_consulta_del_estudiante_si_cuenta(self):
        self.msg('IA', 'Alumno', 'IA', 'bienvenida_automatica')
        self.msg('Alumno', 'IA', 'IA', 'consulta_ia')
        self.assertTrue(db.tiene_trabajo_preexistente('a@x.edu', 38, 46))

    def test_mensaje_historico_en_canal_ia_cuenta(self):
        self.msg('Alumno', 'IA', 'General', 'chat')
        self.assertTrue(db.tiene_trabajo_preexistente('a@x.edu', 38, 46))

    def test_entrega_previa_cuenta(self):
        with db.DBConn() as c:
            c.execute("INSERT INTO entregas_finales VALUES ('a@x.edu',38,46,'2026-09-29','texto')")
        self.assertTrue(db.tiene_trabajo_preexistente('a@x.edu', 38, 46))

    def test_otro_caso_no_cuenta(self):
        with db.DBConn() as c:
            c.execute("INSERT INTO mensajes VALUES ('a@x.edu','Alumno','IA','x','t',16,'IA','consulta_ia',NULL,20)")
        self.assertFalse(db.tiene_trabajo_preexistente('a@x.edu', 38, 46))


if __name__ == "__main__":
    unittest.main()
