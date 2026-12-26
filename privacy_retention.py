"""Conservación por cierre explícito. Sin cierres inferidos ni borrado de notas.

La revisión diaria sólo informa. Aplicar una depuración requiere un plan vigente,
una copia automática reciente y confirmación explícita del operador.
"""
import calendar
import hashlib
import json
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

# El juicio docente (diálogo docente-IA sobre un estudiante) y los hitos marcados sobre el diálogo
# siguen el plazo de las conversaciones.
TRANSIENT = ('mensajes', 'eventos_pedagogicos', 'analisis_grupales', 'juicio_docente_dialogos', 'hitos_dialogo',
             'hitos_aprendizaje', 'lista_evidencias')
LEGACY_ZONE = ZoneInfo('America/Argentina/Buenos_Aires')


def parse_time(value):
    stamp = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=LEGACY_ZONE)
    return stamp.astimezone(timezone.utc)


def meses_conservacion():
    """Plazo desde el cierre. Lo fija cada institución con CONSERVACION_MESES; si falta o no es válido, 12."""
    try:
        meses = int(os.getenv('CONSERVACION_MESES', '').strip() or 12)
    except ValueError:
        return 12
    return meses if 1 <= meses <= 120 else 12


def due_date(stamp):
    total = stamp.month - 1 + meses_conservacion()
    year, month = stamp.year + total // 12, total % 12 + 1
    return stamp.replace(year=year, month=month, day=min(stamp.day, calendar.monthrange(year, month)[1]))


