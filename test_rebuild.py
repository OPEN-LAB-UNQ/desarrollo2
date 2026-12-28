"""Pruebas aisladas: SQLite en memoria, usuarios ficticios, sin importar app/db."""
import ast
import html
import json
import re
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
from flask import Flask, abort, session
from rebuild import QUESTIONS, ensure_schema, register_rebuild, delivery_interval, parse_utc
from db_backend import _translate_sql

ROOT = Path(__file__).resolve().parent

class RebuildTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.conn.executescript('''
          CREATE TABLE sesiones_actividad(id INTEGER PRIMARY KEY, caso_id INTEGER, titulo TEXT);
          INSERT INTO sesiones_actividad VALUES(1,10,'Actividad de prueba'),(2,20,'Otra actividad');
          CREATE TABLE mensajes(id INTEGER PRIMARY KEY, alumno_id TEXT, caso_id INTEGER, session_id INTEGER,
             remitente TEXT, canal TEXT, mensaje TEXT, t TEXT);
          CREATE TABLE entregas_finales(id INTEGER PRIMARY KEY, alumno_id TEXT, caso_id INTEGER, session_id INTEGER,
             contenido_entrega TEXT, t TEXT);
          CREATE TABLE evaluaciones_docentes(id INTEGER PRIMARY KEY, nota INTEGER);
          INSERT INTO evaluaciones_docentes VALUES(1,8);
        ''')
        conn = self.conn
        class DB:
            def __enter__(self): return conn
            def __exit__(self, kind, *_):
                conn.rollback() if kind else conn.commit()
        self.db = DB
        self.app = Flask(__name__, template_folder=str(ROOT/'templates'), static_folder=str(ROOT/'static'))
        self.app.config.update(TESTING=True, SECRET_KEY='solo-pruebas', REBUILD_TIMEZONE='America/Argentina/Buenos_Aires')
        context = lambda: ({},10,session.get('session_id'))
        # Ejecuta las mismas instrucciones de integración que usa app.py, sin
        # importar toda la aplicación ni sus inicializadores/credenciales.
        tree = ast.parse((ROOT/'app.py').read_text())
        nodes = [n for n in tree.body if (isinstance(n,ast.ImportFrom) and n.module=='rebuild') or
                 (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name)
                  and n.value.func.id in ('ensure_rebuild_schema','register_rebuild'))]
        self.assertEqual(len(nodes),3)
        exec(compile(ast.Module(body=nodes,type_ignores=[]), 'rebuild-startup','exec'),
             {'app':self.app,'DBConn':self.db,'get_contexto_alumno_asignado':context,'docente_autorizado':None})
        # Endpoint con prefijo 'rebuild.' para que lo atiendan los manejadores del blueprint.
        self.app.add_url_rule('/rebuild/test-error/<int:code>', endpoint='rebuild.test_error', view_func=lambda code: abort(code))
        self.teacher = self.app.test_client()
        self.student = self.app.test_client()
        self.login(self.teacher,'docente','docente-prueba')
        self.login(self.student,'alumno','alumno-prueba')

    def tearDown(self): self.conn.close()

    def login(self, client, role, user):
        with client.session_transaction() as s:
            s.clear(); s.update(username=user,rol=role,session_id=1)

    def fields(self, response):
        return {k:html.unescape(v) for k,v in re.findall(r'name="([^"]+)" value="([^"]*)"',response.get_data(as_text=True))}

    def configure(self, questions=None, enabled=True):
        payload=self.fields(self.teacher.get('/rebuild'))
        payload.update(action='config', **{'q'+str(i):q for i,q in enumerate(questions or [QUESTIONS[0],QUESTIONS[1],'El costo aumenta un 20 %. ¿Qué revisarías?'])})
        if enabled: payload['enabled']='on'
        return self.teacher.post('/rebuild',data=payload)

    def submission(self):
        self.assertEqual(self.configure().status_code,302)
        payload=self.fields(self.student.get('/rebuild'))
        payload.update(a0='  Primera respuesta\nCon varios párrafos.  ',a1='Segunda respuesta con razones.',a2='Tercera respuesta y revisión.',confirmed='on')
        return payload

    def assert_preserved(self, response, payload, status):
        self.assertEqual(response.status_code,status)
        body=response.get_data(as_text=True)
        self.assertIn('role="alert"',body)
        for i in range(3):
            actual=re.search(r'<textarea[^>]*name="a'+str(i)+r'"[^>]*>(.*?)</textarea>',body,re.S)
            self.assertIsNotNone(actual)
            self.assertEqual(html.unescape(actual.group(1)),payload['a'+str(i)])

    def test_clean_install_and_schema_idempotence(self):
        self.assertEqual(self.teacher.get('/rebuild').status_code,200)
        self.configure()
        before=[tuple(r) for r in self.conn.execute('SELECT * FROM rebuild_config')]
        ensure_schema(self.db); ensure_schema(self.db)
        self.assertEqual(before,[tuple(r) for r in self.conn.execute('SELECT * FROM rebuild_config')])
        self.assertIsNotNone(self.conn.execute("SELECT name FROM sqlite_master WHERE name='rebuild_attempts_context'").fetchone())

    def test_cannot_enable_default_third_question(self):
        r=self.configure(QUESTIONS)
        self.assertEqual(r.status_code,400)
        self.assertIn('Definí un cambio concreto',r.get_data(as_text=True))
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM rebuild_config').fetchone()[0],0)

    def test_clean_install_without_activities(self):
        self.conn.execute('DELETE FROM sesiones_actividad'); self.conn.commit()
        r=self.teacher.get('/rebuild')
        self.assertEqual(r.status_code,200)
        self.assertIn('Sin actividades disponibles',r.get_data(as_text=True))
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM sesiones_actividad').fetchone()[0],0)

    def test_full_flow_and_feedback(self):
        payload=self.submission()
        r=self.student.post('/rebuild',data=payload,follow_redirects=True)
        self.assertEqual(r.status_code,200)
        self.assertIn('se guardó correctamente',r.get_data(as_text=True))
        self.assertIn(payload['attempt_token'],r.get_data(as_text=True))
        attempt=self.conn.execute('SELECT * FROM rebuild_attempts').fetchone()
        self.assertEqual(json.loads(attempt['answers'])[0],payload['a0'].strip())
        self.assertTrue(attempt['created_at'].endswith('+00:00'))
        form=self.fields(self.teacher.get('/rebuild'))
        form.update(action='feedback',attempt_id=attempt['id'],feedback='Justificaste la decisión. Revisá el supuesto de costos.')
        self.assertEqual(self.teacher.post('/rebuild',data=form).status_code,302)
        body=self.student.get('/rebuild').get_data(as_text=True)
        self.assertIn(form['feedback'],body)
        self.assertEqual(self.conn.execute('SELECT nota FROM evaluaciones_docentes').fetchone()[0],8)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM entregas_finales').fetchone()[0],0)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM mensajes').fetchone()[0],0)

    def test_replay_preserves_answers_without_duplicate(self):
        payload=self.submission()
        self.student.post('/rebuild',data=payload)
        r=self.student.post('/rebuild',data=payload)
        self.assert_preserved(r,payload,409)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM rebuild_attempts').fetchone()[0],1)

    def test_token_collision_also_blocked(self):
        payload=self.submission()
        self.student.post('/rebuild',data=payload)
        with self.student.session_transaction() as s: s['rebuild_attempt_token']=payload['attempt_token']
        self.assert_preserved(self.student.post('/rebuild',data=payload),payload,409)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM rebuild_attempts').fetchone()[0],1)

    def test_changed_questions_preserves_and_displays_new_questions(self):
        payload=self.submission()
        self.configure([QUESTIONS[0],QUESTIONS[1],'Ahora el plazo se reduce a la mitad.'])
        r=self.student.post('/rebuild',data=payload)
        self.assert_preserved(r,payload,409)
        self.assertIn('Ahora el plazo se reduce',r.get_data(as_text=True))
        self.assertNotEqual(self.fields(r)['config_version'],payload['config_version'])

    def test_empty_or_long_answer_preserved(self):
        payload=self.submission()
        for value in ('','x'*20001):
            with self.subTest(length=len(value)):
                payload['a1']=value
                self.assert_preserved(self.student.post('/rebuild',data=payload),payload,400)

    def test_confirmation_csrf_action_and_token_errors_preserved(self):
        original=self.submission()
        for key,value,status in [('confirmed','',400),('csrf','incorrecto',403),('csrf','inválido',403),('action','otro',400),('attempt_token','',409)]:
            with self.subTest(key=key):
                payload=dict(original); payload[key]=value
                self.assert_preserved(self.student.post('/rebuild',data=payload),payload,status)

    def test_disabled_activity_preserves_answers(self):
        payload=self.submission(); self.configure(enabled=False)
        r=self.student.post('/rebuild',data=payload)
        self.assert_preserved(r,payload,403)
        self.assertIn('<button disabled>',r.get_data(as_text=True))

    def test_changed_activity_never_moves_answers(self):
        payload=self.submission()
        with self.student.session_transaction() as s: s['session_id']=2
        r=self.student.post('/rebuild',data=payload)
        self.assert_preserved(r,payload,409)
        self.assertEqual(self.fields(r)['session_id'],'1')
        self.assertIn('<button disabled>',r.get_data(as_text=True))
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM rebuild_attempts').fetchone()[0],0)

    def test_removed_assignment_preserves_answers(self):
        payload=self.submission()
        with self.student.session_transaction() as s: s.pop('session_id')
        self.assert_preserved(self.student.post('/rebuild',data=payload),payload,403)

    def test_unchanged_config_keeps_version_and_open_form_valid(self):
        payload=self.submission()
        before=tuple(self.conn.execute('SELECT * FROM rebuild_config').fetchone())
        self.configure(); self.configure()
        self.assertEqual(before,tuple(self.conn.execute('SELECT * FROM rebuild_config').fetchone()))
        self.assertEqual(self.student.post('/rebuild',data=payload).status_code,302)
        self.configure(enabled=False)
        self.assertNotEqual(before[3],self.conn.execute('SELECT updated_at FROM rebuild_config').fetchone()[0])

    def test_spanish_http_errors(self):
        for code in (400,403,404,409):
            r=self.teacher.get('/rebuild/test-error/'+str(code))
            self.assertEqual(r.status_code,code)
            self.assertIn('No se pudo completar la solicitud',r.get_data(as_text=True))
        self.assertEqual(self.teacher.get('/ruta-inexistente').status_code,404)

    def test_unknown_url_outside_rebuild_does_not_link_rebuild(self):
        for url in ('/ruta-inexistente','/api/no-existe','/rebuild/no-existe'):
            r=self.teacher.get(url)
            self.assertEqual(r.status_code,404)
            body=r.get_data(as_text=True)
            self.assertNotIn('Volver a Rebuild',body)
            self.assertNotIn('No se pudo completar la solicitud',body)

    def test_dates_configurable_and_utc_storage(self):
        fmt=self.app.jinja_env.filters['rebuild_fecha']
        self.assertEqual(fmt('2026-09-29T00:24:49.061721+00:00'),'28/09/2026 21:24')
        self.app.config['REBUILD_TIMEZONE']='America/Bogota'
        self.assertEqual(fmt('2026-09-29T00:24:49.061721+00:00'),'28/09/2026 19:24')
        self.assertEqual(fmt('2026-09-28T21:24:00',True),'28/09/2026 19:24')
        self.assertEqual(fmt('incorrecta'),'Fecha no disponible')
        self.app.config['REBUILD_TIMEZONE']='No/Existe'
        self.assertTrue(fmt('2026-09-29T00:24:00Z').endswith(' UTC'))

    def test_interval_rendered_with_and_without_delivery(self):
        payload=self.submission(); self.student.post('/rebuild',data=payload)
        self.conn.execute("UPDATE rebuild_attempts SET created_at='2026-09-28T15:00:00+00:00'")
        self.conn.commit()
        url='/rebuild?session_id=1&attempt='+payload['attempt_token']
        self.assertIn('No hay una entrega final registrada',self.teacher.get(url).get_data(as_text=True))
        self.conn.execute("INSERT INTO entregas_finales VALUES(1,'alumno-prueba',10,1,'Entrega intacta','2026-09-16T12:00:00')")
        self.conn.commit()
        body=self.teacher.get(url).get_data(as_text=True)
        self.assertIn('Reconstrucción realizada 12 días después de la entrega.',body)
        self.assertIn('16/09/2026 12:00',body)
        self.assertIn('Entrega intacta',body)

    def test_interval_edge_cases(self):
        start={'t':'2026-09-28T15:00:00+00:00'}
        for end,text in [('2026-09-28T16:00:00Z','1 hora'),('2026-09-28T15:01:00Z','1 minuto'),
                         ('2026-09-28T15:00:10Z','menos de un minuto'),('2026-09-27T15:00:00Z','posterior'),('mal','fecha válida')]:
            self.assertIn(text,delivery_interval(end,start))

    def test_other_students_attempts_not_visible_and_draft_keys_differ(self):
        payload=self.submission(); self.student.post('/rebuild',data=payload)
        first=self.student.get('/rebuild').get_data(as_text=True)
        self.login(self.student,'alumno','otra-persona')
        other=self.student.get('/rebuild').get_data(as_text=True)
        self.assertNotIn(payload['a1'],other)
        key=lambda text:re.search(r'data-draft-key="([^"]+)"',text).group(1)
        self.assertNotEqual(key(first),key(other))

    def test_posted_html_is_escaped(self):
        payload=self.submission(); payload['a0']='</textarea><script>alert(1)</script>'; payload['confirmed']=''
        r=self.student.post('/rebuild',data=payload)
        self.assert_preserved(r,payload,400)
        self.assertNotIn('<script>alert(1)</script>',r.get_data(as_text=True))

    def test_base_anterior_recibe_la_forma_sin_asistencia(self):
        old = sqlite3.connect(':memory:'); old.row_factory = sqlite3.Row
        old.executescript('''
          CREATE TABLE rebuild_config (session_id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0,
            questions TEXT NOT NULL, updated_at TEXT NOT NULL, teacher TEXT NOT NULL);
          CREATE TABLE rebuild_attempts (id TEXT PRIMARY KEY, session_id INTEGER NOT NULL, caso_id INTEGER NOT NULL,
            alumno_id TEXT NOT NULL, questions TEXT NOT NULL, answers TEXT NOT NULL, created_at TEXT NOT NULL,
            config_version TEXT NOT NULL);
          INSERT INTO rebuild_config VALUES(1,1,'["a","b","c"]','v','d');
          INSERT INTO rebuild_attempts VALUES('x',1,10,'e','["a"]','["r"]','2026-01-01','v');
        ''')
        class DB:
            def __enter__(self): return old
            def __exit__(self, kind, *_): old.rollback() if kind else old.commit()
        ensure_schema(DB); ensure_schema(DB)
        for tabla in ('rebuild_config', 'rebuild_attempts'):
            self.assertEqual([r['forma'] for r in old.execute('SELECT forma FROM ' + tabla)], ['sin_asistencia'])
        old.close()

    def test_schema_postgres_translation(self):
        statements=[]
        class Recorder:
            def __enter__(self): return self
            def __exit__(self,*_): pass
            def execute(self,sql): statements.append(sql); return self
            def fetchall(self): return []
        ensure_schema(Recorder)
        self.assertEqual(len(statements),10)  # 4 de base, 2 comprobaciones de «forma» y 4 de la conversación con IA
        for sql in statements:
            translated,params,wants_id=_translate_sql(sql)
            self.assertEqual(translated,sql.strip())
            self.assertFalse(wants_id)

if __name__=='__main__': unittest.main()
