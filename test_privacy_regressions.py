"""Regresiones del 29/11: solo datos ficticios y base temporal, nunca producción."""
from testing_utils import same_origin_client
import os
import tempfile
import unittest
import json
from unittest.mock import patch

os.environ['DESARROLLO2_TESTING'] = '1'
os.environ.pop('DATABASE_URL', None)
_fd, _initial = tempfile.mkstemp(suffix='.db')
os.close(_fd)
os.environ['DESARROLLO2_SQLITE_PATH'] = _initial
import db_backend
db_backend.DATABASE_URL = ''
import app as A
import db, account_auth as auth, privacy, permisos, public_readiness, rebuild
from flask import session


class PrivacyRegressionTests(unittest.TestCase):
    def setUp(self):
        self.old = db.DB_PATH, db_backend.DATABASE_URL
        fd, self.path = tempfile.mkstemp(suffix='.db'); os.close(fd)
        db.DB_PATH, db_backend.DATABASE_URL = self.path, ''
        pg_socket=os.getenv('D2_REGRESSION_PG_SOCKET')
        if pg_socket:
            import psycopg2
            from pathlib import Path
            assert pg_socket.startswith('/tmp/desarrollo2-privacy-pg') and Path(pg_socket).is_dir()
            with psycopg2.connect(host=pg_socket,port=55439,user='postgres',dbname='postgres') as raw:
                with raw.cursor() as c:
                    c.execute('SHOW data_directory');assert c.fetchone()[0]==pg_socket+'/data'
                    c.execute('DROP SCHEMA public CASCADE');c.execute('CREATE SCHEMA public')
            db_backend.DATABASE_URL=f'dbname=postgres user=postgres host={pg_socket} port=55439'
        db.init_db()
        for mod in (auth, privacy, permisos, rebuild, A.juicio_docente, A.hitos, A.lista_curso, A.declaracion_ia):
            mod.ensure_schema(A.DBConn)
        public_readiness.ensure_schema()
        self.ca = db.guardar_caso(None, 'Privado A', '', '', '', '', '', '')
        self.cb = db.guardar_caso(None, 'Compartido B', '', '', '', '', '', '')
        self.peer, self.student = 'peer@example.invalid', 'student@example.invalid'
        self.sa = db.crear_sesion('Actividad A', caso_id=self.ca, descripcion=self.peer, activar=False)
        self.sb = db.crear_sesion('Actividad B', caso_id=self.cb, activar=False)
        self.admin = self.account('admin@example.invalid', 'docente')
        with A.DBConn() as c: permisos.alta_administrador(c, self.admin['id'], 'test')
        self.admin_client = self.client(self.admin, self.sb, self.cb)
        self.acct = self.account(self.student)
        for email, cid, sid in ((self.peer,self.ca,self.sa),(self.peer,self.cb,self.sb),(self.student,self.cb,self.sb)):
            self.assign(email,cid,sid)
        self.student_client = self.client(self.acct, self.sb, self.cb)

    def tearDown(self):
        db.DB_PATH, db_backend.DATABASE_URL = self.old
        os.remove(self.path)

    def account(self, email, role='alumno'):
        with A.DBConn() as c:
            auth.provision(c,email,role,'synthetic-no-password')
            c.execute('UPDATE auth_accounts SET must_change=0 WHERE email=?',(email,))
            return dict(c.execute('SELECT * FROM auth_accounts WHERE email=?',(email,)).fetchone())

    def assign(self,email,cid,sid):
        with A.DBConn() as c:
            c.execute('INSERT INTO estado_alumnos(alumno_id,caso_id,session_id,congelado) VALUES(?,?,?,0)',(email,cid,sid))

    def client(self,account,sid,cid):
        cl=same_origin_client(A.app)
        with A.app.test_request_context('/'):
            with A.DBConn() as c: auth._issue(c,account)
            values=dict(session,privacy_version=privacy.NOTICE_VERSION,session_id=sid,caso_id=cid)
        with cl.session_transaction() as s: s.update(values)
        return cl

    def set_peer(self,email):
        with A.DBConn() as c:
            c.execute('UPDATE estado_alumnos SET evaluando_a=? WHERE alumno_id=? AND session_id=?',(email,self.student,self.sb))

    def test_coevaluation_reads_only_assigned_activity(self):
        self.set_peer(self.peer)
        for cid,sid,text in ((self.ca,self.sa,'PRIVATE_A'),(self.cb,self.sb,'SHARED_B')):
            db.guardar(self.peer,'Alumno','IA',text,espacio='IA',caso_id=cid,session_id=sid)
        r=self.student_client.get('/api/alumno/charla_asignada')
        self.assertEqual(r.status_code,200)
        self.assertNotIn(b'PRIVATE_A',r.data)
        self.assertIn(b'SHARED_B',r.data)

    def test_coevaluation_hides_teacher_chat(self):
        self.set_peer(self.peer)
        db.guardar(self.peer,'Alumno','Canal','TEACHER_CHAT',espacio='Docente',caso_id=self.cb,session_id=self.sb)
        db.guardar(self.peer,'Alumno','IA','AI_DIALOG',espacio='IA',caso_id=self.cb,session_id=self.sb)
        r=self.student_client.get('/api/alumno/charla_asignada')
        self.assertNotIn(b'TEACHER_CHAT',r.data)
        self.assertIn(b'AI_DIALOG',r.data)

    def test_coevaluation_accepts_membership_without_email_in_description(self):
        email='modern@example.invalid';self.assign(email,self.cb,self.sb);self.set_peer(email)
        self.assertEqual(self.student_client.get('/api/alumno/charla_asignada').status_code,200)
        with A.app.test_request_context('/'):
            with A.DBConn() as c: auth._issue(c,self.acct)
            session.update(session_id=self.sb,caso_id=self.cb)
            self.assertTrue(A.handle_evaluar_companero({'feedback':'Devolución de prueba'})['ok'])
        with A.DBConn() as c:
            row=c.execute("SELECT caso_id,session_id FROM mensajes WHERE alumno_id=? AND tipo_evento='coevaluacion'",(email,)).fetchone()
            self.assertEqual((row['caso_id'],row['session_id']),(self.cb,self.sb))

    def test_coevaluation_rejects_peer_removed_from_activity(self):
        self.set_peer(self.peer)
        with A.DBConn() as c:c.execute('DELETE FROM estado_alumnos WHERE alumno_id=? AND session_id=?',(self.peer,self.sb))
        self.assertEqual(self.student_client.get('/api/alumno/charla_asignada').status_code,400)

    def test_removing_teacher_disconnects_every_existing_socket(self):
        co=self.account('co@example.invalid','docente')
        with A.DBConn() as c:permisos.asignar(c,co['id'],self.sa,'codocente','test')
        cl=self.client(co,self.sa,self.ca)
        sockets=[A.socketio.test_client(A.app,flask_test_client=cl) for _ in range(2)]
        self.assertTrue(all(s.is_connected() for s in sockets))
        r=self.admin_client.post('/api/docente/actividad_docentes',json={'accion':'quitar','docente_id':co['id'],'session_id':self.sa})
        self.assertEqual(r.status_code,200)
        self.assertTrue(all(not s.is_connected() for s in sockets))
        self.assertEqual(cl.get(f'/api/docente/historial/{self.peer}?session_id={self.sa}').status_code,403)
        fresh=A.socketio.test_client(A.app,flask_test_client=cl)
        A._emit_docentes('chat_ia_update',{'session_id':self.sa,'msg':'PRIVATE_AFTER_REVOKE'})
        self.assertFalse(any(x['name']=='chat_ia_update' for x in fresh.get_received()))
        fresh.disconnect()

    def test_existing_student_joins_invitation_without_losing_other_course(self):
        public_readiness.save_access_config(self.sa,enabled=True,code='INVITE-A')
        with A.app.test_request_context('/'):
            with A.DBConn() as c: auth._issue(c,self.acct)
            session.update(session_id=self.sb,caso_id=self.cb,pending_activity_code='INVITE-A')
            self.assertEqual(A.complete_account_login().status_code,302)
            self.assertEqual((session['caso_id'],session['session_id']),(self.ca,self.sa))
            self.assertNotIn('pending_activity_code',session)
        with A.DBConn() as c:
            rows=c.execute('SELECT session_id FROM estado_alumnos WHERE alumno_id=?',(self.student,)).fetchall()
        self.assertEqual({r[0] for r in rows},{self.sa,self.sb})

    def test_permission_removal_serializes_with_inflight_connect(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        co=self.account('race@example.invalid','docente')
        with A.DBConn() as c:permisos.asignar(c,co['id'],self.sa,'codocente','test')
        cl=self.client(co,self.sa,self.ca)
        queried,release,removing=Event(),Event(),Event()
        original=permisos.actividades_de
        def delayed(c,account_id):
            result=original(c,account_id)
            if account_id==co['id']:
                queried.set();self.assertTrue(release.wait(5))
            return result
        def remove():
            removing.set()
            return self.admin_client.post('/api/docente/actividad_docentes',json={'accion':'quitar','docente_id':co['id'],'session_id':self.sa})
        with ThreadPoolExecutor(max_workers=2) as pool,patch.object(permisos,'actividades_de',side_effect=delayed):
            connected=pool.submit(A.socketio.test_client,A.app,flask_test_client=cl)
            self.assertTrue(queried.wait(5))
            removed=pool.submit(remove)
            try:
                self.assertTrue(removing.wait(5))
                self.assertFalse(removed.done())
            finally:release.set()
            sock=connected.result(timeout=5)
            self.assertEqual(removed.result(timeout=5).status_code,200)
        self.assertFalse(sock.is_connected())

    def test_invitation_capacity_and_repeat_join(self):
        public_readiness.save_access_config(self.sa,enabled=True,code='INVITE-A',max_participants=2)
        self.assertIsNone(public_readiness.join_activity_by_code(self.student,'INVITE-A')[1])
        self.assertIsNone(public_readiness.join_activity_by_code(self.student,'INVITE-A')[1])
        self.assertIsNotNone(public_readiness.join_activity_by_code('new@example.invalid','INVITE-A')[1])
        self.assertIsNotNone(public_readiness.join_activity_by_code(self.student,'INVALID-CODE')[1])

    def seed_related(self, cid, sid):
        from activity_cleanup import SUBJECT_TABLES
        import lti
        lti.ensure_schema(A.DBConn)
        with A.DBConn() as c:
            for table in SUBJECT_TABLES:
                if table in ('estado_alumnos','cleanup_coevaluaciones_duplicadas'): continue
                values={'alumno_id':self.peer,'caso_id':cid,'session_id':sid}
                for column in c.execute('PRAGMA table_info('+table+')').fetchall():
                    name=column['name']
                    if name not in values and name!='id' and column['notnull'] and column['dflt_value'] is None:
                        values[name]=1 if 'INT' in column['type'].upper() else 'synthetic'
                c.execute('INSERT INTO '+table+'('+','.join(values)+') VALUES('+','.join('?' for _ in values)+')',tuple(values.values()))
            attempt='attempt-'+str(sid)
            c.execute('INSERT INTO rebuild_attempts(id,session_id,caso_id,alumno_id,questions,answers,created_at,config_version) VALUES(?,?,?,?,?,?,?,?)',
                      (attempt,sid,cid,self.peer,'[]','[]','now','v1'))
            c.execute('INSERT INTO rebuild_feedback(id,attempt_id,teacher,feedback,created_at) VALUES(?,?,?,?,?)',
                      ('feedback-'+str(sid),attempt,'teacher','synthetic','now'))
            c.execute('INSERT INTO evaluaciones_coevaluacion(revisor_id,evaluado_id,caso_id,session_id) VALUES(?,?,?,?)',(self.student,self.peer,cid,sid))
            c.execute('INSERT INTO analisis_grupales(caso_id,session_id,reporte_json) VALUES(?,?,?)',(cid,sid,'synthetic'))
            link=c.execute('INSERT INTO lti_links(platform_id,sub,email,role,session_id,updated_at) VALUES(?,?,?,?,?,?)',
                           (1,str(sid),self.peer,'Learner',sid,0)).lastrowid
            c.execute('INSERT INTO lti_scores(link_id,nota,estado,t) VALUES(?,?,?,?)',(link,10,'sent',0))
        db.guardar(self.student,'Evaluacion','Pares','peer feedback',caso_id=cid,session_id=sid,
                   tipo_evento='coevaluacion_enviada',metadatos={'evaluado':self.peer})
        db.guardar('Todos',self.peer,'Grupal','group text',caso_id=cid,session_id=sid)

    def assert_related_deleted(self, cid, sid, other_sid):
        from activity_cleanup import SUBJECT_TABLES
        with A.DBConn() as c:
            for table in SUBJECT_TABLES:
                if table in ('alumnos_visibilidad','cleanup_coevaluaciones_duplicadas'):continue
                self.assertEqual(c.execute('SELECT COUNT(*) FROM '+table+' WHERE session_id=? AND alumno_id=?',(sid,self.peer)).fetchone()[0],0,table)
                self.assertGreater(c.execute('SELECT COUNT(*) FROM '+table+' WHERE session_id=? AND alumno_id=?',(other_sid,self.peer)).fetchone()[0],0,table)
            for table in ('rebuild_attempts','evaluaciones_coevaluacion','analisis_grupales','lti_links'):
                self.assertEqual(c.execute('SELECT COUNT(*) FROM '+table+' WHERE session_id=?',(sid,)).fetchone()[0],0,table)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM rebuild_feedback').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM lti_scores').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM casos WHERE id IN (?,?)',(cid,self.cb)).fetchone()[0],2)

    def test_student_delete_cleans_modules_and_preserves_other_course(self):
        self.seed_related(self.ca,self.sa);self.seed_related(self.cb,self.sb)
        r=self.admin_client.post('/docente/borrar_alumno',json={'alumno_id':self.peer,'session_id':self.sa})
        self.assertEqual(r.status_code,200,r.data)
        self.assert_related_deleted(self.ca,self.sa,self.sb)

    def test_activity_delete_cleans_modules_and_preserves_other_course(self):
        self.seed_related(self.ca,self.sa);self.seed_related(self.cb,self.sb)
        r=self.admin_client.post('/docente/borrar',json={'confirmacion':'BORRAR SESION','session_id':self.sa})
        self.assertEqual(r.status_code,200,r.data)
        self.assert_related_deleted(self.ca,self.sa,self.sb)

    def test_cleanup_rollback_preserves_all_records(self):
        from activity_cleanup import delete_activity_records
        self.seed_related(self.ca,self.sa)
        with self.assertRaises(RuntimeError):
            with A.DBConn() as c:
                delete_activity_records(c,self.ca,self.sa,self.peer)
                raise RuntimeError('synthetic rollback')
        with A.DBConn() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM rebuild_feedback').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM juicio_docente_dialogos').fetchone()[0],1)

    def test_delivery_saved_before_provider_and_retry_is_idempotent(self):
        data={'texto':'Entrega de prueba','submission_id':'synthetic-submission-001'}
        recorrido={'mecanismo':'exploracion_flexible','requiere_fuentes':False,'requiere_declaracion':False}
        def interrupted(*args,**kwargs):
            saved=db.get_entrega_final(self.student,caso_id=self.cb,session_id=self.sb)
            self.assertEqual(saved['contenido_entrega'],data['texto'])
            raise TimeoutError('synthetic provider timeout')
        with patch.object(A,'estado_recorrido_edid',return_value=recorrido),patch.object(A,'completar_ia',side_effect=interrupted):
            first=self.student_client.post('/api/alumno/entregar',json=data)
            second=self.student_client.post('/api/alumno/entregar',json=data)
            self.assertEqual(first.status_code,200,first.data)
            self.assertEqual(second.status_code,200,second.data)
            self.assertEqual(first.json['entrega_id'],second.json['entrega_id'])
            conflict=self.student_client.post('/api/alumno/entregar',json=dict(data,texto='Changed'))
            self.assertEqual(conflict.status_code,409)
        with A.DBConn() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM entregas_finales').fetchone()[0],1)

    def test_late_analysis_does_not_recreate_deleted_submission(self):
        ident=db.guardar_entrega_final(self.peer,'synthetic',[],'','',session_id=self.sa,caso_id=self.ca)
        with A.DBConn() as c:c.execute('DELETE FROM entregas_finales WHERE id=?',(ident,))
        db.actualizar_analisis_entrega(ident,['c'],'process')
        self.assertIsNone(db.get_entrega_final(self.peer,caso_id=self.ca,session_id=self.sa))

    def test_upload_request_limit_is_effective(self):
        recorrido={'mecanismo':'exploracion_flexible','requiere_fuentes':False,'requiere_declaracion':False}
        with patch.object(A,'estado_recorrido_edid',return_value=recorrido):
            r=self.student_client.post('/api/alumno/entregar',data=b'x'*(9*1024*1024+1),content_type='application/json')
        self.assertEqual(r.status_code,413)
        self.assertIn('8 MB',r.json['error'])


