"""Aviso versionado y constancia de lectura; no es consentimiento para difusión."""
import hashlib
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from flask import abort, redirect, render_template, request, session, url_for
from markupsafe import escape
import modulos
from privacy_retention import meses_conservacion

NOTICE_VERSION = '2026-12-28.1'
NOTICE_PATH = Path(__file__).parent / 'templates' / 'privacidad.html'


def utc_now():
    return datetime.now(timezone.utc).isoformat()


# Datos de la institución que responde por el tratamiento. Los completa quien instala, en el .env.
INSTITUCION = {
    'nombre': ('INSTITUCION_NOMBRE', '[nombre de la institución]'),
    'domicilio': ('INSTITUCION_DOMICILIO', '[domicilio]'),
    'contacto': ('PRIVACIDAD_CONTACTO_NOMBRE', '[persona o área de contacto]'),
    'correo': ('PRIVACIDAD_CONTACTO_CORREO', '[correo de contacto]'),
}


def destino_ia():
    """Servidor de IA configurado, o vacío si es el servicio general de OpenAI."""
    host = urlparse(os.getenv('OPENAI_BASE_URL', '').strip()).hostname or ''
    return '' if host == 'api.openai.com' else host


def institucion():
    datos = {clave: os.getenv(variable, '').strip() for clave, (variable, _) in INSTITUCION.items()}
    incompleta = not all(datos.values())
    datos = {clave: datos[clave] or INSTITUCION[clave][1] for clave in INSTITUCION}
    datos['incompleta'] = incompleta
    return datos


def version_actual():
    """La del texto, más los módulos que la administración dejó distintos de como vienen."""
    sufijo = ','.join(f"{m['clave']}={int(on)}" for m, on in modulos.cambios())
    return NOTICE_VERSION + ('+m.' + sufijo if sufijo else '')


def seccion_modulos():
    """Apartado que se agrega al aviso cuando algún módulo está distinto de como viene."""
    cambios = modulos.cambios()
    if not cambios:
        return ''
    filas = ''.join(f"<li><strong>{escape(m['nombre'])}: {'encendido' if on else 'apagado'}.</strong> "
                    f"{escape(m['que_hace'])} {escape(m['datos'])}"
                    + (' Puede ser de alto riesgo según el Reglamento (UE) 2024/1689.' if on and m['riesgo'] == 'alto' else '')
                    + '</li>' for m, on in cambios)
    return ('<section id="modulos-instalacion"><h2>Módulos de esta instalación</h2><p>La administración cambió estos módulos. '
            'Si este apartado difiere del texto anterior, vale lo que dice aquí.</p><ul>' + filas + '</ul></section>')


def con_modulos(html):
    seccion = seccion_modulos()
    if not seccion:
        return html
    if '</article>' in html:
        antes, despues = html.rsplit('</article>', 1)
        return antes + seccion + '</article>' + despues
    antes, despues = html.rsplit('</main>', 1)
    return antes + seccion + '</main>' + despues


def ensure_schema(db):
    version = version_actual()
    snapshot = NOTICE_PATH.read_text(encoding='utf-8')
    digest = hashlib.sha256(snapshot.encode('utf-8')).hexdigest()
    with db() as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS privacy_notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT, version TEXT NOT NULL UNIQUE,
            sha256 TEXT NOT NULL, template_snapshot TEXT NOT NULL, published_at TEXT NOT NULL)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS privacy_acknowledgments (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, role TEXT NOT NULL,
            notice_version TEXT NOT NULL, acknowledged_at TEXT NOT NULL,
            UNIQUE(username, role, notice_version))''')
        conn.execute('''INSERT INTO privacy_notices(version,sha256,template_snapshot,published_at)
            VALUES(?,?,?,?) ON CONFLICT(version) DO NOTHING''',
            (NOTICE_VERSION, digest, snapshot, utc_now()))
        row = conn.execute('SELECT sha256 FROM privacy_notices WHERE version=?', (NOTICE_VERSION,)).fetchone()
        if row['sha256'] != digest:
            raise RuntimeError('El aviso cambió sin actualizar NOTICE_VERSION')
        if version != NOTICE_VERSION:
            completo = snapshot + seccion_modulos()
            conn.execute('''INSERT INTO privacy_notices(version,sha256,template_snapshot,published_at)
                VALUES(?,?,?,?) ON CONFLICT(version) DO NOTHING''',
                (version, hashlib.sha256(completo.encode('utf-8')).hexdigest(), completo, utc_now()))


def check_ack_form(form):
    token = session.get('privacy_csrf', '')
    return (form.get('privacy_read') == 'yes'
            and form.get('privacy_version') == version_actual() and bool(token)
            and secrets.compare_digest(str(form.get('privacy_csrf', '')), token))


def record_ack(db, username, role):
    if not username or role not in ('alumno', 'docente'):
        raise ValueError('Identificador y rol requeridos')
    version = version_actual()
    with db() as conn:
        conn.execute('''INSERT INTO privacy_acknowledgments
            (username,role,notice_version,acknowledged_at) VALUES(?,?,?,?)
            ON CONFLICT(username,role,notice_version) DO NOTHING''',
            (username, role, version, utc_now()))
    session['privacy_version'] = version


def register_privacy(app, db):
    @app.route('/privacidad/sesion', methods=['GET'])
    def privacy_session_status():
        # No identifica a la persona ni renueva/modifica su sesión. Permite a
        # pestañas restauradas descartar vistas privadas después de salir.
        return {'active': bool(session.get('username')) and session.get('rol') in ('alumno','docente')}

    @app.context_processor
    def privacy_context():
        if request.endpoint in ('login', 'privacidad', 'privacy_acknowledge', 'request_email_access') and 'privacy_csrf' not in session:
            session['privacy_csrf'] = secrets.token_urlsafe(32)
        version = version_actual()
        return {'inst': institucion(), 'destino_ia': destino_ia(), 'conservacion_meses': meses_conservacion(), 'privacy_version': version, 'privacy_csrf': session.get('privacy_csrf', ''),
                'privacy_read_pending': bool(session.get('username'))
                    and session.get('privacy_version') != version}

    @app.route('/privacidad/lectura', methods=['POST'])
    def privacy_acknowledge():
        if not session.get('username') or session.get('rol') not in ('alumno', 'docente'):
            abort(401)
        if not check_ack_form(request.form):
            return con_modulos(render_template('privacidad.html', privacy_error='Revisá el aviso actualizado y confirmá su lectura.')), 400
        try:
            record_ack(db, session['username'], session['rol'])
        except Exception:
            app.logger.error('No se pudo registrar la lectura del aviso de privacidad')
            return con_modulos(render_template('privacidad.html', privacy_error='No se pudo guardar la constancia. Intentá nuevamente.')), 503
        return redirect(url_for('docente' if session['rol'] == 'docente' else 'alumno'))

    @app.after_request
    def private_pages(response):
        if session.get('username') or request.endpoint in ('login', 'logout', 'privacidad', 'privacy_acknowledge', 'privacy_session_status') or request.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store, private'
            response.headers['Pragma'] = 'no-cache'
            response.headers['Expires'] = '0'
        return response
