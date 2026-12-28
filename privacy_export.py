"""Preparación restringida de solicitudes de acceso. No entrega automática al alumno."""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Explicit subject selectors; no full-database export or configurable SQL identifiers.
SUBJECT_TABLES = {
    'mensajes': ('alumno_id',), 'entregas_finales': ('alumno_id',),
    'evaluaciones_docentes': ('alumno_id',), 'evaluaciones_coevaluacion': ('revisor_id', 'evaluado_id'),
    'estado_alumnos': ('alumno_id',), 'evidencias_aprendizaje': ('alumno_id',),
    'comprobaciones_diferidas': ('alumno_id',), 'declaraciones_autoria': ('alumno_id',),
    'validaciones_docentes': ('alumno_id',), 'sugerencias_evaluacion_ia': ('alumno_id',),
    'alumnos_visibilidad': ('alumno_id',), 'feedback_piloto': ('alumno_id',),
    'accesos_por_codigo': ('alumno_id',), 'rebuild_attempts': ('alumno_id',), 'rebuild_ia_mensajes': ('alumno_id',),
    'privacy_acknowledgments': ('username',), 'decisiones_docentes': ('alumno_id',),
    'eventos_pedagogicos': ('actor',), 'cleanup_coevaluaciones_duplicadas': ('alumno_id',),
    'juicio_docente_dialogos': ('alumno_id',), 'hitos_dialogo': ('alumno_id',),
    'hitos_aprendizaje': ('alumno_id',), 'lista_evidencias': ('alumno_id',), 'apoyo_ia_correccion': ('alumno_id',),
    'accesos_dialogos': ('alumno_id',),
}
FORBIDDEN = {'password_hash', 'token_hash', 'password_version', 'auth_token', 'codigo',
             'codigo_acceso', 'api_key', 'smtp_password', 'secret', 'secret_key'}
REVIEW_FIELDS = {'mensaje', 'contenido_entrega', 'devolucion', 'observaciones', 'detalle',
                 'payload_json', 'metadatos', 'questions', 'answers', 'feedback', 'sugerencia_ia', 'contenido', 'nota', 'fragmentos', 'motivo', 'ayudo', 'distinto'}


def _clean(record):
    return {k: v for k, v in dict(record).items() if k.lower() not in FORBIDDEN}


