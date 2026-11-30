"""Pruebas sin datos reales ni importación de app/db de producción."""
import ast
import html
import logging
import re
import sqlite3
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch
from flask import Flask, render_template, request, session, redirect, url_for
import privacy
import privacy_retention as retention

ROOT = Path(__file__).parent


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.conn.row_factory = sqlite3.Row
        conn = self.conn
        class DB:
            def __enter__(self): return conn
            def __exit__(self, kind, *_):
                conn.rollback() if kind else conn.commit()
        self.db = DB
        privacy.ensure_schema(DB)
        self.app = Flask(__name__, template_folder=str(ROOT/'templates'), static_folder=str(ROOT/'static'))
        self.app.config.update(TESTING=True, SECRET_KEY='only-testing')
        privacy.register_privacy(self.app, DB)
        self.app.add_url_rule('/privacidad', 'privacidad', lambda: render_template('privacidad.html'))
        for endpoint in ('alumno','docente','presentacion','resumen','filminas','bitacora','demostracion','metodologia_piloto','privacidad_sitio'):
            self.app.add_url_rule('/'+endpoint, endpoint, lambda: 'OK')
        self.assign = Mock()
        auth=Mock()
        auth.normalize_email=lambda value:(value or '').strip().lower()
        auth.role_for=lambda email:request.form.get('rol','alumno')
        auth.authenticate=lambda email,role,password: (None if role=='docente' else {'email':email,'role':role,'must_change':False})
        auth.revoke=lambda:session.clear()
        auth.establish=lambda account:(session.update(username=account['email'],rol=account['role']) or True)
        def complete():
            self.assign()
            return redirect('/alumno')
        scope = {'app':self.app, 'request':request, 'session':session, 'render_template':render_template,
            'redirect':redirect,'url_for':url_for,'sanitizar':lambda s:html.escape((s or '').strip()),
            '_docente_pw':'test-password','asignar_trabajo_alumno_si_corresponde':self.assign,
            'trabajos_disponibles_alumno':lambda _:True,'DBConn':DB,
            'check_ack_form':privacy.check_ack_form,'record_ack':privacy.record_ack,'logger':logging.getLogger('test'),
            'account_auth':auth,'complete_account_login':complete}
        nodes = [n for n in ast.parse((ROOT/'app.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='login']
        exec(compile(ast.Module(body=nodes,type_ignores=[]),'actual-login','exec'),scope)
        self.client=self.app.test_client()

    def tearDown(self): self.conn.close()

    def fields(self, path='/latam'):
        response=self.client.get(path)
        self.assertEqual(response.status_code,200)
        return {k:html.unescape(v) for k,v in re.findall(r'name="([^"]+)" value="([^"]*)"',response.get_data(as_text=True))}

    def payload(self):
        fields=self.fields()
        fields.update(username='Example@UNQ.edu.ar',rol='alumno',privacy_read='yes')
        return fields

    def test_unchecked_rejected_without_assignment(self):
        p=self.payload();p.pop('privacy_read')
        self.assertEqual(self.client.post('/latam',data=p).status_code,400)
        self.assign.assert_not_called()
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM privacy_acknowledgments').fetchone()[0],0)

    def test_old_version_and_forged_token_rejected(self):
        for field in ('privacy_version','privacy_csrf'):
            p=self.payload();p[field]='invalid'
            self.assertEqual(self.client.post('/latam',data=p).status_code,400)

    def test_success_persists_once_and_does_not_publish_consent(self):
        for _ in range(2):
            self.assertEqual(self.client.post('/latam',data=self.payload()).status_code,302)
        rows=self.conn.execute('SELECT * FROM privacy_acknowledgments').fetchall()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['username'],'example@unq.edu.ar')
        self.assertEqual(rows[0]['notice_version'],privacy.NOTICE_VERSION)
        self.assertEqual(set(rows[0].keys()),{'id','username','role','notice_version','acknowledged_at'})

    def test_wrong_teacher_password_not_recorded(self):
        p=self.payload();p.update(rol='docente',password='wrong')
        self.assertEqual(self.client.post('/latam',data=p).status_code,200)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM privacy_acknowledgments').fetchone()[0],0)
        self.assign.assert_not_called()

    def test_receipt_failure_denies_new_session(self):
        p=self.payload()
        self.conn.execute('DROP TABLE privacy_acknowledgments'); self.conn.commit()
        self.assertEqual(self.client.post('/latam',data=p).status_code,503)
        with self.client.session_transaction() as s: self.assertNotIn('username',s)

    def test_existing_session_acknowledgment(self):
        with self.client.session_transaction() as s: s.update(username='existing',rol='alumno')
        p=self.fields('/privacidad');p['privacy_read']='yes'
        self.assertEqual(self.client.post('/privacidad/lectura',data=p).status_code,302)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM privacy_acknowledgments').fetchone()[0],1)

    def test_acknowledgment_requires_session_and_csrf(self):
        self.assertEqual(self.client.post('/privacidad/lectura').status_code,401)
        with self.client.session_transaction() as s: s.update(username='existing',rol='alumno')
        self.assertEqual(self.client.post('/privacidad/lectura').status_code,400)

    def test_notice_immutable_and_idempotent(self):
        privacy.ensure_schema(self.db)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM privacy_notices').fetchone()[0],1)
        with patch.object(privacy,'NOTICE_PATH') as path:
            path.read_text.return_value='changed without version'
            with self.assertRaises(RuntimeError): privacy.ensure_schema(self.db)

    def test_privacy_and_login_no_cache(self):
        for path in ('/latam','/privacidad'):
            response=self.client.get(path)
            self.assertEqual(response.status_code,200)
            self.assertIn('no-store',response.headers['Cache-Control'])


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(':memory:');self.conn.row_factory=sqlite3.Row
        self.conn.executescript('''
          CREATE TABLE sesiones_actividad(id INTEGER PRIMARY KEY,activa INTEGER);
          INSERT INTO sesiones_actividad VALUES(1,0),(2,1);
          CREATE TABLE mensajes(id INTEGER PRIMARY KEY,session_id INTEGER,t TEXT,mensaje TEXT);
          CREATE TABLE eventos_pedagogicos(id INTEGER PRIMARY KEY,session_id INTEGER,t TEXT,detalle TEXT);
          CREATE TABLE analisis_grupales(id INTEGER PRIMARY KEY,session_id INTEGER,t TEXT,reporte_json TEXT);
          CREATE TABLE juicio_docente_dialogos(id INTEGER PRIMARY KEY,session_id INTEGER,t TEXT,mensaje TEXT);
          CREATE TABLE hitos_dialogo(id INTEGER PRIMARY KEY,session_id INTEGER,t TEXT,motivo TEXT);
          CREATE TABLE hitos_aprendizaje(id INTEGER PRIMARY KEY,session_id INTEGER,t TEXT,ayudo TEXT);
          CREATE TABLE lista_evidencias(id INTEGER PRIMARY KEY,session_id INTEGER,t TEXT,payload_json TEXT);
          CREATE TABLE evidencias_aprendizaje(id INTEGER PRIMARY KEY,session_id INTEGER,produccion_inicial TEXT,produccion_inicial_t TEXT,reflexion_metacognitiva TEXT);
          CREATE TABLE entregas_finales(id INTEGER PRIMARY KEY,session_id INTEGER,t TEXT,contenido TEXT);
          CREATE TABLE evaluaciones_docentes(id INTEGER PRIMARY KEY,session_id INTEGER,actualizado_en TEXT,estado TEXT,nota INTEGER,devolucion TEXT);
          INSERT INTO mensajes VALUES(1,1,'2024-12-01T10:00:00','ficticio'),(2,2,'2024-12-01T10:00:00','otro curso');
          INSERT INTO eventos_pedagogicos VALUES(1,1,'2024-12-01T10:00:00','ficticio');
          INSERT INTO analisis_grupales VALUES(1,1,'2024-12-01T10:00:00','{}');
          INSERT INTO evidencias_aprendizaje VALUES(1,1,'borrador','2024-12-01T10:00:00','reflexion protegida');
          INSERT INTO entregas_finales VALUES(1,1,'2024-12-01T11:00:00','final protegido');
          INSERT INTO evaluaciones_docentes VALUES(1,1,'2024-12-02T10:00:00','cerrada',8,'devolucion protegida');
        ''')
        conn=self.conn
        class DB:
            def __enter__(self):return conn
            def __exit__(self,kind,*_):conn.rollback() if kind else conn.commit()
        self.db=DB
        retention.ensure_schema(DB)
        self.now=datetime(2026,9,30,tzinfo=timezone.utc)

    def tearDown(self):self.conn.close()

    def register(self,**kwargs):
        retention.register_close(self.conn,1,'2024-12-31T23:59:59-03:00','cierre académico confirmado','operador',now=self.now,**kwargs)
        self.conn.commit()

    def test_no_inferred_closure(self):
        self.assertEqual(retention.plan(self.conn,1,self.now)['blockers'],['sin_cierre_documentado'])

    def test_calendar_year_handles_leap_day(self):
        self.assertEqual(retention.after_one_year(retention.parse_time('2024-02-29T12:00:00Z')).date().isoformat(),'2025-02-28')

    def test_hold_prevents_deletion(self):
        self.register(hold_reason='revisión de nota')
        self.assertFalse(retention.plan(self.conn,1,self.now)['eligible'])

    def test_recent_closure_is_not_due(self):
        retention.register_close(self.conn,1,'2026-01-01T00:00:00Z','cierre','operador',now=self.now)
        self.assertIn('plazo_no_cumplido',retention.plan(self.conn,1,self.now)['blockers'])

    def test_future_closure_rejected(self):
        with self.assertRaises(ValueError):retention.register_close(self.conn,1,'2030-01-01','cierre','operador',now=self.now)

    def test_pending_grade_blocks(self):
        self.register();self.conn.execute("UPDATE evaluaciones_docentes SET estado='borrador'")
        self.assertIn('evaluaciones_pendientes',retention.plan(self.conn,1,self.now)['blockers'])

    def test_new_activity_and_invalid_timestamp_block(self):
        self.register()
        for stamp in ('2026-01-01',None,'bad'):
            self.conn.execute('UPDATE mensajes SET t=? WHERE id=1',(stamp,))
            self.assertFalse(retention.plan(self.conn,1,self.now)['eligible'])

    def test_open_activity_blocks(self):
        self.register();self.conn.execute('UPDATE sesiones_actividad SET activa=1 WHERE id=1')
        self.assertIn('actividad_abierta_o_inexistente',retention.plan(self.conn,1,self.now)['blockers'])

    def test_changed_plan_blocks(self):
        self.register();p=retention.plan(self.conn,1,self.now)
        self.conn.execute("UPDATE mensajes SET mensaje='edición posterior' WHERE id=1");self.conn.commit()
        with self.assertRaises(ValueError):
            with self.db() as conn:retention.apply_plan(conn,1,p['plan_sha256'],'operador','copia',self.now)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM mensajes').fetchone()[0],2)

    def test_purge_preserves_final_grade_reflection_and_other_course(self):
        self.register();p=retention.plan(self.conn,1,self.now)
        self.assertTrue(p['eligible'])
        with self.db() as conn:retention.apply_plan(conn,1,p['plan_sha256'],'operador','copia',self.now)
        self.assertEqual(self.conn.execute('SELECT session_id FROM mensajes').fetchone()[0],2)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM entregas_finales').fetchone()[0],1)
        self.assertEqual(self.conn.execute('SELECT nota FROM evaluaciones_docentes').fetchone()[0],8)
        evidence=self.conn.execute('SELECT * FROM evidencias_aprendizaje').fetchone()
        self.assertIsNone(evidence['produccion_inicial'])
        self.assertEqual(evidence['reflexion_metacognitiva'],'reflexion protegida')
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM privacy_purge_audit').fetchone()[0],1)
        self.assertFalse(retention.plan(self.conn,1,self.now)['eligible'])


if __name__=='__main__':unittest.main()