class CSRFRegressionTests(unittest.TestCase):
    def setUp(self):
        from flask import Flask, render_template
        from jinja2 import DictLoader
        from csrf_protection import register_csrf
        from security_headers import register_security_headers
        self.app=Flask(__name__);self.app.secret_key='synthetic-test'
        register_security_headers(self.app);register_csrf(self.app)
        self.app.jinja_loader=DictLoader({'form.html':'<form method="POST" action="/write"></form>'})
        self.app.add_url_rule('/write',endpoint='write',view_func=lambda:'saved',methods=['POST'])
        self.app.add_url_rule('/form',endpoint='form',view_func=lambda:render_template('form.html'))
        self.client=self.app.test_client()
        with self.client.session_transaction() as s:s['username']='test@example.invalid'

    def test_external_and_sibling_origins_rejected(self):
        for origin in ('https://attacker.invalid','http://sibling.localhost','null','http://['):
            with self.subTest(origin=origin):
                r=self.client.post('/write',data={'title':'changed'},headers={'Origin':origin})
                self.assertEqual(r.status_code,403)

    def test_same_origin_allowed(self):
        self.assertEqual(self.client.post('/write',data={'title':'changed'},headers={'Origin':'http://localhost'}).status_code,200)

    def test_form_token_required_without_origin(self):
        self.assertEqual(self.client.post('/write',data={'title':'changed'}).status_code,403)
        html=self.client.get('/form').get_data(as_text=True)
        with self.client.session_transaction() as s:token=s['_csrf']
        self.assertIn(token,html)
        self.assertEqual(self.client.post('/write',data={'_csrf':token}).status_code,200)
        self.assertEqual(self.client.post('/write',data={'_csrf':'wrong'}).status_code,403)

    def test_no_origin_cross_site_browser_rejected_even_with_json(self):
        self.assertEqual(self.client.post('/write',json={},headers={'Sec-Fetch-Site':'same-site'}).status_code,403)

    def test_proxy_https_origin(self):
        r=self.client.post('/write',data={},headers={'Origin':'https://localhost','X-Forwarded-Proto':'https'})
        self.assertEqual(r.status_code,200)


if __name__=='__main__': unittest.main()
