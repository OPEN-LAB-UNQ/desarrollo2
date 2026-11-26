import os
import unittest
from unittest.mock import patch, MagicMock
from flask import session
import account_auth as auth
import email_access as mail
import privacy
from test_account_auth import AccountTests, AccountPostgresTests

class EmailTests(AccountTests):
    def setUp(self):
        super().setUp()
        if hasattr(self.c, '_conn'):
            self.c._conn.set_client_encoding('UTF8')
        privacy.ensure_schema(self.db)
        self.app.view_functions.pop('privacy_session_status', None)
        privacy.register_privacy(self.app, self.db)
        self.flag = patch.dict(os.environ, {'EMAIL_ACCESS_ENABLED': '1'})
        self.flag.start()
        self.addCleanup(self.flag.stop)
        # Estudiante cargado por el equipo: sin invitación, el enlace solo llega a cuentas existentes.
        auth.provision(self.c, 'student@example.invalid', 'alumno', self.encoded)
        self.c.commit()

    # Mantener la regresión heredada separada: las pruebas de este modo no
    # pueden activar cuentas con el bootstrap histórico.
    def account(self, *args, **kwargs):
        with patch.dict(os.environ, {'EMAIL_ACCESS_ENABLED': '0'}):
            return super().account(*args, **kwargs)

    def request_link(self, email='student@example.invalid', role='alumno'):
        self.client.get('/cuenta/acceso')
        with self.client.session_transaction() as s: csrf=s['privacy_csrf']
        return self.client.post('/cuenta/acceso', data=dict(username=email, rol=role,
            privacy_csrf=csrf, privacy_version=privacy.NOTICE_VERSION, privacy_read='yes'))

    def token(self, email='student@example.invalid', role='alumno'):
        with patch.object(mail, 'send_link') as send:
            self.assertEqual(self.request_link(email, role).status_code, 200)
            self.assertEqual(send.call_count, 1)
            return send.call_args[0][2]

    def redeem_link(self, token, password='Mi acceso por correo 2026'):
        self.client.get('/cuenta/enlace')
        with self.client.session_transaction() as s: csrf=s['email_access_csrf']
        return self.client.post('/cuenta/enlace', data=dict(token=token, csrf=csrf,
            new_password=password, confirm_password=password))

    def test_no_mail_on_page_views(self):
        with patch.object(mail, 'send_link') as send:
            for path in ('/cuenta/acceso','/cuenta/enlace'):
                r=self.client.get(path)
                self.assertEqual(r.status_code,200)
                self.assertIn('no-store',r.headers['Cache-Control'])
            send.assert_not_called()

    def test_redeem_once_and_bootstrap_disabled(self):
        with self.app.test_request_context('/'):
            self.assertIsNone(auth.authenticate('teacher@example.invalid','docente','initial-test-only'))
            self.assertIsNone(auth.authenticate('new@example.invalid','alumno','initial-test-only'))
        token=self.token()
        row=self.c.execute('SELECT * FROM auth_email_tokens').fetchone()
        self.assertNotEqual(row['token_hash'],token)
        self.assertEqual(self.client.get('/cuenta/enlace').status_code,200)
        self.assertEqual(self.redeem_link(token).status_code,302)
        self.assertEqual(self.redeem_link(token).status_code,400)
        with self.app.test_request_context('/'):
            self.assertIsNotNone(auth.authenticate('student@example.invalid','alumno','Mi acceso por correo 2026'))
        self.assertEqual(self.client.get('/api/private').status_code,401)

    def test_teacher_permissions_and_disabled_account(self):
        with patch.object(mail,'send_link') as send, patch.dict(os.environ,{'EMAIL_ACCESS_ALTA_ABIERTA':'1'}):
            # Elegir «docente» ya no cuenta: con el alta abierta, un correo sin cuenta recibe el enlace de estudiante.
            a=self.request_link('unknown@example.invalid','docente')
            self.assertEqual(send.call_count,1)
            self.assertEqual(send.call_args[0][1],'alumno')
            send.reset_mock()
            self.c.execute('UPDATE auth_accounts SET enabled=0 WHERE role=?',('docente',));self.c.commit()
            b=self.request_link('teacher@example.invalid','docente')
            send.assert_not_called()
            self.assertEqual(a.data,b.data)

    def test_authorized_teacher_can_recover(self):
        token=self.token('teacher@example.invalid','docente')
        self.assertEqual(self.redeem_link(token).status_code,302)
        self.assertIsNotNone(self.account('teacher@example.invalid','docente','Mi acceso por correo 2026'))

    def test_unknown_email_without_invitation_is_not_stored_or_mailed(self):
        # Caso real (06/11/2026): programas automáticos daban de alta correos de terceros desde este formulario
        # y la casilla del proyecto les mandaba el enlace (181 correos a 159 cuentas que nunca se usaron).
        with patch.object(mail,'send_link') as send:
            known=self.request_link()
            unknown=self.request_link('stranger@example.invalid')
        self.assertEqual(send.call_count,1)
        self.assertEqual(send.call_args[0][0],'student@example.invalid')
        self.assertEqual((known.status_code,known.data),(unknown.status_code,unknown.data))
        self.assertIsNone(self.c.execute('SELECT 1 FROM auth_accounts WHERE email=?',('stranger@example.invalid',)).fetchone())
        self.assertEqual(self.c.execute('SELECT count(*) FROM auth_email_tokens').fetchone()[0],1)

    def test_open_signup_only_when_configured_and_capped_per_day(self):
        with patch.dict(os.environ,{'EMAIL_ACCESS_ALTA_ABIERTA':'1','EMAIL_ACCESS_ALTA_IP_LIMIT':'2'}), patch.object(mail,'send_link') as send:
            for n in range(3):
                self.assertEqual(self.request_link(f'new{n}@example.invalid').status_code,200)
            # Las cuentas existentes siguen recibiendo su enlace aunque se haya llegado al tope de altas.
            self.request_link()
        self.assertEqual([c[0][0] for c in send.call_args_list],['new0@example.invalid','new1@example.invalid','student@example.invalid'])
        self.assertEqual(self.c.execute("SELECT count(*) FROM auth_accounts WHERE email LIKE 'new%'").fetchone()[0],2)

    def test_honeypot_discards_without_writing(self):
        self.assertIn(b'name="sitio_web"',self.client.get('/cuenta/acceso').data)
        with patch.object(mail,'send_link') as send:
            normal=self.request_link()
            send.reset_mock()
            self.client.get('/cuenta/acceso')
            with self.client.session_transaction() as s: csrf=s['privacy_csrf']
            trap=self.client.post('/cuenta/acceso',data=dict(username='student@example.invalid',sitio_web='https://spam.example',
                privacy_csrf=csrf,privacy_version=privacy.NOTICE_VERSION,privacy_read='yes'))
        send.assert_not_called()
        self.assertEqual((trap.status_code,trap.data),(normal.status_code,normal.data))
        self.assertEqual(self.c.execute('SELECT count(*) FROM auth_email_tokens').fetchone()[0],1)

    def test_csrf_and_limits(self):
        with patch.object(mail,'send_link') as send:
            self.assertEqual(self.client.post('/cuenta/acceso',data=dict(username='student@example.invalid',rol='alumno')).status_code,400)
            send.assert_not_called()
            for _ in range(4): self.request_link()
            self.assertEqual(send.call_count,3)

    def test_expired_disabled_and_changed_password(self):
        token=self.token()
        self.c.execute('UPDATE auth_email_tokens SET expires_at=0');self.c.commit()
        self.assertEqual(self.redeem_link(token).status_code,400)
        token=self.token()
        self.c.execute('UPDATE auth_accounts SET enabled=0 WHERE role=?',('alumno',));self.c.commit()
        self.assertEqual(self.redeem_link(token).status_code,400)
        self.c.execute('UPDATE auth_accounts SET enabled=1,password_hash=? WHERE role=?',('changed','alumno'));self.c.commit()
        self.assertEqual(self.redeem_link(token).status_code,400)

    def test_failed_send_removes_only_new_token(self):
        old=self.token()
        with patch.object(mail,'send_link',side_effect=RuntimeError('private SMTP info')):
            self.assertEqual(self.request_link().status_code,200)
        self.assertEqual(self.c.execute('SELECT count(*) FROM auth_email_tokens').fetchone()[0],1)
        self.assertEqual(self.redeem_link(old).status_code,302)

    def test_reset_revokes_sessions_and_other_links(self):
        a=self.account();other=self.app.test_client();self.start(other,a)
        first=self.token();second=self.token()
        self.assertEqual(self.redeem_link(first).status_code,302)
        self.assertEqual(other.get('/api/private').status_code,401)
        self.assertEqual(self.redeem_link(second).status_code,400)

    def test_link_csrf_and_password_validation(self):
        token=self.token()
        self.assertEqual(self.redeem_link(token,'short').status_code,400)
        self.assertEqual(self.client.post('/cuenta/enlace',data=dict(token=token,new_password='Una clave larga 2026',confirm_password='Una clave larga 2026')).status_code,400)
        self.assertEqual(self.redeem_link(token).status_code,302)

    def test_mail_body_no_password_or_identity_history(self):
        fake=MagicMock()
        with patch.object(mail,'smtp_connection',return_value=fake), patch.object(mail,'mail_settings',return_value=('host',587,'user','secret','sender@example.invalid')):
            mail.send_link('student@example.invalid','alumno','test-token')
        msg=fake.__enter__.return_value.send_message.call_args[0][0]
        self.assertIn('/cuenta/enlace#token=test-token',msg.get_content())
        self.assertNotIn('initial-test-only',msg.get_content())
        self.assertEqual(msg['To'],'student@example.invalid')

# Evitar repetir en esta clase las pruebas del modo bootstrap heredado.
for name in list(AccountTests.__dict__):
    if name.startswith('test_') and name not in EmailTests.__dict__:
        setattr(EmailTests,name,None)

@unittest.skipUnless(os.getenv('PRIVACY_TEST_PG_SOCKET'),'Requiere PostgreSQL temporal')
class EmailPostgresTests(EmailTests):
    make_connection=AccountPostgresTests.make_connection

if __name__=='__main__': unittest.main()
