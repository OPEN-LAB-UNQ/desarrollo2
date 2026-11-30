"""LTI 1.3: Desarrollo2 como herramienta externa de Moodle u otra aula virtual.

Qué hace:
- Ingreso desde el aula virtual sin otra cuenta (OIDC + id_token firmado por la plataforma).
- El curso del aula virtual se vincula con una actividad de Desarrollo2; el estudiante queda asignado ahí.
- Un docente entra solo si ya tiene cuenta y permiso en esa actividad (no se crean docentes desde afuera).
- Cuando el docente cierra una evaluación, la nota sobre 10 vuelve al libro de calificaciones (LTI AGS).

Qué no hace: no guarda nombres ni otros datos del aula virtual; solo el correo (para la cuenta), el
identificador opaco de la plataforma (`sub`, para devolver la nota) y las direcciones de calificación.
Las plataformas se registran a mano (scripts/lti_admin.py); sin plataformas registradas, todo queda inactivo.
"""
import base64
import hashlib
import json
import logging
import os
import secrets
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import jwt
from flask import redirect, render_template, request, session, url_for, jsonify

logger = logging.getLogger(__name__)

CLAIM = "https://purl.imsglobal.org/spec/lti/claim/"
AGS_CLAIM = "https://purl.imsglobal.org/spec/lti-ags/claim/endpoint"
AGS_SCOPE_SCORE = "https://purl.imsglobal.org/spec/lti-ags/scope/score"
AGS_SCOPE_LINEITEM_RO = "https://purl.imsglobal.org/spec/lti-ags/scope/lineitem.readonly"
ROLES_DOCENTE = ("membership#Instructor", "membership#Administrator", "membership/Instructor#",
                 "institution/person#Administrator", "system/person#Administrator", "membership#ContentDeveloper")
ESTADO_TTL = 600
JWKS_TTL = 600
ENDPOINTS = ("lti_login", "lti_launch", "lti_jwks")
# Con ON CONFLICT, la capa de PostgreSQL no agrega RETURNING id (lti_states no tiene columna id).
SQL_GUARDAR_ESTADO = ("INSERT INTO lti_states(state_hash, nonce, platform_id, expires_at) VALUES(?,?,?,?) "
                      "ON CONFLICT(state_hash) DO NOTHING")

_jwks_cache = {}
_token_cache = {}
_lock = threading.Lock()


class LtiError(Exception):
    """Error que se le muestra a la persona, en castellano."""


def _now():
    return time.time()


def base_url():
    """Origen público para el LTI.

    LTI_BASE_URL permite conservar el origen ya registrado en el aula virtual (el redirect_uri se compara
    exacto) aunque el sitio pase a otro dominio; si no está definido se usa PUBLIC_BASE_URL.
    """
    return (os.getenv("LTI_BASE_URL") or os.getenv("PUBLIC_BASE_URL", "https://desarrollo2.com")).rstrip("/")


