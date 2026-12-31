import re
import secrets
from contextlib import nullcontext
from datetime import datetime, timedelta

from db import DBConn, ahora


def ensure_schema():
    with DBConn() as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(sesiones_actividad)").fetchall()}
        additions = {
            "codigo_acceso": "TEXT DEFAULT ''",
            "codigo_habilitado": "INTEGER DEFAULT 0",
            "codigo_expira_en": "TEXT DEFAULT ''",
            "codigo_max_participantes": "INTEGER DEFAULT 0",
        }
        for name, definition in additions.items():
            if name not in cols:
                conn.execute(f"ALTER TABLE sesiones_actividad ADD COLUMN {name} {definition}")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS accesos_por_codigo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL, session_id INTEGER NOT NULL,
                codigo TEXT NOT NULL, t TEXT NOT NULL,
                UNIQUE(alumno_id, session_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS feedback_piloto (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL, session_id INTEGER NOT NULL, caso_id INTEGER NOT NULL,
                claridad INTEGER NOT NULL, utilidad INTEGER NOT NULL, autonomia INTEGER NOT NULL,
                comentario TEXT DEFAULT '', t TEXT NOT NULL, actualizado_en TEXT NOT NULL,
                UNIQUE(alumno_id, session_id, caso_id)
            )
        """)
        # Código de actividad que trae un estudiante nuevo desde un enlace de invitación, hasta su primer ingreso.
        # Se guarda en el servidor porque el enlace del correo puede abrirse en otro dispositivo.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS codigos_acceso_pendientes (
                email TEXT PRIMARY KEY, codigo TEXT NOT NULL, t TEXT NOT NULL
            )
        """)


CODIGO_PENDIENTE_DIAS = 30


def guardar_codigo_pendiente(email, code):
    clean_email, clean_code = (email or "").strip().lower(), normalize_code(code)
    if not clean_email or not clean_code:
        return
    with DBConn() as conn:
        conn.execute("""
            INSERT INTO codigos_acceso_pendientes(email, codigo, t) VALUES(?, ?, ?)
            ON CONFLICT(email) DO UPDATE SET codigo=excluded.codigo, t=excluded.t
        """, (clean_email, clean_code, ahora()))


def codigo_pendiente(email):
    """Código guardado para ese correo en los últimos 30 días, o cadena vacía."""
    with DBConn() as conn:
        row = conn.execute("SELECT codigo, t FROM codigos_acceso_pendientes WHERE email=?",
                           ((email or "").strip().lower(),)).fetchone()
    if not row:
        return ""
    try:
        if (datetime.now() - datetime.fromisoformat(row["t"])).days > CODIGO_PENDIENTE_DIAS:
            return ""
    except ValueError:
        return ""
    return row["codigo"]


def borrar_codigo_pendiente(email):
    with DBConn() as conn:
        conn.execute("DELETE FROM codigos_acceso_pendientes WHERE email=?", ((email or "").strip().lower(),))


def normalize_code(value):
    return re.sub(r"[^A-Z0-9-]", "", str(value or "").upper().strip())[:32]


def generate_code():
    token = secrets.token_hex(4).upper()
    return f"D2-{token[:4]}-{token[4:]}"


INVITACION_DIAS = 30
INVITACION_CUPO = 60


def get_access_config(session_id):
    with DBConn() as conn:
        row = conn.execute("""
            SELECT id, titulo, caso_id, codigo_acceso, codigo_habilitado,
                   codigo_expira_en, codigo_max_participantes,
                   (SELECT COUNT(DISTINCT lower(trim(e.alumno_id))) FROM estado_alumnos e
                    WHERE e.session_id=sesiones_actividad.id) AS participantes
            FROM sesiones_actividad WHERE id=?
        """, (int(session_id),)).fetchone()
    return dict(row) if row else None


