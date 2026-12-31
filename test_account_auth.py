import sqlite3
import os
import secrets
import unittest
from pathlib import Path
from unittest.mock import patch
from flask import Flask, session, jsonify
import account_auth as auth

class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.encoded=auth.password_hash('initial-test-only')
    def make_connection(self):
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
        return c
    def setUp(self):
        self.c=self.make_connection()
        conn=self.c
        class DB:
            def __enter__(self): return conn
            def __exit__(self,kind,*args):
                conn.rollback() if kind else conn.commit()
        self.db=DB
        auth.ensure_schema(DB)
        self.c.execute('INSERT INTO auth_bootstrap(id,password_hash) VALUES(1,?)',(self.encoded,))
        auth.provision(self.c,'teacher@example.invalid','docente',self.encoded)
        auth.provision(self.c,'student@example.invalid','alumno',self.encoded)
        self.c.commit()
        self.app=Flask(__name__,template_folder=str(Path(__file__).parent/'templates'))
        self.app.config.update(TESTING=True,SECRET_KEY='test-only')
        auth.register(self.app,DB,lambda:'ready')
        self.app.add_url_rule('/','login',lambda:'login')
        self.app.add_url_rule('/logout','logout',lambda:(auth.revoke() or 'bye'))
        self.app.add_url_rule('/privacidad','privacidad',lambda:'privacy')
        self.app.add_url_rule('/private','private',lambda:'private')
        self.app.add_url_rule('/api/private','api_private',lambda:jsonify(ok=True))
        self.app.add_url_rule('/privacidad/sesion','privacy_session_status',lambda:jsonify(active=bool(session.get('username'))))
        self.client=self.app.test_client()
    def tearDown(self): self.c.close()
    def account(self,email='student@example.invalid',role='alumno',password='initial-test-only'):
        with self.app.test_request_context('/'):
            return auth.authenticate(email,role,password)
    def start(self,client,account):
        with self.app.test_request_context('/'):
            assert auth.establish(account)
            state=dict(session)
        with client.session_transaction() as s: s.update(state)
        return state
    def change(self,new='Una frase diferente 2026'):
        self.client.get('/cuenta/clave')
        with self.client.session_transaction() as s: token=s['account_csrf']
        return self.client.post('/cuenta/clave',data=dict(csrf=token,current_password='initial-test-only',new_password=new,confirm_password=new))
    def test_email_and_role(self):
        self.assertEqual(auth.normalize_email(' Teacher@Example.Invalid '),'teacher@example.invalid')
        self.assertIsNone(auth.normalize_email('maxi'))
        self.assertIsNone(self.account(role='docente'))
        self.assertIsNone(self.account(password='wrong'))
        self.assertIsNotNone(self.account('teacher@example.invalid','docente'))
    def test_no_account_is_born_with_the_shared_password(self):
        self.assertIsNone(self.account('nuevo@example.invalid'))
        self.assertIsNone(self.c.execute('SELECT 1 FROM auth_accounts WHERE email=?',('nuevo@example.invalid',)).fetchone())
    def test_initial_password_guard_all_routes(self):
        a=self.account();self.start(self.client,a)
        self.assertIn('/cuenta/clave',self.client.get('/private').location)
        self.assertEqual(self.client.get('/api/private').status_code,403)
        self.assertEqual(self.change().status_code,200)
        self.assertEqual(self.client.get('/private').data,b'private')
        self.assertIsNone(self.account())
        self.assertIsNotNone(self.account(password='Una frase diferente 2026'))
    def test_no_initial_password_in_public_form(self):
        text=(Path(__file__).parent/'templates/login.html').read_text()
        # El formulario publico no trae ninguna clave precargada.
        self.assertNotRegex(text,r'type="password"[^>]*\svalue="[^"]')
        self.assertIn('type="email"',text)
    def test_csrf_and_weak_password(self):
        self.start(self.client,self.account())
        self.assertNotEqual(self.client.post('/cuenta/clave',data={}).data,b'ready')
        self.assertNotEqual(self.change('short').data,b'ready')
        self.assertNotEqual(self.change('initial-test-only').data,b'ready')
        self.assertEqual(self.c.execute('SELECT must_change FROM auth_accounts WHERE role=?',('alumno',)).fetchone()[0],1)
    def test_other_sessions_revoked_after_change(self):
        a=self.account();second=self.app.test_client()
        self.start(self.client,a);self.start(second,a)
        self.change()
        self.assertEqual(second.get('/privacidad/sesion').json,{'active':False})
    def test_legacy_cookie_and_logout_replay(self):
        with self.client.session_transaction() as s: s.update(username='teacher@example.invalid',rol='docente')
        self.assertEqual(self.client.get('/api/private').status_code,401)
        a=self.account();state=self.start(self.client,a)
        self.client.get('/logout')
        with self.client.session_transaction() as s: s.update(state)
        self.assertEqual(self.client.get('/api/private').status_code,401)
    def test_throttle(self):
        for _ in range(10): self.assertIsNone(self.account(password='wrong'))
        self.assertIsNone(self.account())
    def test_stale_authentication_cannot_issue_session(self):
        a=self.account()
        self.c.execute('UPDATE auth_accounts SET password_hash=? WHERE id=?',('changed',a['id']));self.c.commit()
        with self.app.test_request_context('/'):
            self.assertFalse(auth.establish(a))
            self.assertNotIn('auth_token',session)
    def test_expired_and_disabled(self):
        a=self.account();self.start(self.client,a)
        self.c.execute('UPDATE auth_sessions SET expires_at=0');self.c.commit()
        self.assertEqual(self.client.get('/api/private').status_code,401)
        self.c.execute('UPDATE auth_accounts SET enabled=0 WHERE id=?',(a['id'],));self.c.commit()
        self.assertIsNone(self.account())
    def test_websocket_needs_password_change_and_revokes(self):
        socket=auth.AccountSocketIO(self.app,async_mode='threading')
        @socket.on('connect')
        def connect(): return None
        @socket.on('ping_auth')
        def ping_auth(): return {'ok':True}
        anonymous=socket.test_client(self.app,flask_test_client=self.client)
        self.assertFalse(anonymous.is_connected())
        a=self.account();self.start(self.client,a)
        pending=socket.test_client(self.app,flask_test_client=self.client)
        self.assertFalse(pending.is_connected())
        self.change()
        valid=socket.test_client(self.app,flask_test_client=self.client)
        self.assertTrue(valid.is_connected())
        self.assertEqual(valid.emit('ping_auth',callback=True),{'ok':True})
        self.client.get('/logout')
        self.assertFalse(valid.is_connected())
    def test_idle_websocket_is_disconnected_at_expiry(self):
        socket=auth.AccountSocketIO(self.app,async_mode='threading')
        @socket.on('connect')
        def connect(): return None
        a=self.account();self.start(self.client,a);self.change()
        valid=socket.test_client(self.app,flask_test_client=self.client)
        self.assertTrue(valid.is_connected())
        socket._expire_connections(now=10**12)
        self.assertFalse(valid.is_connected())

@unittest.skipUnless(os.getenv('PRIVACY_TEST_PG_SOCKET'),'Requiere PostgreSQL temporal')
class AccountPostgresTests(AccountTests):
    def make_connection(self):
        import psycopg2
        from db_backend import PgConnectionCompat
        socket=os.environ['PRIVACY_TEST_PG_SOCKET']
        assert socket.startswith('/tmp/desarrollo2-privacy-pg')
        raw=psycopg2.connect(host=socket,port=55439,user='postgres',dbname='postgres')
        raw.autocommit=True
        with raw.cursor() as c:
            c.execute('SHOW data_directory');assert c.fetchone()[0]==socket+'/data'
            schema='auth_test_'+secrets.token_hex(8)
            c.execute('CREATE SCHEMA '+schema)
            c.execute('SET search_path TO '+schema)
        raw.autocommit=False
        return PgConnectionCompat(raw)

if __name__=='__main__': unittest.main()
