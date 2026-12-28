"""Borrado del recorrido de una actividad. Conserva casos, configuración y cuentas."""
import json
import re


def menciona(texto, correo):
    """True si el texto nombra exactamente ese correo, no otro que lo contenga (ana@ dentro de mariana@)."""
    return bool(correo) and bool(re.search(
        r'(?<![\w.+-])' + re.escape(correo) + r'(?![\w-]|\.\w)', str(texto or ''), flags=re.I))

SUBJECT_TABLES = (
    'mensajes', 'estado_alumnos', 'entregas_finales', 'evidencias_aprendizaje',
    'comprobaciones_diferidas', 'declaraciones_autoria', 'hitos_dialogo', 'hitos_aprendizaje',
    'lista_evidencias', 'validaciones_docentes', 'evaluaciones_docentes',
    'sugerencias_evaluacion_ia', 'juicio_docente_dialogos', 'feedback_piloto', 'apoyo_ia_correccion',
    'cleanup_coevaluaciones_duplicadas', 'alumnos_visibilidad',
)


def delete_activity_records(conn, caso_id, session_id, alumno_id=None):
    """El llamador autoriza y controla la transacción; nunca borra otra actividad."""
    tables = {r['name'] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    user = str(alumno_id).strip().lower() if alumno_id else None
    scope, params = 'caso_id=? AND session_id=?', (caso_id, session_id)
    subject = scope + (' AND lower(alumno_id)=?' if user else '')
    bound = params + ((user,) if user else ())
    counts = {}

    def remove(table, where, args):
        if table not in tables:
            return
        result = conn.execute('DELETE FROM ' + table + ' WHERE ' + where, args)
        counts[table] = counts.get(table, 0) + result.rowcount

    if 'rebuild_ia_mensajes' in tables:
        remove('rebuild_ia_marcas', 'mensaje_id IN (SELECT id FROM rebuild_ia_mensajes WHERE session_id=?'
               + (' AND lower(alumno_id)=?' if user else '') + ')', (session_id,) + ((user,) if user else ()))
        remove('rebuild_ia_mensajes', 'session_id=?' + (' AND lower(alumno_id)=?' if user else ''),
               (session_id,) + ((user,) if user else ()))
    if 'rebuild_attempts' in tables:
        remove('rebuild_feedback', 'attempt_id IN (SELECT id FROM rebuild_attempts WHERE '+subject+')', bound)
        remove('rebuild_attempts', subject, bound)
    if user:
        # Los mensajes grupales guardan alumno_id=Todos. Las devoluciones al par
        # llevan al autor/destinatario en metadatos: también son parte del recorrido.
        for row in conn.execute('SELECT id,remitente,metadatos FROM mensajes WHERE '+scope, params).fetchall():
            try:
                metadata = json.loads(row['metadatos'] or '{}')
            except (TypeError, ValueError):
                metadata = {}
            metadata = metadata if isinstance(metadata, dict) else {}
            if str(row['remitente'] or '').lower() == user or any(
                str(metadata.get(k) or '').lower() == user for k in ('revisor', 'evaluado')):
                remove('mensajes', 'id=?', (row['id'],))
        conn.execute('UPDATE estado_alumnos SET evaluando_a=NULL,alias_asignado=NULL,limite_t=NULL '
                     'WHERE '+scope+' AND lower(evaluando_a)=?', params+(user,))
    for table in SUBJECT_TABLES:
        remove(table, subject, bound)
    remove('evaluaciones_coevaluacion', scope + (' AND (lower(revisor_id)=? OR lower(evaluado_id)=?)' if user else ''),
           params + ((user,user) if user else ()))
    # Un resumen grupal puede contener derivados del alumno eliminado; se regenera.
    remove('analisis_grupales', scope, params)
    if user:
        if 'eventos_pedagogicos' in tables:
            for row in conn.execute('SELECT id,actor,detalle FROM eventos_pedagogicos WHERE '+scope, params).fetchall():
                if str(row['actor'] or '').lower() == user or menciona(row['detalle'], user):
                    remove('eventos_pedagogicos', 'id=?', (row['id'],))
    else:
        remove('eventos_pedagogicos', scope, params)
    remove('accesos_por_codigo', 'session_id=?'+(' AND lower(alumno_id)=?' if user else ''), (session_id,)+((user,) if user else ()))
    if 'lti_links' in tables:
        lti_scope = 'session_id=?'+(' AND lower(email)=?' if user else '')
        lti_args = (session_id,)+((user,) if user else ())
        remove('lti_scores', 'link_id IN (SELECT id FROM lti_links WHERE '+lti_scope+')', lti_args)
        remove('lti_links', lti_scope, lti_args)
    # decisiones_docentes es un registro legado sin actividad: no puede atribuirse
    # a este curso sin borrar datos ajenos. Tampoco se eliminan cuentas globales.
    return counts