def save_access_config(session_id, enabled=False, code="", expires="", max_participants=0):
    sid = int(session_id)
    clean_code = normalize_code(code) or generate_code()
    clean_expires = str(expires or "").strip()
    if clean_expires:
        datetime.fromisoformat(clean_expires)
    maximum = max(0, min(int(max_participants or 0), 10000))
    with DBConn() as conn:
        exists = conn.execute("SELECT 1 FROM sesiones_actividad WHERE id=?", (sid,)).fetchone()
        if not exists:
            raise ValueError("Sesión inexistente")
        previo = conn.execute(
            "SELECT codigo_acceso, codigo_habilitado FROM sesiones_actividad WHERE id=?", (sid,)).fetchone()
        # Una invitación nueva (se habilita o cambia el código) siempre sale con vencimiento y cupo.
        # Las que ya estaban activas no se tocan al guardarlas de nuevo.
        if enabled and (not previo["codigo_habilitado"] or normalize_code(previo["codigo_acceso"]) != clean_code):
            if not clean_expires:
                clean_expires = (datetime.now() + timedelta(days=INVITACION_DIAS)).isoformat(timespec="minutes")
            maximum = maximum or INVITACION_CUPO
        duplicate = conn.execute(
            "SELECT id FROM sesiones_actividad WHERE upper(codigo_acceso)=? AND id<>? LIMIT 1",
            (clean_code, sid),
        ).fetchone()
        if duplicate:
            clean_code = generate_code()
        conn.execute("""
            UPDATE sesiones_actividad
            SET codigo_acceso=?, codigo_habilitado=?, codigo_expira_en=?,
                codigo_max_participantes=?, actualizada_en=? WHERE id=?
        """, (clean_code, int(bool(enabled)), clean_expires, maximum, ahora(), sid))
    return get_access_config(sid)


def validate_access_code(code, alumno_id=None, conn=None):
    clean = normalize_code(code)
    if not clean:
        return None, "Necesitás el código de actividad indicado por el equipo docente."
    supplied = conn is not None
    with (nullcontext(conn) if supplied else DBConn()) as conn:
        lock = ' FOR UPDATE' if supplied and hasattr(conn, '_conn') else ''
        row = conn.execute("""
            SELECT id, titulo, caso_id, codigo_expira_en, codigo_max_participantes
            FROM sesiones_actividad
            WHERE upper(codigo_acceso)=? AND codigo_habilitado=1 LIMIT 1
        """ + lock, (clean,)).fetchone()
        if not row:
            return None, "El código de actividad no es válido o no está habilitado."
        data = dict(row)
        expires = (data.get("codigo_expira_en") or "").strip()
        if expires:
            try:
                if datetime.now() > datetime.fromisoformat(expires):
                    return None, "El código de actividad venció. Consultá al equipo docente."
            except ValueError:
                return None, "El código de actividad requiere revisión docente."
        maximum = int(data.get("codigo_max_participantes") or 0)
        already = alumno_id and conn.execute(
            'SELECT 1 FROM estado_alumnos WHERE lower(alumno_id)=lower(?) AND session_id=? AND caso_id=?',
            (alumno_id, data['id'], data['caso_id'])).fetchone()
        if maximum and not already:
            count = conn.execute(
                "SELECT COUNT(DISTINCT lower(trim(alumno_id))) FROM estado_alumnos WHERE session_id=?",
                (data["id"],),
            ).fetchone()[0]
            if count >= maximum:
                return None, "La actividad alcanzó el cupo configurado. Consultá al equipo docente."
    data["codigo"] = clean
    return data, None


def join_activity_by_code(alumno_id, code):
    """Alta idempotente en una actividad, sin sustituir recorridos de otros cursos."""
    user = str(alumno_id).strip().lower()
    with DBConn() as conn:
        if not hasattr(conn, '_conn'):
            conn.execute('BEGIN IMMEDIATE')
        data, error = validate_access_code(code, alumno_id=user, conn=conn)
        if error:
            return None, error
        case = conn.execute('SELECT titulo FROM casos WHERE id=? AND activo=1', (data['caso_id'],)).fetchone()
        if not case:
            return None, 'La actividad no tiene un caso disponible. Consultá al equipo docente.'
        conn.execute('INSERT INTO estado_alumnos(alumno_id,caso_id,session_id,congelado) VALUES(?,?,?,0) '
                     'ON CONFLICT(alumno_id,caso_id,session_id) DO NOTHING', (user,data['caso_id'],data['id']))
        conn.execute('UPDATE alumnos_visibilidad SET oculto=0 WHERE lower(alumno_id)=? AND caso_id=? AND session_id=?',
                     (user,data['caso_id'],data['id']))
        conn.execute('INSERT INTO accesos_por_codigo(alumno_id,session_id,codigo,t) VALUES(?,?,?,?) '
                     'ON CONFLICT(alumno_id,session_id) DO UPDATE SET codigo=excluded.codigo,t=excluded.t',
                     (user,data['id'],data['codigo'],ahora()))
        data['caso_titulo'] = case['titulo']
    return data, None


def register_code_access(alumno_id, session_id, code):
    with DBConn() as conn:
        conn.execute("""
            INSERT INTO accesos_por_codigo(alumno_id,session_id,codigo,t)
            VALUES(?,?,?,?)
            ON CONFLICT(alumno_id,session_id) DO UPDATE SET codigo=excluded.codigo,t=excluded.t
        """, ((alumno_id or "").strip().lower(), int(session_id), normalize_code(code), ahora()))


