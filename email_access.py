"""Acceso por correo a solicitud del usuario; nunca envía claves ni campañas."""
import hashlib
import os
import secrets
import smtplib
import ssl
import time
from privacy import institucion
from email.message import EmailMessage
from flask import current_app, request, session, render_template, redirect, url_for

PUBLIC_ENDPOINTS = {'request_email_access', 'redeem_email_access'}
GENERIC = 'Si el correo y el rol pueden acceder, recibirás un enlace en unos minutos. Revisá también spam. El enlace vence en 20 minutos.'
# Campo trampa del formulario: oculto para las personas; los programas que completan todos los campos lo llenan.
CAMPO_TRAMPA = 'sitio_web'
# Avisos para el registro del servicio: sin dirección ni IP, alcanzan para medir cuántos pedidos se descartan.
AVISOS = {
    'sin_cuenta': 'Acceso por correo: correo sin cuenta y sin invitación; no se dio de alta ni se envió nada',
    'tope_altas': 'Acceso por correo: tope diario de altas nuevas alcanzado; no se dio de alta ni se envió nada',
    'trampa': 'Acceso por correo: solicitud descartada por el campo trampa; no se envió nada',
}

def enabled():
    return os.getenv('EMAIL_ACCESS_ENABLED', '0') == '1'

def alta_abierta():
    """Alta de estudiantes sin invitación: apagada salvo EMAIL_ACCESS_ALTA_ABIERTA=1.

    Hasta el 06/11/2026 cualquier correo sin cuenta quedaba dado de alta: programas automáticos cargaron
    unos 160 correos de terceros y la casilla del proyecto les mandó el enlace. Ahora una cuenta nueva
    necesita el enlace de invitación de una actividad (/unirse/<código>) o el alta que hace el equipo.
    """
    return os.getenv('EMAIL_ACCESS_ALTA_ABIERTA', '0') == '1'