# ---------------------------------------------------------------------------
# Esquema
# ---------------------------------------------------------------------------
def ensure_schema(db):
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS lti_platforms (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, issuer TEXT NOT NULL,
            client_id TEXT NOT NULL, auth_login_url TEXT NOT NULL, auth_token_url TEXT NOT NULL,
            jwks_url TEXT NOT NULL, deployment_ids TEXT NOT NULL DEFAULT '[]', session_id INTEGER,
            enabled INTEGER NOT NULL DEFAULT 1, created_at DOUBLE PRECISION NOT NULL,
            UNIQUE(issuer, client_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS lti_contexts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, platform_id INTEGER NOT NULL, context_id TEXT NOT NULL,
            titulo TEXT NOT NULL DEFAULT '', session_id INTEGER, created_at DOUBLE PRECISION NOT NULL,
            UNIQUE(platform_id, context_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS lti_states (
            state_hash TEXT PRIMARY KEY, nonce TEXT NOT NULL, platform_id INTEGER NOT NULL,
            expires_at DOUBLE PRECISION NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS lti_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT, platform_id INTEGER NOT NULL, sub TEXT NOT NULL,
            email TEXT NOT NULL, role TEXT NOT NULL, context_id TEXT NOT NULL DEFAULT '',
            resource_link_id TEXT NOT NULL DEFAULT '', session_id INTEGER,
            lineitem_url TEXT NOT NULL DEFAULT '', ags_scopes TEXT NOT NULL DEFAULT '[]',
            updated_at DOUBLE PRECISION NOT NULL, UNIQUE(platform_id, sub, resource_link_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS lti_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT, link_id INTEGER NOT NULL, nota INTEGER,
            estado TEXT NOT NULL, detalle TEXT NOT NULL DEFAULT '', t DOUBLE PRECISION NOT NULL)""")
    try:
        with db() as c:
            c.execute("SELECT lineitems_url FROM lti_links LIMIT 1")
    except Exception:
        with db() as c:
            c.execute("ALTER TABLE lti_links ADD COLUMN lineitems_url TEXT NOT NULL DEFAULT ''")


# ---------------------------------------------------------------------------
# Claves de la herramienta
# ---------------------------------------------------------------------------
def key_path():
    return Path(os.getenv("LTI_PRIVATE_KEY_FILE", "/home/desarrollo2/.lti_private_key.pem"))


def generate_key(path=None):
    """Crea la clave privada RSA de la herramienta (solo la usa scripts/lti_admin.py)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    path = Path(path or key_path())
    if path.exists():
        raise FileExistsError(str(path))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)
    return path


def _private_key():
    from cryptography.hazmat.primitives import serialization
    path = key_path()
    if not path.exists():
        raise LtiError("La integración con el aula virtual no está configurada en este servidor.")
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


def _b64u(n):
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def public_jwk():
    pub = _private_key().public_key()
    nums = pub.public_numbers()
    jwk = {"kty": "RSA", "alg": "RS256", "use": "sig", "e": _b64u(nums.e), "n": _b64u(nums.n)}
    jwk["kid"] = hashlib.sha256((jwk["n"] + jwk["e"]).encode()).hexdigest()[:16]
    return jwk


# ---------------------------------------------------------------------------
# Plataformas
# ---------------------------------------------------------------------------
def _platform(c, issuer, client_id=None):
    if client_id:
        rows = c.execute("SELECT * FROM lti_platforms WHERE issuer=? AND client_id=? AND enabled=1",
                         (issuer, client_id)).fetchall()
    else:
        rows = c.execute("SELECT * FROM lti_platforms WHERE issuer=? AND enabled=1", (issuer,)).fetchall()
    return dict(rows[0]) if len(rows) == 1 else None


def _platform_by_id(c, platform_id):
    row = c.execute("SELECT * FROM lti_platforms WHERE id=? AND enabled=1", (int(platform_id),)).fetchone()
    return dict(row) if row else None


def _http_json(url, data=None, headers=None, timeout=10):
    body = None
    if data is not None:
        body = data if isinstance(data, bytes) else urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        return json.loads(raw.decode() or "{}") if raw else {}


def _platform_key(platform, kid):
    with _lock:
        cached = _jwks_cache.get(platform["id"])
    for intento in (0, 1):
        if not cached or cached[0] < _now() - JWKS_TTL or intento:
            keys = _http_json(platform["jwks_url"]).get("keys", [])
            cached = (_now(), {k.get("kid"): k for k in keys})
            with _lock:
                _jwks_cache[platform["id"]] = cached
        jwk = cached[1].get(kid)
        if jwk:
            return jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(jwk))
    raise LtiError("No se pudo verificar la firma del aula virtual.")


# ---------------------------------------------------------------------------
# Lanzamiento
# ---------------------------------------------------------------------------
def start_login(db, params):
    issuer = (params.get("iss") or "").strip()
    login_hint = params.get("login_hint")
    if not issuer or not login_hint:
        raise LtiError("Faltan datos del aula virtual para iniciar el ingreso.")
    with db() as c:
        platform = _platform(c, issuer, (params.get("client_id") or "").strip() or None)
        if not platform:
            raise LtiError("Esta aula virtual no está registrada para usar Desarrollo2.")
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        c.execute("DELETE FROM lti_states WHERE expires_at<?", (_now(),))
        c.execute(SQL_GUARDAR_ESTADO,
                  (hashlib.sha256(state.encode()).hexdigest(), nonce, platform["id"], _now() + ESTADO_TTL))
    query = {"scope": "openid", "response_type": "id_token", "response_mode": "form_post", "prompt": "none",
             "client_id": platform["client_id"], "redirect_uri": base_url() + "/lti/launch",
             "login_hint": login_hint, "state": state, "nonce": nonce}
    if params.get("lti_message_hint"):
        query["lti_message_hint"] = params.get("lti_message_hint")
    url = platform["auth_login_url"]
    return url + ("&" if "?" in url else "?") + urllib.parse.urlencode(query)


def _consume_state(c, state):
    if not state:
        raise LtiError("El ingreso venció. Volvé a entrar desde el aula virtual.")
    digest = hashlib.sha256(state.encode()).hexdigest()
    row = c.execute("SELECT * FROM lti_states WHERE state_hash=?", (digest,)).fetchone()
    if not row:
        raise LtiError("El ingreso venció o ya se usó. Volvé a entrar desde el aula virtual.")
    deleted = c.execute("DELETE FROM lti_states WHERE state_hash=?", (digest,))
    if getattr(deleted, "rowcount", 1) != 1 or row["expires_at"] < _now():
        raise LtiError("El ingreso venció o ya se usó. Volvé a entrar desde el aula virtual.")
    return dict(row)


def rol_desde_lti(roles):
    roles = [str(r) for r in (roles or [])]
    return "docente" if any(any(r.endswith(x) or x in r for x in ROLES_DOCENTE) for r in roles) else "alumno"


def validate_launch(db, form):
    """Devuelve (platform, claims) si el id_token es válido; si no, LtiError."""
    token = form.get("id_token") or ""
    with db() as c:
        st = _consume_state(c, form.get("state"))
        platform = _platform_by_id(c, st["platform_id"])
    if not platform or not token:
        raise LtiError("El ingreso desde el aula virtual no es válido.")
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256":
            raise LtiError("El aula virtual usó una firma no admitida.")
        key = _platform_key(platform, header.get("kid"))
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=platform["client_id"],
                            issuer=platform["issuer"], leeway=60,
                            options={"require": ["exp", "iat", "sub", "nonce"]})
    except LtiError:
        raise
    except Exception as e:
        logger.warning("LTI: id_token rechazado (%s)", type(e).__name__)
        raise LtiError("No se pudo verificar el ingreso desde el aula virtual.")
    if not secrets.compare_digest(str(claims.get("nonce")), str(st["nonce"])):
        raise LtiError("El ingreso desde el aula virtual no es válido.")
    azp = claims.get("azp")
    if azp and azp != platform["client_id"]:
        raise LtiError("El ingreso desde el aula virtual no es válido.")
    if claims.get(CLAIM + "version") != "1.3.0":
        raise LtiError("El aula virtual usa una versión de LTI no admitida.")
    if claims.get(CLAIM + "message_type") != "LtiResourceLinkRequest":
        raise LtiError("Este tipo de enlace del aula virtual todavía no está admitido.")
    permitidos = json.loads(platform.get("deployment_ids") or "[]")
    if permitidos and claims.get(CLAIM + "deployment_id") not in permitidos:
        raise LtiError("Esta instalación del aula virtual no está habilitada.")
    return platform, claims


def resolver_actividad(c, platform, context_id, titulo):
    """Actividad de Desarrollo2 para el curso del aula virtual (la del curso o la de la plataforma)."""
    row = None
    if context_id:
        c.execute("""INSERT INTO lti_contexts(platform_id, context_id, titulo, created_at) VALUES(?,?,?,?)
            ON CONFLICT(platform_id, context_id) DO NOTHING""", (platform["id"], context_id, titulo[:200], _now()))
        row = c.execute("SELECT session_id FROM lti_contexts WHERE platform_id=? AND context_id=?",
                        (platform["id"], context_id)).fetchone()
    sid = (row["session_id"] if row and row["session_id"] else None) or platform.get("session_id")
    return int(sid) if sid else None


def guardar_enlace(c, platform, claims, email, role, session_id):
    ags = claims.get(AGS_CLAIM) or {}
    context = claims.get(CLAIM + "context") or {}
    link = (claims.get(CLAIM + "resource_link") or {}).get("id") or ""
    c.execute("""INSERT INTO lti_links(platform_id, sub, email, role, context_id, resource_link_id, session_id,
            lineitem_url, lineitems_url, ags_scopes, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(platform_id, sub, resource_link_id) DO UPDATE SET email=excluded.email, role=excluded.role,
            context_id=excluded.context_id, session_id=excluded.session_id, lineitem_url=excluded.lineitem_url,
            lineitems_url=excluded.lineitems_url, ags_scopes=excluded.ags_scopes, updated_at=excluded.updated_at""",
              (platform["id"], str(claims["sub"]), email, role, str(context.get("id") or ""), str(link),
               session_id, str(ags.get("lineitem") or ""), str(ags.get("lineitems") or ""),
               json.dumps(ags.get("scope") or []), _now()))


# ---------------------------------------------------------------------------
# Devolución de notas (AGS)
# ---------------------------------------------------------------------------
def _access_token(platform, scopes=AGS_SCOPE_SCORE):
    cache_key = (platform["id"], scopes)
    with _lock:
        cached = _token_cache.get(cache_key)
    if cached and cached[0] > _now() + 60:
        return cached[1]
    jwk = public_jwk()
    now = int(_now())
    assertion = jwt.encode({"iss": platform["client_id"], "sub": platform["client_id"],
                            "aud": platform["auth_token_url"], "iat": now, "exp": now + 300,
                            "jti": secrets.token_urlsafe(16)},
                           _private_key(), algorithm="RS256", headers={"kid": jwk["kid"]})
    data = _http_json(platform["auth_token_url"], data={
        "grant_type": "client_credentials",
        "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
        "client_assertion": assertion, "scope": scopes})
    token = data.get("access_token")
    if not token:
        raise LtiError("El aula virtual no entregó un permiso para publicar notas.")
    with _lock:
        _token_cache[cache_key] = (_now() + int(data.get("expires_in") or 3600), token)
    return token


def _lineitem_del_enlace(platform, link):
    """Columna de calificación del enlace, buscada en la lista del curso (cuando no vino 'lineitem')."""
    url = link["lineitems_url"]
    sep = "&" if "?" in url else "?"
    url += sep + urllib.parse.urlencode({"resource_link_id": link["resource_link_id"]})
    items = _http_json(url, headers={"Authorization": "Bearer " + _access_token(platform, AGS_SCOPE_LINEITEM_RO),
                                     "Accept": "application/vnd.ims.lis.v2.lineitemcontainer+json"})
    items = items if isinstance(items, list) else []
    for item in items:
        if str(item.get("resourceLinkId") or "") == str(link["resource_link_id"]) and item.get("id"):
            return item["id"]
    raise LtiError("El aula virtual no tiene una columna de calificación para esta actividad.")


def _scores_url(lineitem):
    parts = urllib.parse.urlsplit(lineitem)
    return urllib.parse.urlunsplit(parts._replace(path=parts.path.rstrip("/") + "/scores"))


def enviar_notas(db, email, session_id, nota, comentario=""):
    """Publica la nota (0-10) en cada enlace del aula virtual de este estudiante y actividad."""
    if nota is None:
        return 0
    with db() as c:
        links = [dict(r) for r in c.execute(
            "SELECT * FROM lti_links WHERE email=? AND session_id=? AND role='alumno' "
            "AND (lineitem_url<>'' OR lineitems_url<>'')",
            (email, int(session_id))).fetchall()]
    enviados = 0
    for link in links:
        estado, detalle = "error", ""
        try:
            if AGS_SCOPE_SCORE not in json.loads(link["ags_scopes"] or "[]"):
                raise LtiError("El aula virtual no habilitó la publicación de notas para esta actividad.")
            with db() as c:
                platform = _platform_by_id(c, link["platform_id"])
            if not platform:
                raise LtiError("La plataforma ya no está habilitada.")
            lineitem = link["lineitem_url"] or _lineitem_del_enlace(platform, link)
            body = {"userId": link["sub"], "scoreGiven": int(nota), "scoreMaximum": 10,
                    "activityProgress": "Completed", "gradingProgress": "FullyGraded",
                    "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds")}
            if comentario:
                body["comment"] = str(comentario)[:2000]
            _http_json(_scores_url(lineitem), data=json.dumps(body).encode(), headers={
                "Authorization": "Bearer " + _access_token(platform),
                "Content-Type": "application/vnd.ims.lis.v1.score+json"})
            estado = "enviada"
            enviados += 1
        except Exception as e:
            detalle = str(e)[:300] if isinstance(e, LtiError) else type(e).__name__
            logger.debug("LTI detalle", exc_info=True)
            logger.warning("LTI: no se pudo publicar la nota (enlace %s): %s", link["id"], detalle)
        with db() as c:
            c.execute("INSERT INTO lti_scores(link_id, nota, estado, detalle, t) VALUES(?,?,?,?,?)",
                      (link["id"], int(nota), estado, detalle, _now()))
    return enviados


