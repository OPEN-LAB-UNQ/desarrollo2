"""Protección de mutaciones autenticadas: origen exacto o token de sesión.

JSON y métodos no simples sin cabeceras de navegador permiten clientes API:
un navegador de otro origen necesitaría un preflight CORS, que no se habilita.
"""
import secrets
from urllib.parse import urlsplit
from flask import request, session, jsonify


def register_csrf(app):
    def token():
        if '_csrf' not in session:
            session['_csrf'] = secrets.token_urlsafe(32)
        return session['_csrf']

    @app.context_processor
    def csrf_context():
        return {'csrf_token': token()}

    @app.before_request
    def protect_mutations():
        if request.method not in ('POST','PUT','PATCH','DELETE') or not session.get('username'):
            return None
        # LTI valida el state/nonce y la firma del proveedor, no el origen local.
        if request.endpoint in ('lti_login','lti_launch'):
            return None
        origin = request.headers.get('Origin') or request.headers.get('Referer')
        # Con «Referrer-Policy: no-referrer» el navegador manda «Origin: null» en los formularios
        # comunes, también en los propios: no identifica el origen y la decisión pasa al token.
        opaque = origin == 'null'
        if origin and not opaque:
            try:
                parsed = urlsplit(origin)
            except ValueError:
                return jsonify(error='El origen de la solicitud no es válido.'), 403
            scheme = request.scheme
            if request.remote_addr in ('127.0.0.1','::1'):
                scheme = request.headers.get('X-Forwarded-Proto', scheme)
            if parsed.scheme == scheme and parsed.netloc.lower() == request.host.lower():
                return None
            return jsonify(error='El origen de la solicitud no está autorizado. Volvé a abrir la aplicación.'), 403
        if request.headers.get('Sec-Fetch-Site') in ('cross-site','same-site'):
            return jsonify(error='La solicitud debe hacerse desde esta aplicación.'), 403
        # Estas vistas ya verifican sus propios tokens de formulario.
        if request.endpoint in ('change_password','privacy_acknowledge','rebuild.home'):
            return None
        supplied = request.headers.get('X-CSRF-Token') or (request.form.get('_csrf') if not request.is_json else '')
        expected = session.get('_csrf')
        if expected and supplied and secrets.compare_digest(str(expected), str(supplied)):
            return None
        # Sin cabeceras de origen se admiten clientes API; con origen opaco, solo con token.
        if not opaque and (request.is_json or request.method in ('PUT','PATCH','DELETE')):
            return None
        return jsonify(error='El formulario venció. Actualizá la página y volvé a intentarlo.'), 403