def ensure_schema(db):
    with db() as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS privacy_retention (
            id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL UNIQUE,
            closed_at TEXT NOT NULL, due_at TEXT NOT NULL, reason TEXT NOT NULL,
            operator TEXT NOT NULL, hold_reason TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS privacy_purge_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL,
            purged_at TEXT NOT NULL, plan_sha256 TEXT NOT NULL, counts_json TEXT NOT NULL,
            operator TEXT NOT NULL, backup_reference TEXT NOT NULL)''')


def register_close(conn, activity, closed_at, reason, operator, hold_reason='', now=None):
    now = now or datetime.now(timezone.utc)
    closed = parse_time(closed_at)
    if closed > now or not reason.strip() or not operator.strip():
        raise ValueError('Cierre no futuro, motivo y responsable obligatorios')
    if not conn.execute('SELECT id FROM sesiones_actividad WHERE id=?', (activity,)).fetchone():
        raise ValueError('Actividad inexistente')
    conn.execute('''INSERT INTO privacy_retention
        (session_id,closed_at,due_at,reason,operator,hold_reason,updated_at) VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(session_id) DO UPDATE SET closed_at=excluded.closed_at,due_at=excluded.due_at,
        reason=excluded.reason,operator=excluded.operator,hold_reason=excluded.hold_reason,
        updated_at=excluded.updated_at''',
        (activity, closed.isoformat(), due_date(closed).isoformat(), reason.strip(),
         operator.strip(), hold_reason.strip(), now.isoformat()))


def plan(conn, activity, now=None):
    now = now or datetime.now(timezone.utc)
    reasons, counts, digest = [], {}, hashlib.sha256()
    registered = conn.execute('SELECT * FROM privacy_retention WHERE session_id=?', (activity,)).fetchone()
    result = {'session_id': activity, 'eligible': False, 'blockers': reasons, 'counts': counts}
    if not registered:
        reasons.append('sin_cierre_documentado')
        return result
    registry = dict(registered)
    digest.update(json.dumps(registry, sort_keys=True).encode())
    closed = parse_time(registry['closed_at'])
    result['due_at'] = registry['due_at']
    if parse_time(registry['due_at']) > now:
        reasons.append('plazo_no_cumplido')
    if registry['hold_reason']:
        reasons.append('conservacion_excepcional_documentada')
    row = conn.execute('SELECT activa FROM sesiones_actividad WHERE id=?', (activity,)).fetchone()
    if not row or row['activa']:
        reasons.append('actividad_abierta_o_inexistente')
    pending = conn.execute("SELECT COUNT(*) AS n FROM evaluaciones_docentes WHERE session_id=? AND COALESCE(estado,'') <> 'cerrada'", (activity,)).fetchone()['n']
    if pending:
        reasons.append('evaluaciones_pendientes')

    def observe(table, rows, time_fields):
        for row in rows:
            entry = dict(row)
            digest.update(table.encode() + json.dumps(entry, sort_keys=True, default=str).encode())
            for field in time_fields:
                try:
                    if parse_time(entry.get(field)) > closed:
                        reasons.append('registros_posteriores_al_cierre')
                except (ValueError, TypeError):
                    reasons.append('fechas_ausentes_o_invalidas')

    for table in TRANSIENT:
        rows = conn.execute('SELECT * FROM ' + table + ' WHERE session_id=? ORDER BY id', (activity,)).fetchall()
        counts[table] = len(rows)
        observe(table, rows, ('t',))
    drafts = conn.execute("SELECT id,produccion_inicial,produccion_inicial_t FROM evidencias_aprendizaje WHERE session_id=? AND COALESCE(produccion_inicial,'')<>'' ORDER BY id", (activity,)).fetchall()
    counts['borradores_iniciales'] = len(drafts)
    observe('borradores_iniciales', drafts, ('produccion_inicial_t',))
    # Las entregas y notas no se borran, pero actividad posterior invalida el cierre.
    for table, fields in (('entregas_finales', ('t',)), ('evaluaciones_docentes', ('actualizado_en',))):
        observe(table, conn.execute('SELECT * FROM ' + table + ' WHERE session_id=? ORDER BY id', (activity,)).fetchall(), fields)
    result['blockers'] = sorted(set(reasons))
    result['eligible'] = not reasons and any(counts.values())
    result['plan_sha256'] = digest.hexdigest()
    return result


def validate_backup(directory, app_dir):
    directory, root = Path(directory), Path(app_dir) / 'backups' / 'automatico'
    if directory.is_symlink() or directory.resolve().parent != root.resolve():
        raise ValueError('Usá una copia automática dentro del directorio previsto')
    manifest_path = directory / 'manifest.json'
    if manifest_path.is_symlink():
        raise ValueError('Manifest no válido')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    age = datetime.now(timezone.utc) - parse_time(manifest['created_at_utc'])
    if not timedelta(0) <= age <= timedelta(hours=24):
        raise ValueError('La copia debe tener menos de 24 horas')
    db_file = directory / manifest['database']
    if db_file.is_symlink() or db_file.resolve().parent != directory.resolve():
        raise ValueError('Ruta de copia no válida')
    digest = hashlib.sha256()
    with db_file.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    if digest.hexdigest() != manifest['database_sha256']:
        raise ValueError('La integridad de la copia no coincide')
    return directory.name


def apply_plan(conn, activity, expected_hash, operator, backup_reference, now=None):
    if not operator.strip() or not backup_reference:
        raise ValueError('Responsable y copia verificada obligatorios')
    # Serializa la depuración con escrituras concurrentes y vuelve a calcular el plan.
    if hasattr(conn, '_conn'):
        conn.execute('LOCK TABLE sesiones_actividad, privacy_retention, mensajes, eventos_pedagogicos, analisis_grupales, juicio_docente_dialogos, hitos_dialogo, hitos_aprendizaje, lista_evidencias, evidencias_aprendizaje, entregas_finales, evaluaciones_docentes IN SHARE ROW EXCLUSIVE MODE')
    else:
        conn.execute('BEGIN IMMEDIATE')
    current = plan(conn, activity, now)
    if not current['eligible'] or current['plan_sha256'] != expected_hash:
        raise ValueError('Plan no vigente o no habilitado; revisá el informe nuevamente')
    for table in TRANSIENT:
        conn.execute('DELETE FROM ' + table + ' WHERE session_id=?', (activity,))
    # El registro de accesos sigue el mismo plazo; no cuenta como actividad posterior al cierre.
    tablas = {r['name'] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if 'accesos_dialogos' in tablas:
        conn.execute('DELETE FROM accesos_dialogos WHERE session_id=?', (activity,))
    conn.execute("UPDATE evidencias_aprendizaje SET produccion_inicial=NULL, produccion_inicial_t=NULL WHERE session_id=? AND COALESCE(produccion_inicial,'')<>''", (activity,))
    conn.execute('''INSERT INTO privacy_purge_audit
        (session_id,purged_at,plan_sha256,counts_json,operator,backup_reference) VALUES(?,?,?,?,?,?)''',
        (activity, (now or datetime.now(timezone.utc)).isoformat(), expected_hash,
         json.dumps(current['counts'], sort_keys=True), operator.strip(), backup_reference))
    return current