def enviar_notas_en_segundo_plano(db, email, session_id, nota, comentario=""):
    threading.Thread(target=enviar_notas, args=(db, email, session_id, nota, comentario), daemon=True).start()


# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------
def register(app, db, limiter, hooks):
    """hooks: dict con
    - cuenta(email, role) -> dict|None   (fila de auth_accounts)
    - crear_alumno(email) -> dict        (crea la cuenta del estudiante, sin contraseña utilizable)
    - docente_puede(account_id, session_id) -> bool
    - asignar_alumno(email, session_id) -> caso_id|None  (lo suma a la actividad si todavía no la tenía)
    - iniciar_sesion(account) -> bool
    - privacidad_leida(email, role) -> bool
    """
    import account_auth
    account_auth.PUBLIC.update(ENDPOINTS)

    def error(mensaje, status=400):
        return render_template("lti_error.html", mensaje=mensaje), status

    @app.route("/lti/jwks")
    def lti_jwks():
        try:
            return jsonify({"keys": [public_jwk()]})
        except LtiError as e:
            return jsonify({"keys": [], "error": str(e)}), 503

    @app.route("/lti/login", methods=["GET", "POST"])
    @limiter.limit("60 per minute")
    def lti_login():
        try:
            return redirect(start_login(db, request.values), code=302)
        except LtiError as e:
            return error(str(e))

    @app.route("/lti/launch", methods=["POST"])
    @limiter.limit("60 per minute")
    def lti_launch():
        try:
            platform, claims = validate_launch(db, request.form)
            email = account_auth.normalize_email(claims.get("email"))
            if not email:
                raise LtiError("El aula virtual no compartió tu correo. Pedile al equipo que administra el "
                               "aula virtual que habilite el envío del correo a Desarrollo2.")
            role = rol_desde_lti(claims.get(CLAIM + "roles"))
            context = claims.get(CLAIM + "context") or {}
            with db() as c:
                session_id = resolver_actividad(c, platform, str(context.get("id") or ""), str(context.get("title") or ""))
            if not session_id:
                raise LtiError("Este curso todavía no está vinculado con una actividad de Desarrollo2. "
                               "Consultá al equipo docente.")
            account = hooks["cuenta"](email, role)
            if role == "docente":
                if not account or not account.get("enabled"):
                    raise LtiError("Tu cuenta docente no está habilitada en Desarrollo2. Pedí acceso al equipo de OPEN LAB.")
                if not hooks["docente_puede"](account["id"], session_id):
                    raise LtiError("Tu cuenta docente no tiene permiso en la actividad vinculada a este curso.")
            else:
                if account and not account.get("enabled"):
                    raise LtiError("Tu cuenta está deshabilitada. Consultá al equipo docente.")
                account = account or hooks["crear_alumno"](email)
            account_auth.revoke()
            if not hooks["iniciar_sesion"](account):
                raise LtiError("No fue posible iniciar la sesión. Volvé a entrar desde el aula virtual.")
            with db() as c:
                guardar_enlace(c, platform, claims, email, role, session_id)
            session["lti"] = {"platform": platform["nombre"], "session_id": session_id}
            if role == "docente":
                session["actividad_docente"] = session_id
                destino = url_for("docente")
            else:
                caso_id = hooks["asignar_alumno"](email, session_id)
                if not caso_id:
                    account_auth.revoke()
                    raise LtiError("No fue posible asignarte la actividad. Consultá al equipo docente.")
                destino = url_for("alumno", caso_id=caso_id, session_id=session_id)
            if hooks["privacidad_leida"](email, role):
                from privacy import version_actual
                session["privacy_version"] = version_actual()
                return redirect(destino, code=303)
            # Igual que en el ingreso con contraseña: antes de usar la aplicación hay que leer el aviso.
            session["lti_destino"] = destino
            return redirect(url_for("lti_privacidad"), code=303)
        except LtiError as e:
            return error(str(e))

    @app.route("/lti/privacidad", methods=["GET", "POST"])
    def lti_privacidad():
        from privacy import version_actual, check_ack_form, record_ack
        if not session.get("username") or session.get("rol") not in ("alumno", "docente") or "lti_destino" not in session:
            return redirect(url_for("login"))
        session.setdefault("privacy_csrf", secrets.token_urlsafe(32))
        aviso_error = None
        if request.method == "POST":
            if check_ack_form(request.form):
                record_ack(db, session["username"], session["rol"])
                return redirect(session.pop("lti_destino"), code=303)
            aviso_error = "Para continuar, leé el aviso y confirmá su lectura."
        return render_template("lti_privacidad.html", aviso_error=aviso_error, privacy_version=version_actual(),
                               privacy_csrf=session["privacy_csrf"])
