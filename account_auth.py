"""Cuentas individuales, acceso inicial por correo y sesiones revocables."""
import hashlib
import re
import secrets
import time
import threading
from functools import wraps
from flask import current_app, session, request, redirect, url_for, render_template, jsonify
from flask_socketio import SocketIO, disconnect, join_room
from werkzeug.security import generate_password_hash, check_password_hash

HASH_METHOD = 'pbkdf2:sha256:600000'
PUBLIC = {'login','logout','static','presentacion','resumen','filminas','contacto_enviar','demostracion','alumno1_legacy',
          'privacidad','privacy_session_status','bitacora','metodologia_piloto','robots_txt','favicon',
          'unirse_actividad','serie_sin_barra','serie_red_conceptos','materiales','privacidad_sitio',
          'demo','demo_completa','demo_caso_json','demo_ia'}

def aviso_lti_pendiente():
    """Entró desde el aula virtual y todavía no confirmó el aviso vigente."""
    if 'lti_destino' not in session: return False
    from privacy import version_actual
    return session.get('privacy_version') != version_actual()

def normalize_email(value):
    value = str(value or '').strip().lower()
    if len(value)>254 or not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}",value):
        return None
    return value

def password_hash(password):
    return generate_password_hash(password,method=HASH_METHOD)

def ensure_schema(db):
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS auth_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,email TEXT NOT NULL,role TEXT NOT NULL,
            password_hash TEXT NOT NULL,must_change INTEGER NOT NULL DEFAULT 1,
            enabled INTEGER NOT NULL DEFAULT 1,created_at DOUBLE PRECISION NOT NULL,updated_at DOUBLE PRECISION NOT NULL,
            UNIQUE(email,role))''')
        c.execute('''CREATE TABLE IF NOT EXISTS auth_bootstrap (
            id INTEGER PRIMARY KEY, password_hash TEXT NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS auth_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,token_hash TEXT NOT NULL UNIQUE,
            account_id INTEGER NOT NULL,expires_at DOUBLE PRECISION NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS auth_limits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,bucket TEXT NOT NULL UNIQUE,
            hits INTEGER NOT NULL,expires_at DOUBLE PRECISION NOT NULL)''')
    from email_access import ensure_schema as ensure_email_schema
    ensure_email_schema(db)

def provision(c, email, role, initial_hash):
    email=normalize_email(email)
    if not email or role not in ('alumno','docente'):
        raise ValueError('Correo y rol válidos requeridos')
    now=time.time()
    c.execute('''INSERT INTO auth_accounts(email,role,password_hash,created_at,updated_at)
        VALUES(?,?,?,?,?) ON CONFLICT(email,role) DO NOTHING''',(email,role,initial_hash,now,now))

def _db(): return current_app.extensions['account_auth_db']

def role_for(email):
    """Rol de la cuenta registrada para el correo: un correo tiene un solo rol.
    Si hubiera dos cuentas, prima la docente, aunque esté deshabilitada: dar de baja a un docente
    no lo convierte en estudiante. Sin cuenta, estudiante (alta por enlace o invitación)."""
    email=normalize_email(email)
    if not email: return 'alumno'
    with _db()() as c:
        row=c.execute('''SELECT role FROM auth_accounts WHERE email=?
            ORDER BY CASE role WHEN 'docente' THEN 0 ELSE 1 END LIMIT 1''',(email,)).fetchone()
    return row['role'] if row else 'alumno'

def _attempt_allowed(email, role):
    now=time.time()
    # Ventanas persistentes por cuenta y por IP; no almacena la IP en claro.
    peer=request.remote_addr
    # nginx sobrescribe X-Real-IP; sólo confiar en él desde el proxy local.
    client_ip=(request.headers.get('X-Real-IP') or peer) if peer in ('127.0.0.1','::1') else peer
    entries=[('account:'+email+':'+role,10,900),('ip:'+str(client_ip),60,900)]
    allowed=True
    with _db()() as c:
        c.execute('DELETE FROM auth_limits WHERE expires_at<?',(now,))
        for text,maximum,seconds in entries:
            key=hashlib.sha256((str(current_app.secret_key)+'|'+text).encode()).hexdigest()
            c.execute('''INSERT INTO auth_limits(bucket,hits,expires_at) VALUES(?,1,?)
                ON CONFLICT(bucket) DO UPDATE SET hits=auth_limits.hits+1''',(key,now+seconds))
            row=c.execute('SELECT hits FROM auth_limits WHERE bucket=?',(key,)).fetchone()
            allowed = allowed and row['hits']<=maximum
    return allowed

def authenticate(email, role, password):
    email=normalize_email(email)
    if not email or role not in ('alumno','docente') or not password or len(password)>256:
        return None
    if not _attempt_allowed(email,role): return None
    with _db()() as c:
        row=c.execute('SELECT * FROM auth_accounts WHERE email=? AND role=?',(email,role)).fetchone()
        from email_access import enabled
        if enabled() and (not row or row['must_change']):
            # La clave inicial compartida deja de permitir reclamar cuentas.
            return None
        bootstrap=c.execute('SELECT password_hash FROM auth_bootstrap WHERE id=1').fetchone()
        encoded=row['password_hash'] if row else (bootstrap['password_hash'] if bootstrap else None)
        valid=bool(encoded and check_password_hash(encoded,password))
        if not valid or (row and not row['enabled']): return None
        if not row:
            # Nunca crear un docente a partir del selector público de rol.
            if role!='alumno': return None
            provision(c,email,role,encoded)
            row=c.execute('SELECT * FROM auth_accounts WHERE email=? AND role=?',(email,role)).fetchone()
            # Una cuenta reclamada simultáneamente puede haber cambiado de clave.
            if not row['enabled'] or not check_password_hash(row['password_hash'],password): return None
        return dict(row)

def _issue(c, account):
    token=secrets.token_urlsafe(32)
    lifetime=900 if account['must_change'] else 12*3600
    c.execute('INSERT INTO auth_sessions(token_hash,account_id,expires_at) VALUES(?,?,?)',
        (hashlib.sha256(token.encode()).hexdigest(),account['id'],time.time()+lifetime))
    session.clear()
    session.update(username=account['email'],rol=account['role'],auth_token=token)

def establish(account):
    with _db()() as c:
        suffix=' FOR UPDATE' if hasattr(c,'_conn') else ''
        row=c.execute('SELECT * FROM auth_accounts WHERE id=?'+suffix,(account['id'],)).fetchone()
        if not row or not row['enabled'] or row['password_hash']!=account['password_hash']:
            return False
        c.execute('DELETE FROM auth_sessions WHERE expires_at<?',(time.time(),))
        _issue(c,row)
    return True

def current_account(ready=False):
    token=session.get('auth_token')
    if not token: return None
    with _db()() as c:
        row=c.execute('''SELECT a.*,s.expires_at AS auth_expires_at FROM auth_accounts a JOIN auth_sessions s ON s.account_id=a.id
            WHERE s.token_hash=? AND s.expires_at>? AND a.enabled=1''',
            (hashlib.sha256(str(token).encode()).hexdigest(),time.time())).fetchone()
    if not row or row['email']!=session.get('username') or row['role']!=session.get('rol'):
        return None
    if ready and row['must_change']: return None
    return dict(row)

def disconnect_tokens(tokens):
    socket=current_app.extensions.get('socketio')
    if not socket: return
    for token in tokens:
        for sid,_ in list(socket.server.manager.get_participants('/','auth:'+token)):
            socket.server.disconnect(sid,namespace='/')

def revoke():
    token=session.get('auth_token')
    if token:
        with _db()() as c:
            c.execute('DELETE FROM auth_sessions WHERE token_hash=?',(hashlib.sha256(str(token).encode()).hexdigest(),))
    session.clear()
    if token: disconnect_tokens([hashlib.sha256(str(token).encode()).hexdigest()])

def register(app, db, complete_login):
    app.extensions['account_auth_db']=db
    import email_access
    email_access.register(app, db)

    @app.context_processor
    def email_access_context():
        return {'email_access_enabled': email_access.enabled()}

    @app.before_request
    def account_guard():
        if request.endpoint=='static': return None
        account=current_account()
        if not account and session.get('username'): session.clear()
        if request.endpoint in PUBLIC or request.endpoint in email_access.PUBLIC_ENDPOINTS or request.endpoint is None: return None
        if not account:
            if request.path.startswith('/api/'): return jsonify(error='Ingresá nuevamente con correo y contraseña.'),401
            return redirect(url_for('login'))
        # Ingreso desde el aula virtual: hasta confirmar el aviso de privacidad no se usa la aplicación.
        if aviso_lti_pendiente() and request.endpoint not in ('lti_privacidad','lti_launch','privacy_acknowledge'):
            if request.path.startswith('/api/'): return jsonify(error='Leé y confirmá el aviso de privacidad antes de continuar.'),403
            return redirect(url_for('lti_privacidad'))
        if account['must_change'] and request.endpoint not in ('change_password','privacy_acknowledge','lti_privacidad'):
            if request.path.startswith('/api/'): return jsonify(error='Cambiá tu contraseña inicial antes de continuar.'),403
            return redirect(url_for('change_password'))

    @app.route('/cuenta/clave',methods=['GET','POST'])
    def change_password():
        account=current_account()
        if not account: return redirect(url_for('login'))
        session.setdefault('account_csrf',secrets.token_urlsafe(32))
        error=None
        if request.method=='POST':
            token=request.form.get('csrf','')
            old=request.form.get('current_password','')
            new=request.form.get('new_password','')
            if not secrets.compare_digest(session['account_csrf'],token):
                error='El formulario venció. Volvé a intentarlo.'
            elif not _attempt_allowed(account['email'],'change'):
                error='Demasiados intentos. Esperá quince minutos.'
            elif len(old)>256 or not check_password_hash(account['password_hash'],old):
                error='La contraseña actual no es correcta.'
            elif len(new)<12 or len(new)>256 or new!=request.form.get('confirm_password'):
                error='Usá entre 12 y 256 caracteres y repetí la misma contraseña.'
            elif new==old or account['email'] in new.lower():
                error='Elegí una contraseña diferente, que no sea tu correo.'
            else:
                encoded=password_hash(new)
                with db() as c:
                    bootstrap=c.execute('SELECT password_hash FROM auth_bootstrap WHERE id=1').fetchone()
                    if bootstrap and check_password_hash(bootstrap['password_hash'],new):
                        error='No podés reutilizar la contraseña inicial compartida.'
                    else:
                        result=c.execute('''UPDATE auth_accounts SET password_hash=?,must_change=0,updated_at=?
                            WHERE id=? AND password_hash=? AND enabled=1''',
                            (encoded,time.time(),account['id'],account['password_hash']))
                        if result.rowcount!=1:
                            error='La cuenta cambió. Volvé a ingresar.'
                        else:
                            tokens=[r['token_hash'] for r in c.execute('SELECT token_hash FROM auth_sessions WHERE account_id=?',(account['id'],)).fetchall()]
                            c.execute('DELETE FROM auth_sessions WHERE account_id=?',(account['id'],))
                            account['must_change']=0
                            privacy_version=session.get('privacy_version')
                            activity_code=session.get('pending_activity_code','')
                            _issue(c,account)
                            session['privacy_version']=privacy_version
                            session['pending_activity_code']=activity_code
                if not error:
                    disconnect_tokens(tokens)
                    return complete_login()
        return render_template('change_password.html',error=error,must_change=bool(account['must_change']))

class AccountSocketIO(SocketIO):
    def __init__(self,*args,**kwargs):
        self._auth_expirations={}
        self._auth_lock=threading.Lock()
        # Gunicorn usa un worker con threads: serializa conexión y cambio de salas.
        self.permissions_lock=threading.RLock()
        self._auth_watch_started=False
        super().__init__(*args,**kwargs)

    def synchronized_permissions(self, handler):
        @wraps(handler)
        def locked(*args,**kwargs):
            with self.permissions_lock:
                return handler(*args,**kwargs)
        return locked

    def _expire_connections(self,now=None):
        with self._auth_lock:
            expired=[sid for sid,deadline in self._auth_expirations.items() if deadline<=(now or time.time())]
        for sid in expired: self.server.disconnect(sid,namespace='/')

    def _auth_watch(self):
        while True:
            self.sleep(30)
            self._expire_connections()

    def _handle_event(self, handler, message, namespace, sid, *args):
        @wraps(handler)
        def checked(*values):
            if message=='disconnect':
                with self._auth_lock: self._auth_expirations.pop(sid,None)
                return handler(*values)
            account=current_account(ready=True)
            if not account:
                if message=='connect': return False
                disconnect()
                return {'ok':False,'error':'Sesión no válida. Volvé a ingresar.'}
            result=handler(*values)
            if message=='connect' and result is not False:
                join_room('auth:'+hashlib.sha256(session['auth_token'].encode()).hexdigest())
                with self._auth_lock:
                    self._auth_expirations[sid]=account['auth_expires_at']
                    if not self._auth_watch_started:
                        self._auth_watch_started=True
                        self.start_background_task(self._auth_watch)
            return result
        if message=='connect':
            # Incluye el alta en auth:<token>; una revocación no puede perder
            # una conexión que leyó permisos antes del commit pero aún no se unió.
            with self.permissions_lock:
                return super()._handle_event(checked,message,namespace,sid,*args)
        return super()._handle_event(checked,message,namespace,sid,*args)
