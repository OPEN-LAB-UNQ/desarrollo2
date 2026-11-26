"""Aviso versionado y constancia de lectura; no es consentimiento para difusión."""
import hashlib
import secrets
from datetime import datetime, timezone
from pathlib import Path
from flask import abort, redirect, render_template, request, session, url_for

NOTICE_VERSION = '2026-11-21.1'
NOTICE_PATH = Path(__file__).parent / 'templates' / 'privacidad.html'


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def ensure_schema(db):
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


def check_ack_form(form):
    token = session.get('privacy_csrf', '')
    return (form.get('privacy_read') == 'yes'
            and form.get('privacy_version') == NOTICE_VERSION and bool(token)
            and secrets.compare_digest(str(form.get('privacy_csrf', '')), token))


def record_ack(db, username, role):
    if not username or role not in ('alumno', 'docente'):
        raise ValueError('Identificador y rol requeridos')
    with db() as conn:
        conn.execute('''INSERT INTO privacy_acknowledgments
            (username,role,notice_version,acknowledged_at) VALUES(?,?,?,?)
            ON CONFLICT(username,role,notice_version) DO NOTHING''',
            (username, role, NOTICE_VERSION, utc_now()))
    session['privacy_version'] = NOTICE_VERSION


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
        return {'privacy_version': NOTICE_VERSION, 'privacy_csrf': session.get('privacy_csrf', ''),
                'privacy_read_pending': bool(session.get('username'))
                    and session.get('privacy_version') != NOTICE_VERSION}

    @app.route('/privacidad/lectura', methods=['POST'])
    def privacy_acknowledge():
        if not session.get('username') or session.get('rol') not in ('alumno', 'docente'):
            abort(401)
        if not check_ack_form(request.form):
            return render_template('privacidad.html', privacy_error='Revisá el aviso actualizado y confirmá su lectura.'), 400
        try:
            record_ack(db, session['username'], session['rol'])
        except Exception:
            app.logger.error('No se pudo registrar la lectura del aviso de privacidad')
            return render_template('privacidad.html', privacy_error='No se pudo guardar la constancia. Intentá nuevamente.'), 503
        return redirect(url_for('docente' if session['rol'] == 'docente' else 'alumno'))

    @app.after_request
    def private_pages(response):
        if session.get('username') or request.endpoint in ('login', 'logout', 'privacidad', 'privacy_acknowledge', 'privacy_session_status') or request.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store, private'
            response.headers['Pragma'] = 'no-cache'
            response.headers['Expires'] = '0'
        return response
