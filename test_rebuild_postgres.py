"""Integración opcional exclusivamente contra un clúster temporal sin TCP."""
import json
import os
import secrets
import unittest
from pathlib import Path
import psycopg2
from flask import Flask, session
from db_backend import PgConnectionCompat
from rebuild import ensure_schema, register_rebuild, QUESTIONS
from test_rebuild import RebuildTests

@unittest.skipUnless(os.getenv('REBUILD_TEST_PG_SOCKET'), 'Requiere socket de PostgreSQL temporal')
class PostgresRebuildTests(unittest.TestCase):
    def test_schema_and_full_flow_through_adapter(self):
        socket = os.environ['REBUILD_TEST_PG_SOCKET']
        if not socket.startswith('/tmp/d2-rebuild-pgtest.') or not Path(socket).is_dir():
            self.fail('Solo se admite el clúster temporal de prueba')
        raw=psycopg2.connect(host=socket,port=55439,user='postgres',dbname='postgres')
        self.addCleanup(raw.close)
        raw.autocommit=True
        with raw.cursor() as cur:
            cur.execute('SHOW data_directory')
            self.assertEqual(cur.fetchone()[0],socket+'/data')
            schema='rebuild_test_'+secrets.token_hex(6)
            cur.execute('CREATE SCHEMA '+schema)
            cur.execute('SET search_path TO '+schema)
            cur.execute('CREATE TABLE IF NOT EXISTS sesiones_actividad(id INTEGER PRIMARY KEY,caso_id INTEGER,titulo TEXT)')
            cur.execute("INSERT INTO sesiones_actividad VALUES(1,10,'Prueba PostgreSQL') ON CONFLICT DO NOTHING")
        raw.autocommit=False
        class DB:
            def __enter__(self): return PgConnectionCompat(raw)
            def __exit__(self,kind,*_): raw.rollback() if kind else raw.commit()
        ensure_schema(DB); ensure_schema(DB)
        app=Flask(__name__,template_folder=str(Path(__file__).parent/'templates'))
        app.config.update(TESTING=True,SECRET_KEY='solo-prueba-pg')
        register_rebuild(app,DB,lambda:({},10,session.get('session_id')))
        teacher=app.test_client(); student=app.test_client()
        for client,role,user in ((teacher,'docente','docente-pg'),(student,'alumno','alumno-pg')):
            with client.session_transaction() as s:s.update(username=user,rol=role,session_id=1)
        fields=lambda r:RebuildTests.fields(self,r)
        config=fields(teacher.get('/rebuild'))
        config.update(action='config',enabled='on',q0=QUESTIONS[0],q1=QUESTIONS[1],q2='La demanda cae a la mitad.')
        self.assertEqual(teacher.post('/rebuild',data=config).status_code,302)
        with DB() as c: before=dict(c.execute('SELECT * FROM rebuild_config').fetchone())
        ensure_schema(DB); ensure_schema(DB)
        self.assertEqual(teacher.post('/rebuild',data=config).status_code,302)
        with DB() as c:self.assertEqual(before,dict(c.execute('SELECT * FROM rebuild_config').fetchone()))
        payload=fields(student.get('/rebuild'))
        payload.update(action='submit',a0='Recorrido',a1='Decisión',a2='Cambio',confirmed='on')
        self.assertEqual(student.post('/rebuild',data=payload).status_code,302)
        self.assertEqual(student.post('/rebuild',data=payload).status_code,409)
        feedback=fields(teacher.get('/rebuild'))
        feedback.update(action='feedback',attempt_id=payload['attempt_token'],feedback='Devolución de prueba PG')
        self.assertEqual(teacher.post('/rebuild',data=feedback).status_code,302)
        self.assertIn('Devolución de prueba PG',student.get('/rebuild').get_data(as_text=True))
        with DB() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM rebuild_attempts').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM rebuild_feedback').fetchone()[0],1)
            snapshot=[dict(r) for r in c.execute('SELECT * FROM rebuild_attempts').fetchall()]
        ensure_schema(DB); ensure_schema(DB)
        with DB() as c:self.assertEqual(snapshot,[dict(r) for r in c.execute('SELECT * FROM rebuild_attempts').fetchall()])
        # La ampliación usa los JSON existentes: no ALTER, ni reescritura de intentos.
        config=fields(teacher.get('/rebuild'))
        config.update(action='config',enabled='on',control_enabled='on',
                      q0=QUESTIONS[0],q1=QUESTIONS[1],q2='La demanda cae a la mitad.',q3='¿Qué sostendrías sin la consigna?')
        self.assertEqual(teacher.post('/rebuild',data=config).status_code,302)
        payload=fields(student.get('/rebuild'))
        payload.update(action='submit',a0='Recorrido',a1='Decisión',a2='Cambio',a3='Posición propia',confirmed='on')
        self.assertEqual(student.post('/rebuild',data=payload).status_code,302)
        feedback=fields(teacher.get('/rebuild'))
        feedback.update(action='feedback',attempt_id=payload['attempt_token'],feedback='Lectura docente',trajectory_present='Revisa con razones')
        self.assertEqual(teacher.post('/rebuild',data=feedback).status_code,302)
        with DB() as c:
            rows=c.execute('SELECT answers FROM rebuild_attempts ORDER BY created_at').fetchall()
            self.assertEqual([len(json.loads(r['answers'])) for r in rows],[3,4])
        self.assertIn('Revisa con razones',student.get('/rebuild').get_data(as_text=True))

if __name__=='__main__': unittest.main()