def save_student_feedback(alumno_id, session_id, case_id, claridad, utilidad, autonomia, comentario=""):
    scores = [int(claridad), int(utilidad), int(autonomia)]
    if any(v < 1 or v > 5 for v in scores):
        raise ValueError("Las valoraciones deben estar entre 1 y 5")
    comment = str(comentario or "").strip()[:1200]
    with DBConn() as conn:
        conn.execute("""
            INSERT INTO feedback_piloto(alumno_id,session_id,caso_id,claridad,utilidad,autonomia,comentario,t,actualizado_en)
            VALUES(?,?,?,?,?,?,?,?,?)
            ON CONFLICT(alumno_id,session_id,caso_id) DO UPDATE SET
                claridad=excluded.claridad, utilidad=excluded.utilidad, autonomia=excluded.autonomia,
                comentario=excluded.comentario, actualizado_en=excluded.actualizado_en
        """, ((alumno_id or "").strip(), int(session_id), int(case_id), *scores, comment, ahora(), ahora()))


def get_student_feedback(alumno_id, session_id, case_id):
    with DBConn() as conn:
        row = conn.execute("""
            SELECT claridad,utilidad,autonomia,comentario,actualizado_en FROM feedback_piloto
            WHERE lower(alumno_id)=lower(?) AND session_id=? AND caso_id=?
        """, (alumno_id, int(session_id), int(case_id))).fetchone()
    return dict(row) if row else {}


def session_metrics(session_id):
    sid = int(session_id)
    with DBConn() as conn:
        session_row = conn.execute("SELECT id,titulo,caso_id FROM sesiones_actividad WHERE id=?", (sid,)).fetchone()
        if not session_row:
            raise ValueError("Sesión inexistente")
        cid = int(session_row["caso_id"])
        total = conn.execute("SELECT COUNT(DISTINCT lower(trim(alumno_id))) FROM estado_alumnos WHERE session_id=?", (sid,)).fetchone()[0]
        def count(sql):
            return int(conn.execute(sql, (sid, cid)).fetchone()[0] or 0)
        counts = {
            "produccion_inicial": count("SELECT COUNT(DISTINCT alumno_id) FROM evidencias_aprendizaje WHERE session_id=? AND caso_id=? AND trim(coalesce(produccion_inicial,''))<>''"),
            "entrega_final": count("SELECT COUNT(DISTINCT alumno_id) FROM entregas_finales WHERE session_id=? AND caso_id=? AND trim(coalesce(contenido_entrega,''))<>''"),
            "reflexion": count("SELECT COUNT(DISTINCT alumno_id) FROM evidencias_aprendizaje WHERE session_id=? AND caso_id=? AND trim(coalesce(reflexion_metacognitiva,''))<>''"),
            "transferencia": count("SELECT COUNT(DISTINCT alumno_id) FROM evidencias_aprendizaje WHERE session_id=? AND caso_id=? AND trim(coalesce(comprobacion_posterior,''))<>''"),
            "fuentes": count("SELECT COUNT(DISTINCT alumno_id) FROM evidencias_aprendizaje WHERE session_id=? AND caso_id=? AND trim(coalesce(fuentes_contrastadas,''))<>''"),
            "autoria": count("SELECT COUNT(DISTINCT alumno_id) FROM declaraciones_autoria WHERE session_id=? AND caso_id=? AND confirmacion_autoria=1"),
            "validacion_docente": count("SELECT COUNT(DISTINCT alumno_id) FROM validaciones_docentes WHERE session_id=? AND caso_id=? AND (defensa_oral=1 OR actividad_presencial=1 OR produccion_manuscrita=1 OR preguntas_comprobacion=1)"),
            "feedback": count("SELECT COUNT(DISTINCT alumno_id) FROM feedback_piloto WHERE session_id=? AND caso_id=?"),
        }
        avg = conn.execute("SELECT AVG(claridad),AVG(utilidad),AVG(autonomia) FROM feedback_piloto WHERE session_id=? AND caso_id=?", (sid, cid)).fetchone()
    return {
        "session_id": sid, "sesion_titulo": session_row["titulo"], "caso_id": cid, "total_alumnos": int(total or 0),
        "conteos": counts,
        "tasas": {k: round((v / total * 100), 1) if total else 0 for k, v in counts.items()},
        "promedios_feedback": {"claridad": round(avg[0] or 0, 1), "utilidad": round(avg[1] or 0, 1), "autonomia": round(avg[2] or 0, 1)},
    }
