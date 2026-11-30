"""Formularios comunes del navegador: con «Referrer-Policy: no-referrer» llegan con «Origin: null»."""
import re
import unittest
from pathlib import Path

from flask import Flask
from jinja2 import Environment

from csrf_protection import register_csrf
from security_headers import ScriptNonce

TOKEN = 'token-de-prueba'


class FormulariosPropiosTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config.update(SECRET_KEY='prueba', TESTING=True)
        register_csrf(app)
        for ruta, nombre in (('/guardar', 'guardar'), ('/clave', 'change_password'),
                             ('/aviso', 'privacy_acknowledge'), ('/rebuild', 'rebuild.home')):
            app.add_url_rule(ruta, nombre, lambda: 'ok', methods=['POST', 'PUT'])
        self.client = app.test_client()
        with self.client.session_transaction() as s:
            s['username'] = 'docente@prueba.invalid'
            s['_csrf'] = TOKEN

    def enviar(self, ruta='/guardar', origin='null', site='same-origin', token=TOKEN, json=False, metodo='post'):
        headers = {}
        if origin is not None:
            headers['Origin'] = origin
        if site is not None:
            headers['Sec-Fetch-Site'] = site
        datos = {'_csrf': token} if token else {}
        cuerpo = {'json': {}} if json else {'data': datos}
        return getattr(self.client, metodo)(ruta, headers=headers, **cuerpo).status_code

    def test_formulario_propio_con_origen_nulo_y_token(self):
        self.assertEqual(self.enviar(), 200)
        self.assertEqual(self.enviar(site=None), 200)

    def test_vistas_con_token_propio(self):
        for ruta in ('/clave', '/aviso', '/rebuild'):
            self.assertEqual(self.enviar(ruta, token=None), 200, ruta)

    def test_origen_nulo_sin_token_valido(self):
        for token in (None, 'otro'):
            self.assertEqual(self.enviar(token=token), 403)
            self.assertEqual(self.enviar(token=token, site=None), 403)
        self.assertEqual(self.enviar(token=None, json=True), 403)
        self.assertEqual(self.enviar(token=None, metodo='put'), 403)

    def test_origen_nulo_desde_otro_sitio(self):
        for site in ('cross-site', 'same-site'):
            for ruta in ('/guardar', '/clave', '/aviso', '/rebuild'):
                self.assertEqual(self.enviar(ruta, site=site), 403, (ruta, site))

    def test_otro_origen_sigue_rechazado(self):
        self.assertEqual(self.enviar(origin='https://ajeno.invalid', site='cross-site'), 403)
        self.assertEqual(self.enviar(origin='https://ajeno.invalid', site=None), 403)

    def test_mismo_origen_y_clientes_sin_cabeceras(self):
        self.assertEqual(self.enviar(origin='http://localhost', token=None), 200)
        self.assertEqual(self.enviar(origin=None, site=None, token=None, json=True), 200)
        self.assertEqual(self.enviar(origin=None, site=None, token=None), 403)

    def test_todo_formulario_post_de_las_plantillas_recibe_el_token(self):
        env = Environment()
        revisados = 0
        for plantilla in Path(__file__).parent.joinpath('templates').glob('*.html'):
            fuente = plantilla.read_text(encoding='utf-8')
            formularios = [f for f in re.findall(r'<form\b[^>]*>', fuente, re.I)
                           if re.search(r'\bmethod\s*=\s*["\']?post', f, re.I)]
            resultado = ScriptNonce(env).preprocess(fuente, plantilla.name)
            self.assertEqual(resultado.count('name="_csrf"'), fuente.count('name="_csrf"') + len(formularios), plantilla.name)
            revisados += len(formularios)
        self.assertGreater(revisados, 10)


if __name__ == '__main__':
    unittest.main()