def ensure_schema(db):
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS auth_email_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT, token_hash TEXT NOT NULL UNIQUE,
            account_id INTEGER NOT NULL, password_version TEXT NOT NULL,
            expires_at DOUBLE PRECISION NOT NULL)''')
        c.execute('CREATE INDEX IF NOT EXISTS auth_email_account ON auth_email_tokens(account_id)')

def mail_settings():
    host = os.environ['SMTP_HOST']
    port = int(os.getenv('SMTP_PORT', '587'))
    user = os.environ['SMTP_USER']
    password = os.environ['SMTP_PASSWORD']
    sender = os.environ['MAIL_FROM']
    if os.getenv('SMTP_STARTTLS', '').lower() != 'true':
        raise ValueError('STARTTLS obligatorio')
    return host, port, user, password, sender

def smtp_connection():
    host, port, user, password, _ = mail_settings()
    client = smtplib.SMTP(host, port, timeout=12)
    try:
        client.ehlo()
        client.starttls(context=ssl.create_default_context())
        client.ehlo()
        client.login(user, password)
    except Exception:
        client.close()
        raise
    return client

def send_link(email, role, token):
    # Origen fijo configurado, nunca Host ni next suministrados por el navegador.
    origin = os.getenv('PUBLIC_BASE_URL', 'https://desarrollo2.com').rstrip('/')
    if not origin.startswith('https://') or '#' in origin or '?' in origin:
        raise ValueError('Origen público HTTPS requerido')
    link = origin + '/cuenta/enlace#token=' + token
    msg = EmailMessage()
    msg['Subject'] = 'Tu acceso a Desarrollo2'
    msg['From'] = mail_settings()[4]
    msg['To'] = email
    label = 'docente' if role == 'docente' else 'estudiante'
    msg.set_content('Recibimos una solicitud de acceso como ' + label + ' a Desarrollo2.\n\n'
        'Abrí este enlace para crear o restablecer tu contraseña:\n' + link + '\n\n'
        'Vence en 20 minutos y se puede usar una sola vez. No lo compartas.\n'
        'Después ingresá con tu correo y tu nueva contraseña.\n'
        'Si no lo solicitaste, ignorá este mensaje: tu contraseña no se modificó.\n\n'
        'Desarrollo2' + ('' if institucion()['nombre'].startswith('[') else ' · ' + institucion()['nombre']) + '\n')
    with smtp_connection() as client:
        client.send_message(msg)

def _client_ip():
    peer = request.remote_addr
    # nginx sobrescribe X-Real-IP; sólo confiar en él desde el proxy local.
    return (request.headers.get('X-Real-IP') or peer) if peer in ('127.0.0.1', '::1') else peer

def _within_limits(db, entries):
    """Ventanas persistentes (etiqueta, máximo, segundos); guarda huellas, nunca el correo ni la IP en claro."""
    now = time.time()
    allowed = True
    with db() as c:
        c.execute('DELETE FROM auth_limits WHERE expires_at<?', (now,))
        for label, maximum, seconds in entries:
            key = hashlib.sha256((str(current_app.secret_key) + '|' + label).encode()).hexdigest()
            c.execute('''INSERT INTO auth_limits(bucket,hits,expires_at) VALUES(?,1,?)
                ON CONFLICT(bucket) DO UPDATE SET hits=auth_limits.hits+1''', (key, now+seconds))
            row = c.execute('SELECT hits FROM auth_limits WHERE bucket=?', (key,)).fetchone()
            allowed = allowed and row['hits'] <= maximum
    return allowed

def allow_request(db, email, role):
    ip = _client_ip()
    return _within_limits(db, [('mail-account:' + email + ':' + role, 3, 3600),
                               # Un curso entero puede pedir el enlace desde la misma red: ajustable por .env.
                               ('mail-ip:' + str(ip), int(os.getenv('EMAIL_ACCESS_IP_LIMIT', '30')), 3600),
                               ('mail-global', int(os.getenv('EMAIL_ACCESS_GLOBAL_LIMIT', '200')), 3600)])

def allow_new_account(db):
    """Tope de altas nuevas cada 24 h, por red y en total, aunque haya invitación: un enlace puede circular."""
    ip = _client_ip()
    return _within_limits(db, [('alta-ip:' + str(ip), int(os.getenv('EMAIL_ACCESS_ALTA_IP_LIMIT', '40')), 86400),
                               ('alta-global', int(os.getenv('EMAIL_ACCESS_ALTA_GLOBAL_LIMIT', '150')), 86400)])

def issue_link(db, email, role, permitir_alta=False):
    """Envía el enlace a una cuenta habilitada. Sin cuenta, da de alta a un estudiante solo con `permitir_alta`
    (invitación válida o alta abierta) y dentro del tope diario. Devuelve qué pasó, para el registro:
    'enviado', 'sin_cuenta', 'tope_altas' o 'deshabilitada'. La pantalla es la misma en todos los casos."""
    import account_auth as auth
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    now = time.time()
    with db() as c:
        c.execute('DELETE FROM auth_email_tokens WHERE expires_at<?', (now,))
        row = c.execute('SELECT * FROM auth_accounts WHERE email=? AND role=?', (email, role)).fetchone()
        row = dict(row) if row else None
    if not row:
        # Sin cuenta no se guarda el correo ni se le escribe, salvo invitación válida (o alta abierta).
        if role != 'alumno' or not permitir_alta:
            return 'sin_cuenta'
        if not allow_new_account(db):
            return 'tope_altas'
        with db() as c:
            auth.provision(c, email, role, auth.password_hash(secrets.token_urlsafe(40)))
            row = dict(c.execute('SELECT * FROM auth_accounts WHERE email=? AND role=?', (email, role)).fetchone())
    if not row['enabled']:
        return 'deshabilitada'
    with db() as c:
        c.execute('''INSERT INTO auth_email_tokens(token_hash,account_id,password_version,expires_at)
            VALUES(?,?,?,?)''', (digest, row['id'], row['password_hash'], now+1200))
    try:
        send_link(email, role, token)
    except Exception:
        with db() as c:
            c.execute('DELETE FROM auth_email_tokens WHERE token_hash=?', (digest,))
        # Sin direcciones, enlaces, credenciales ni contenido del error SMTP.
        current_app.logger.error('No se pudo entregar un enlace de acceso por SMTP')
        raise
    return 'enviado'

def redeem(db, token, password):
    import account_auth as auth
    if not isinstance(token, str) or len(token) != 43:
        return False
    digest = hashlib.sha256(token.encode()).hexdigest()
    encoded = auth.password_hash(password)
    revoked = []
    with db() as c:
        row = c.execute('SELECT * FROM auth_email_tokens WHERE token_hash=? AND expires_at>?',
                        (digest, time.time())).fetchone()
        if not row:
            return False
        suffix = ' FOR UPDATE' if hasattr(c, '_conn') else ''
        account = c.execute('SELECT * FROM auth_accounts WHERE id=?' + suffix, (row['account_id'],)).fetchone()
        if not account or not account['enabled'] or account['password_hash'] != row['password_version']:
            return False
        if account['email'] in password.lower():
            return False
        bootstrap = c.execute('SELECT password_hash FROM auth_bootstrap WHERE id=1').fetchone()
        if bootstrap and auth.check_password_hash(bootstrap['password_hash'], password):
            return False
        result = c.execute('DELETE FROM auth_email_tokens WHERE token_hash=? AND expires_at>?', (digest, time.time()))
        if result.rowcount != 1:
            return False
        c.execute('UPDATE auth_accounts SET password_hash=?,must_change=0,updated_at=? WHERE id=?',
                  (encoded, time.time(), account['id']))
        revoked = [r['token_hash'] for r in c.execute('SELECT token_hash FROM auth_sessions WHERE account_id=?', (account['id'],)).fetchall()]
        c.execute('DELETE FROM auth_sessions WHERE account_id=?', (account['id'],))
        c.execute('DELETE FROM auth_email_tokens WHERE account_id=?', (account['id'],))
    auth.disconnect_tokens(revoked)
    return True

def register(app, db):
    @app.context_processor
    def email_signup_context():
        return {'email_alta_abierta': alta_abierta()}

    @app.after_request
    def protect_email_pages(response):
        if request.endpoint in PUBLIC_ENDPOINTS:
            response.headers['Cache-Control'] = 'no-store, private'
            response.headers['Referrer-Policy'] = 'no-referrer'
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response

    @app.route('/cuenta/acceso', methods=['GET', 'POST'])
    def request_email_access():
        import account_auth as auth
        from privacy import check_ack_form
        if not enabled():
            return render_template('email_access.html', unavailable=True), 503
        if request.method == 'POST' and request.form.get(CAMPO_TRAMPA, '').strip():
            # La misma pantalla que un pedido válido: no le avisa al programa que fue detectado.
            current_app.logger.warning(AVISOS['trampa'])
            return render_template('email_access.html', sent=True, message=GENERIC)
        error = None
        email = auth.normalize_email(request.form.get('username'))
        # El rol sale de la cuenta registrada; sin cuenta, solo hay alta de estudiante con invitación.
        role = auth.role_for(email)
        # Invitación a una actividad (/unirse/<código>): el código viaja en la dirección o en el formulario.
        codigo = (request.form.get('codigo_acceso') or request.args.get('codigo') or '').strip()[:40]
        actividad = None
        if codigo:
            from public_readiness import validate_access_code
            actividad, error_codigo = validate_access_code(codigo)
            if not actividad:
                error, codigo = error_codigo, ''
        if request.method == 'POST' and not error:
            if not email or role not in ('alumno', 'docente'):
                error = 'Ingresá un correo válido.'
            elif not check_ack_form(request.form):
                error = 'Leé el aviso de privacidad y confirmá su lectura antes de solicitar el enlace.'
            else:
                if allow_request(db, email, role):
                    try:
                        # Una cuenta nueva solo con la invitación de una actividad (o con el alta abierta).
                        resultado = issue_link(db, email, role, permitir_alta=bool(actividad) or alta_abierta())
                    except Exception:
                        # Misma respuesta para impedir enumerar cuentas por fallos de envío.
                        resultado = 'error'
                    if resultado in AVISOS:
                        current_app.logger.warning(AVISOS[resultado])
                    if actividad and role == 'alumno' and resultado in ('enviado', 'error'):
                        from public_readiness import guardar_codigo_pendiente
                        guardar_codigo_pendiente(email, actividad['codigo'])
                return render_template('email_access.html', sent=True, message=GENERIC)
        return render_template('email_access.html', error=error, username_value=email or '', rol_value=role,
                               codigo_value=codigo, actividad=actividad), (400 if error else 200)

    @app.route('/cuenta/enlace', methods=['GET', 'POST'])
    def redeem_email_access():
        import account_auth as auth
        if not enabled():
            return render_template('email_access.html', unavailable=True), 503
        session.setdefault('email_access_csrf', secrets.token_urlsafe(32))
        error = None
        token = request.form.get('token', '')
        if request.method == 'POST':
            password = request.form.get('new_password', '')
            if not secrets.compare_digest(session['email_access_csrf'], request.form.get('csrf', '')):
                error = 'El formulario venció. Volvé a abrir el enlace del correo.'
            elif not auth._attempt_allowed(hashlib.sha256(token.encode()).hexdigest(), 'redeem'):
                error = 'Demasiados intentos. Esperá quince minutos.'
            elif not 12 <= len(password) <= 256 or password != request.form.get('confirm_password'):
                error = 'Usá entre 12 y 256 caracteres y repetí la misma contraseña.'
            elif redeem(db, token, password):
                auth.revoke()
                return redirect(url_for('login', acceso='creado'))
            else:
                error = 'El enlace venció, ya fue utilizado o la contraseña no está permitida. Solicitá otro enlace y elegí una contraseña personal, distinta de la inicial.'
        return render_template('email_access.html', redeem=True, token=token, error=error), (400 if error else 200)
