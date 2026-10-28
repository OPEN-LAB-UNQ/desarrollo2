"""Integración sólo en clúster efímero privado, nunca en la base de producción."""
import ast
import os
import secrets
import unittest
from datetime import datetime, timezone
from pathlib import Path
import psycopg2
from flask import Flask
from db_backend import PgConnectionCompat
import privacy
import privacy_retention as retention


@unittest.skipUnless(os.getenv('PRIVACY_TEST_PG_SOCKET'), 'Requiere PostgreSQL temporal')
class PrivacyPostgresTests(unittest.TestCase):
    def test_receipts_and_protected_purge(self):
        socket=os.environ['PRIVACY_TEST_PG_SOCKET']
        self.assertTrue(socket.startswith('/tmp/desarrollo2-privacy-pg'))
        raw=psycopg2.connect(host=socket,port=55439,user='postgres',dbname='postgres')
        self.addCleanup(raw.close)
        raw.set_client_encoding('UTF8')
        raw.autocommit=True
        with raw.cursor() as cur:
            cur.execute('SHOW data_directory')
            self.assertEqual(cur.fetchone()[0],socket+'/data')
            schema='privacy_test_'+secrets.token_hex(6)
            cur.execute('CREATE SCHEMA '+schema)
            cur.execute('SET search_path TO '+schema)
            tree=ast.parse((Path(__file__).parent/'test_privacy.py').read_text())
            fixture=next(n.value.args[0].value for n in ast.walk(tree) if isinstance(n,ast.Expr)
                and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute)
                and n.value.func.attr=='executescript')
            cur.execute(fixture)
        raw.autocommit=False
        class DB:
            def __enter__(self):return PgConnectionCompat(raw)
            def __exit__(self,kind,*_):raw.rollback() if kind else raw.commit()
        privacy.ensure_schema(DB);privacy.ensure_schema(DB)
        retention.ensure_schema(DB);retention.ensure_schema(DB)
        app=Flask(__name__);app.secret_key='only-tests'
        with app.test_request_context():
            privacy.record_ack(DB,'ficticio','alumno');privacy.record_ack(DB,'ficticio','alumno')
        now=datetime(2026,9,30,tzinfo=timezone.utc)
        with DB() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM privacy_acknowledgments').fetchone()[0],1)
            retention.register_close(conn,1,'2024-12-31T23:59:59-03:00','cierre','operador',now=now)
        with DB() as conn:
            p=retention.plan(conn,1,now)
            self.assertTrue(p['eligible'])
            retention.apply_plan(conn,1,p['plan_sha256'],'operador','copia',now)
        with DB() as conn:
            self.assertEqual(conn.execute('SELECT session_id FROM mensajes').fetchone()[0],2)
            self.assertEqual(conn.execute('SELECT nota FROM evaluaciones_docentes').fetchone()[0],8)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM entregas_finales').fetchone()[0],1)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM privacy_purge_audit').fetchone()[0],1)
            self.assertFalse(retention.plan(conn,1,now)['eligible'])


if __name__=='__main__':unittest.main()
