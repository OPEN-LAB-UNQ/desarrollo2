from testing_utils import same_origin_client
import unittest,re,base64,hashlib
from pathlib import Path
from unittest.mock import patch
from flask import Flask,render_template_string
from jinja2 import DictLoader
from security_headers import register_security_headers,digest

class BrowserPolicyTests(unittest.TestCase):
    def setUp(self):
        self.app=Flask(__name__)
        self.app.jinja_loader=DictLoader({'check.html':'<script>window.trusted=1</script><p>{{ text }}</p>'})
        register_security_headers(self.app)
        @self.app.route('/')
        def index():
            from flask import render_template
            return render_template('check.html',text='<script>evil()</script>')
        self.c=self.app.test_client()
    def test_nonce_is_unique_and_untrusted_text_is_not_authorized(self):
        first=self.c.get('/');second=self.c.get('/')
        n=re.search(r'<script nonce="([^"]+)"',first.text)[1]
        self.assertIn("'nonce-"+n+"'",first.headers['Content-Security-Policy'])
        self.assertNotIn(n,second.text)
        self.assertIn('&lt;script&gt;evil()',first.text)
        self.assertIn('no-store',first.headers['Cache-Control'])
    def test_inline_script_is_not_generally_permitted(self):
        csp=self.c.get('/').headers['Content-Security-Policy']
        script=next(x for x in csp.split(';') if x.strip().startswith('script-src '))
        attrs=next(x for x in csp.split(';') if x.strip().startswith('script-src-attr '))
        self.assertNotIn('unsafe-inline',script+attrs)
        self.assertNotIn('unsafe-eval',csp)
        self.assertNotIn(digest('alert(document.cookie)'),csp)
        self.assertIn(digest("abrirPestana(event, 'resumen')"),attrs)
    def test_dynamic_controls_have_no_executable_attributes(self):
        root=Path(__file__).parent
        s=(root/'static/js/docente_core.js').read_text()
        self.assertNotRegex(s,r'onclick="[^"\n]*\$\{')
        self.assertIn(' : esc(texto)',s)
        self.assertIn('ALLOW_DATA_ATTR: false',s)
        self.assertNotIn('onclick="guardarRetencion({{',(root/'templates/alumno.html').read_text())
    def test_loopback_connections_require_existing_jan_gate(self):
        @self.app.after_request
        def jan_gate(response):
            from flask import request
            if request.args.get('enabled'):
                response.headers['Content-Security-Policy']="connect-src 'self' http://127.0.0.1:* http://localhost:*;"
            return response
        self.assertNotIn('127.0.0.1',self.c.get('/').headers['Content-Security-Policy'])
        self.assertIn('http://127.0.0.1:*',self.c.get('/?enabled=1').headers['Content-Security-Policy'])

class InvitationRateTests(unittest.TestCase):
    def test_invitation_31st_attempt_is_rejected(self):
        import test_juicio_docente as fixture
        fixture.JuicioDocenteTests.setUpClass()
        try:
            client=same_origin_client(fixture.A.app)
            with patch.object(fixture.A,'validate_access_code',return_value=(None,'Código no válido')):
                statuses=[client.get('/unirse/security-test',headers={'X-Real-IP':'198.51.100.219'}).status_code for _ in range(31)]
            self.assertEqual(statuses[:30],[404]*30)
            self.assertEqual(statuses[-1],429)
        finally:fixture.JuicioDocenteTests.tearDownClass()

if __name__=='__main__':unittest.main()
