"""Pruebas sin importar app/db ni tocar datos reales."""
import ast
import hashlib
import json
import unittest
from pathlib import Path
from flask import Flask, session
import test_privacy

ROOT=Path(__file__).parent

class BrowserPrivacyTests(test_privacy.PrivacyTests):
    def test_session_status_does_not_identify_or_create_cookie(self):
        response=self.client.get('/privacidad/sesion')
        self.assertEqual(response.json,{'active':False})
        self.assertNotIn('Set-Cookie',response.headers)
        self.assertIn('no-store',response.headers['Cache-Control'])
        self.client.post('/latam',data=self.payload())
        response=self.client.get('/privacidad/sesion')
        self.assertEqual(response.json,{'active':True})
        self.assertNotIn('example',response.get_data(as_text=True))

    def test_effective_cookie_flags_in_production_configuration(self):
        tree=ast.parse((ROOT/'app.py').read_text())
        nodes=[n for n in tree.body if isinstance(n,ast.Assign) and any('SESSION_COOKIE_' in ast.unparse(t) for t in n.targets)]
        import os
        from unittest.mock import patch
        with patch.dict(os.environ,{},clear=True):
            exec(compile(ast.Module(body=nodes,type_ignores=[]),'cookie-settings','exec'),{'app':self.app,'os':os})
        response=self.client.get('/latam',base_url='https://localhost')
        cookie=response.headers['Set-Cookie']
        for flag in ('HttpOnly','SameSite=Lax','Secure'):self.assertIn(flag,cookie)
        self.assertNotIn('Domain=',cookie)

    def test_csp_no_remote_cdn_and_no_referrer(self):
        tree=ast.parse((ROOT/'app.py').read_text())
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='aplicar_headers_seguridad')
        exec(compile(ast.Module(body=[node],type_ignores=[]),'security-headers','exec'),{'app':self.app})
        response=self.client.get('/latam')
        self.assertEqual(response.headers['Referrer-Policy'],'no-referrer')
        csp=response.headers['Content-Security-Policy']
        self.assertIn("connect-src 'self'",csp)
        self.assertNotIn('https:',csp)

    def test_api_is_private_even_for_expired_session(self):
        self.app.add_url_rule('/api/private-example',endpoint='private_example',view_func=lambda:('Forbidden',403))
        response=self.client.get('/api/private-example')
        self.assertEqual(response.status_code,403)
        self.assertIn('no-store',response.headers['Cache-Control'])

class LocalResourcesTests(unittest.TestCase):
    def test_no_remote_script_or_font(self):
        for name in ('alumno.html','docente.html'):
            text=(ROOT/'templates'/name).read_text()
            self.assertNotIn('<script src="https://',text)
            self.assertIn('_browser_privacy.html',text)
        self.assertNotIn('fonts.googleapis',(ROOT/'static/style.css').read_text())

    def test_downloaded_assets_match_manifest(self):
        folder=ROOT/'static/vendor'
        manifest=json.loads((folder/'manifest.json').read_text())
        self.assertEqual(len(manifest),18)
        for entry in manifest:
            data=(folder/entry['file']).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(),entry['sha256'])

if __name__=='__main__':unittest.main()
