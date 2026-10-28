"""Permisos contra un clúster PostgreSQL temporal (mismo patrón que test_rebuild_postgres)."""
import os
import secrets
import unittest
from pathlib import Path

try:
    import psycopg2
except ImportError:  # pragma: no cover
    psycopg2 = None

import permisos
from db_backend import PgConnectionCompat


@unittest.skipUnless(psycopg2 and os.getenv("REBUILD_TEST_PG_SOCKET"), "Requiere socket de PostgreSQL temporal")
class PostgresPermisosTests(unittest.TestCase):
    def test_schema_idempotente_y_regla_central(self):
        socket = os.environ["REBUILD_TEST_PG_SOCKET"]
        if not socket.startswith("/tmp/d2-rebuild-pgtest.") or not Path(socket).is_dir():
            self.fail("Solo se admite el clúster temporal de prueba")
        raw = psycopg2.connect(host=socket, port=55439, user="postgres", dbname="postgres")
        self.addCleanup(raw.close)
        raw.autocommit = True
        with raw.cursor() as cur:
            schema = "permisos_test_" + secrets.token_hex(6)
            cur.execute("CREATE SCHEMA " + schema)
            cur.execute("SET search_path TO " + schema)
            cur.execute("CREATE TABLE auth_accounts (id SERIAL PRIMARY KEY, email TEXT, role TEXT, enabled INTEGER DEFAULT 1)")
            cur.execute("CREATE TABLE sesiones_actividad (id SERIAL PRIMARY KEY, titulo TEXT, caso_id INTEGER, activa INTEGER DEFAULT 0)")
            cur.execute("INSERT INTO auth_accounts (email, role) VALUES ('a@x.edu','docente'), ('b@x.edu','docente')")
            cur.execute("INSERT INTO sesiones_actividad (titulo, caso_id) VALUES ('Act 1', 10), ('Act 2', 11)")
        raw.autocommit = False

        class DB:
            def __enter__(self):
                return PgConnectionCompat(raw)

            def __exit__(self, kind, *_):
                raw.rollback() if kind else raw.commit()

        permisos.ensure_schema(DB)
        permisos.ensure_schema(DB)
        with DB() as c:
            permisos.asignar(c, 1, 1, "responsable", "pg")
            permisos.asignar(c, 2, 1, "codocente", "pg")
            permisos.asignar(c, 2, 1, "codocente", "pg")  # upsert sin duplicar
            permisos.alta_administrador(c, 2, "pg")
        with DB() as c:
            self.assertTrue(permisos.docente_puede(c, 1, 1, "administrar"))
            self.assertFalse(permisos.docente_puede(c, 1, 2, "ver"))
            self.assertTrue(permisos.docente_puede(c, 2, 2, "administrar"))  # administrador
            self.assertEqual(len(permisos.docentes_de(c, 1)), 2)
            self.assertEqual(permisos.filtro_actividades(c, 1), ("session_id IN (?)", (1,)))
            self.assertEqual(permisos.filtro_actividades(c, 2), ("1=1", ()))


if __name__ == "__main__":
    unittest.main()