def collect(conn, email):
    email = str(email).strip().lower()
    if len(email) > 254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise ValueError('Identificador de correo válido requerido')
    existing = {r['name'] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    result = {'format_version': 1, 'status': 'BORRADOR_INTERNO_NO_ENTREGAR_SIN_REVISION',
              'subject_identifier': email, 'generated_at': datetime.now(timezone.utc).isoformat(),
              'records': {}, 'missing_tables': [], 'requires_human_review': True,
              'limitations': [
                  'Búsqueda por identificador exacto normalizado; revisar identidades históricas alternativas.',
                  'No busca menciones en textos de otras personas ni archivos externos, logs, correos o proveedores.',
                  'Revisar terceros, coevaluaciones, textos libres, observaciones y fuentes antes de entregar.',
                  'No equivale a consentimiento de investigación ni habilita publicar los registros.',
              ]}
    if 'auth_accounts' in existing:
        result['records']['auth_accounts'] = [_clean(r) for r in conn.execute(
            'SELECT id,email,role,enabled,must_change,created_at,updated_at FROM auth_accounts WHERE lower(trim(email))=?', (email,)).fetchall()]
    for table, selectors in SUBJECT_TABLES.items():
        if table not in existing:
            result['missing_tables'].append(table)
            continue
        columns = [r['name'] for r in conn.execute('PRAGMA table_info(' + table + ')').fetchall()]
        selected = [c for c in columns if c.lower() not in FORBIDDEN]
        if not all(c in columns for c in selectors):
            raise RuntimeError('Unexpected subject schema: ' + table)
        where = ' OR '.join('lower(trim("' + c + '"))=?' for c in selectors)
        query = 'SELECT ' + ','.join('"' + c + '"' for c in selected) + ' FROM "' + table + '" WHERE ' + where
        result['records'][table] = [_clean(r) for r in conn.execute(query, (email,) * len(selectors)).fetchall()]
    turnos = [r['id'] for r in result['records'].get('rebuild_ia_mensajes', [])]
    if 'rebuild_ia_marcas' in existing and turnos:
        result['records']['rebuild_ia_marcas'] = [_clean(r) for r in conn.execute(
            'SELECT * FROM rebuild_ia_marcas WHERE mensaje_id IN (' + ','.join('?' for _ in turnos) + ')', turnos).fetchall()]
    attempts = [r['id'] for r in result['records'].get('rebuild_attempts', [])]
    if 'rebuild_feedback' in existing and attempts:
        result['records']['rebuild_feedback'] = [_clean(r) for r in conn.execute(
            'SELECT * FROM rebuild_feedback WHERE attempt_id IN (' + ','.join('?' for _ in attempts) + ')', attempts).fetchall()]
    sessions = sorted({int(r['session_id']) for records in result['records'].values() for r in records if r.get('session_id') is not None})
    if sessions and 'privacy_retention' in existing:
        result['records']['privacy_retention'] = [_clean(r) for r in conn.execute(
            'SELECT session_id,closed_at,due_at,hold_reason FROM privacy_retention WHERE session_id IN (' + ','.join('?' for _ in sessions) + ')', sessions).fetchall()]
    result['counts'] = {table: len(rows) for table, rows in result['records'].items()}
    result['review_note'] = 'No está anonimizado. Solo acceso del operador autorizado. No publicar ni enviar automáticamente.'
    return result


def register(app, db, *, rol_requerido, es_administrador, log_evento):
    """Descarga desde el panel, solo para la administración. Es un borrador: se revisa antes de entregarlo."""
    from flask import Response, request, session
    import registro_accesos

    @app.context_processor
    def exportacion_en_plantillas():
        return {'puede_exportar_datos': es_administrador}

    # POST: el correo de la persona no queda en la dirección ni en los registros del servidor web.
    @app.route('/docente/exportar_estudiante', methods=['POST'])
    def exportar_estudiante():
        if not rol_requerido('docente') or not es_administrador():
            return 'Solo la administración puede exportar datos.', 403
        try:
            with db() as conn:
                datos = collect(conn, request.form.get('email', ''))
        except ValueError as e:
            return str(e), 400
        registro_accesos.anotar_sin_fallar(db, session.get('username'), datos['subject_identifier'], None, registro_accesos.EXPORTACION)
        log_evento('exportacion_datos', str(session.get('username') or ''),
                   'Exportó los datos de una persona para responder un pedido.')
        nombre = 'datos-estudiante-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M') + '.json'
        return Response(json.dumps(datos, ensure_ascii=False, indent=2, default=str), mimetype='application/json',
                        headers={'Content-Disposition': 'attachment; filename="' + nombre + '"',
                                 'Cache-Control': 'no-store, private'})


def save_review_bundle(folder, result, operator):
    folder = Path(folder)
    if not operator.strip():
        raise ValueError('Operador requerido')
    # A restrictive existing parent is required; never create a public export path.
    if folder.parent.is_symlink() or folder.parent.resolve() != folder.parent or folder.parent.stat().st_mode & 0o077:
        raise ValueError('Directorio padre privado 0700 requerido')
    folder.mkdir(mode=0o700)
    result['operator'] = operator
    result['review_due_at'] = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    path = folder / 'revision-interna.json'
    with path.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, default=str)
    path.chmod(0o600)
    checklist = folder / 'LEER-ANTES-DE-ENTREGAR.txt'
    checklist.write_text(
        'BORRADOR INTERNO: NO ENTREGAR ESTE ARCHIVO SIN REVISION.\n'
        '1. Verificar identidad, alcance y plazo legal de la solicitud.\n'
        '2. Revisar tablas faltantes e identificadores históricos, adjuntos, logs y proveedores.\n'
        '3. Separar datos de terceros y revisar cada texto/coevaluación/observación.\n'
        '4. Preparar copia comprensible, canal seguro y registrar la respuesta.\n'
        '5. Revisar/eliminar este borrador al terminar; revisión operativa dentro de 7 días.\n'
        'No hay envío, enlace público, firma institucional ni aprobación automática.\n', encoding='utf-8')
    checklist.chmod(0o600)
    return path
