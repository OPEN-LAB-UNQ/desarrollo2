import sqlite3
import unittest

import permisos


class _DB:
    def __init__(self, conn):
        self.conn = conn

    def __call__(self):
        return self

    def __enter__(self):
        return self.conn

    def __exit__(self, kind, *_):
        self.conn.rollback() if kind else self.conn.commit()


def base_en_memoria():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE auth_accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT, role TEXT, enabled INTEGER DEFAULT 1)")
    conn.execute("CREATE TABLE sesiones_actividad (id INTEGER PRIMARY KEY AUTOINCREMENT, titulo TEXT, caso_id INTEGER, activa INTEGER DEFAULT 0)")
    conn.executemany("INSERT INTO auth_accounts (email, role) VALUES (?, ?)",
                     [("a@x.edu", "docente"), ("b@x.edu", "docente"), ("admin@x.edu", "docente"), ("alumno@x.edu", "alumno")])
    conn.executemany("INSERT INTO sesiones_actividad (titulo, caso_id) VALUES (?, ?)", [("Act 1", 10), ("Act 2", 11), ("Sin dueño", 12)])
    conn.commit()
    return conn


class PermisosTests(unittest.TestCase):
    A, B, ADMIN, ALUMNO = 1, 2, 3, 4

    def setUp(self):
        self.conn = base_en_memoria()
        self.db = _DB(self.conn)
        permisos.ensure_schema(self.db)
        permisos.ensure_schema(self.db)  # idempotente
        with self.db() as c:
            permisos.asignar(c, self.A, 1, "responsable", "setup")
            permisos.asignar(c, self.B, 2, "responsable", "setup")
            permisos.asignar(c, self.B, 1, "codocente", "setup")
            permisos.alta_administrador(c, self.ADMIN, "setup")
            permisos.alta_administrador(c, self.ADMIN, "setup")  # idempotente

    def test_responsable_codocente_y_ajeno(self):
        c = self.conn
        for accion in permisos.ACCIONES:
            self.assertTrue(permisos.docente_puede(c, self.A, 1, accion))
            self.assertFalse(permisos.docente_puede(c, self.A, 2, accion), accion)
        self.assertTrue(permisos.docente_puede(c, self.B, 1, "ver"))
        self.assertTrue(permisos.docente_puede(c, self.B, 1, "editar"))
        self.assertFalse(permisos.docente_puede(c, self.B, 1, "administrar"))

    def test_administrador_todo_y_sin_dueno_solo_admin(self):
        c = self.conn
        for sid in (1, 2, 3):
            for accion in permisos.ACCIONES:
                self.assertTrue(permisos.docente_puede(c, self.ADMIN, sid, accion))
        self.assertFalse(permisos.docente_puede(c, self.A, 3, "ver"))
        self.assertIsNone(permisos.actividades_de(c, self.ADMIN))
        self.assertEqual(permisos.actividades_de(c, self.A), [1])
        self.assertEqual(permisos.actividades_de(c, self.B), [1, 2])

    def test_actividad_inexistente_y_entradas_vacias(self):
        c = self.conn
        self.assertFalse(permisos.docente_puede(c, self.ADMIN, 999, "ver"))
        self.assertFalse(permisos.docente_puede(c, None, 1, "ver"))
        self.assertFalse(permisos.docente_puede(c, self.A, None, "ver"))
        with self.assertRaises(ValueError):
            permisos.docente_puede(c, self.A, 1, "borrar")

    def test_filtro_sql_en_la_consulta(self):
        c = self.conn
        sql, params = permisos.filtro_actividades(c, self.A, "id")
        ids = [r["id"] for r in c.execute("SELECT id FROM sesiones_actividad WHERE " + sql, params)]
        self.assertEqual(ids, [1])
        sql, params = permisos.filtro_actividades(c, self.ADMIN, "id")
        self.assertEqual(len(c.execute("SELECT id FROM sesiones_actividad WHERE " + sql, params).fetchall()), 3)
        c.execute("INSERT INTO auth_accounts (email, role) VALUES ('nuevo@x.edu','docente')")
        sql, params = permisos.filtro_actividades(c, 5, "id")
        self.assertEqual(c.execute("SELECT id FROM sesiones_actividad WHERE " + sql, params).fetchall(), [])

    def test_asignar_es_upsert_y_valida(self):
        c = self.conn
        permisos.asignar(c, self.B, 1, "responsable", "cambio")
        self.assertEqual(permisos.permiso_en(c, self.B, 1), "responsable")
        self.assertEqual(len(permisos.docentes_de(c, 1)), 2)
        with self.assertRaises(ValueError):
            permisos.asignar(c, self.ALUMNO, 1, "codocente")
        with self.assertRaises(ValueError):
            permisos.asignar(c, self.A, 999, "codocente")
        with self.assertRaises(ValueError):
            permisos.asignar(c, self.A, 1, "dueño")
        with self.assertRaises(ValueError):
            permisos.alta_administrador(c, self.ALUMNO)
        permisos.quitar(c, self.B, 1)
        self.assertIsNone(permisos.permiso_en(c, self.B, 1))
        self.assertEqual([a["id"] for a in permisos.actividades_sin_asignacion(c)], [3])

    def test_cuenta_por_correo_solo_docentes(self):
        c = self.conn
        self.assertEqual(permisos.cuenta_docente_por_correo(c, " A@X.EDU ")["id"], self.A)
        self.assertIsNone(permisos.cuenta_docente_por_correo(c, "alumno@x.edu"))
        self.assertIsNone(permisos.cuenta_docente_por_correo(c, "no existe"))


if __name__ == "__main__":
    unittest.main()
