"""Bandeja de revisión por alumno/caso/sesión, sin cerrar consultas por inferencia."""
from flask import Blueprint, session, render_template
from message_channels import MESSAGE_KIND_SQL, is_acknowledgement


def pending_threads(DBConn, filtro_sql="1=1", params=()):
    with DBConn() as conn:
        rows = conn.execute(f"""
            SELECT m.*, c.titulo AS caso_titulo, e.estado AS evaluacion_estado,
                   e.actualizado_en AS evaluacion_fecha
            FROM mensajes m
            LEFT JOIN casos c ON c.id=m.caso_id
            LEFT JOIN evaluaciones_docentes e ON e.alumno_id=m.alumno_id
                 AND e.caso_id=m.caso_id AND e.session_id=m.session_id
            WHERE m.id IN (
                SELECT MAX(id) FROM mensajes WHERE ({MESSAGE_KIND_SQL})='docente'
                GROUP BY alumno_id,caso_id,session_id
            ) AND lower(trim(m.remitente))='alumno' AND {filtro_sql}
            ORDER BY m.id DESC
        """, tuple(params)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item['categoria'] = ('acuse' if is_acknowledgement(item['mensaje']) else
                             'historico' if item['evaluacion_estado']=='cerrada' else 'revisar')
        result.append(item)
    return result


def register_pending(app, DBConn, filtro=None):
    bp = Blueprint('teacher_pending', __name__)

    @bp.route('/pendientes-docentes')
    def index():
        if session.get('rol') != 'docente' or not session.get('username'):
            return 'No autorizado', 403
        # Solo las actividades en las que la cuenta tiene permiso, filtradas en la consulta.
        sql, params = filtro() if filtro else ("1=1", ())
        rows = pending_threads(DBConn, sql, params)
        return render_template('pendientes_docentes.html', rows=rows)

    app.register_blueprint(bp)
