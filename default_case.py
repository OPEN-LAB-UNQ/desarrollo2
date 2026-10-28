import json
from datetime import datetime

from db_backend import using_postgresql


def assign_new_student(conn, username, session_id=None):
    """Called only at student login, after checking existing case assignments."""
    user = username.strip().lower()
    if not user:
        return False
    # SQLite necesita tomar el bloqueo de escritura antes de comprobar si el
    # alumno ya existe. En PostgreSQL usamos un advisory lock transaccional por
    # usuario: evita altas simultaneas duplicadas sin ejecutar sintaxis propia
    # de SQLite (BEGIN IMMEDIATE).
    if using_postgresql():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (f"desarrollo2:alta:{user}",))
    else:
        conn.execute('BEGIN IMMEDIATE')
    setting = {}
    if session_id is None:
        config = conn.execute("SELECT valor FROM configuracion WHERE clave='new_student_default_case'").fetchone()
        if not config:
            return False
        setting = json.loads(config[0])
        if not setting.get('enabled'):
            return False
        sid = int(setting['session_id'])
    else:
        sid = int(session_id)
    target = conn.execute(
        'SELECT s.caso_id, s.titulo FROM sesiones_actividad s JOIN casos c ON c.id=s.caso_id WHERE s.id=? AND c.activo=1',
        (sid,),
    ).fetchone()
    if not target:
        return False
    cid = int(target['caso_id'])
    # Existing records, including unassigned legacy users, must not be reassigned.
    for table in ('estado_alumnos', 'mensajes', 'entregas_finales', 'evaluaciones_docentes', 'alumnos_visibilidad'):
        if conn.execute(f'SELECT 1 FROM {table} WHERE lower(trim(alumno_id))=? LIMIT 1', (user,)).fetchone():
            return False
    if conn.execute('SELECT 1 FROM eventos_pedagogicos WHERE lower(trim(actor))=? LIMIT 1', (user,)).fetchone():
        return False
    now = datetime.now().isoformat()
    conn.execute('INSERT INTO estado_alumnos (alumno_id,caso_id,session_id,congelado) VALUES (?,?,?,0)', (user,cid,sid))
    greeting = setting.get('greeting') or f"Bienvenido/a a {target['titulo']}. Leé la consigna y registrá tu propio razonamiento antes de avanzar."
    conn.execute("INSERT INTO mensajes (alumno_id,remitente,canal,mensaje,t,caso_id,espacio,tipo_evento,metadatos,session_id) VALUES (?,'IA','Alumno',?,?,?,'IA','bienvenida_automatica','{}',?)", (user,greeting,now,cid,sid))
    return True
