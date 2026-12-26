"""Registro de quién consultó el recorrido individual de cada estudiante.

Anota quién, de quién, en qué actividad, por qué vía y cuándo; nunca el contenido. Las consultas
repetidas de la misma persona por la misma vía cuentan una sola vez cada diez minutos, para que la
actualización automática del panel no llene el registro. El debate grupal no es individual y no se anota.
"""
import csv
import io
import logging
from datetime import datetime, timedelta, timezone

from flask import Response, g, request, session

PANEL, IA, JUICIO = 'consulta del docente', 'análisis con IA', 'juicio docente'
PARES, LISTA, EXPORTACION = 'revisión entre pares', 'lista del curso', 'exportación de datos'
TODOS = '(toda la lista)'

# Nombre de la función de cada vista que muestra el recorrido de un estudiante.
VISTAS = {
    'api_get_historial': PANEL, 'api_ver_entrega': PANEL, 'api_docente_evidencias': PANEL,
    'api_docente_validacion': PANEL, 'api_eventos': PANEL, 'api_docente_ficha_estado': PANEL,
    'api_obtener_evaluacion_coevaluacion_docente': PANEL, 'api_obtener_evaluacion_docente': PANEL,
    'api_analizar_alumno': IA, 'api_sugerir_devolucion_docente': IA, 'api_sugerir_evaluacion_integral': IA,
    'api_sugerir_puntajes': IA, 'api_juicio_docente_historial': JUICIO, 'api_juicio_docente_preguntar': JUICIO,
    'api_lista_curso': LISTA,
}
VENTANA = timedelta(minutes=10)
logger = logging.getLogger(__name__)


def ensure_schema(db):
    with db() as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS accesos_dialogos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, t TEXT NOT NULL, usuario TEXT NOT NULL,
            alumno_id TEXT NOT NULL, session_id INTEGER, via TEXT NOT NULL)''')


def anotar(db, usuario, alumno_id, session_id, via, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    usuario, alumno_id = str(usuario or '').strip().lower(), str(alumno_id or '').strip().lower()
    if not usuario or not alumno_id:
        return
    with db() as conn:
        reciente = conn.execute(
            'SELECT id FROM accesos_dialogos WHERE usuario=? AND alumno_id=? AND via=? '
            'AND COALESCE(session_id,0)=? AND t>=?',
            (usuario, alumno_id, via, int(session_id or 0), (ahora - VENTANA).isoformat())).fetchone()
        if not reciente:
            conn.execute('INSERT INTO accesos_dialogos (t,usuario,alumno_id,session_id,via) VALUES (?,?,?,?,?)',
                         (ahora.isoformat(), usuario, alumno_id, session_id, via))


def anotar_sin_fallar(db, usuario, alumno_id, session_id, via):
    """Un problema al anotar no debe impedir la consulta."""
    try:
        anotar(db, usuario, alumno_id, session_id, via)
    except Exception:
        logger.error('No se pudo registrar una consulta de recorrido', exc_info=True)


def _celda(valor):
    """Evita que una planilla interprete un texto como fórmula."""
    texto = '' if valor is None else str(valor)
    return "'" + texto if texto[:1] in ('=', '+', '-', '@', '\t', '\r') else texto


def register(app, db, *, rol_requerido, es_administrador):
    ensure_schema(db)

    @app.after_request
    def registrar_consulta(response):
        via = VISTAS.get(request.endpoint)
        if via and response.status_code == 200 and session.get('username'):
            alumno = TODOS if via == LISTA else (request.view_args or {}).get('alumno_id')
            anotar_sin_fallar(db, session['username'], alumno, getattr(g, 'actividad_consultada', None), via)
        return response

    # POST: el correo del estudiante no queda en la dirección ni en los registros del servidor web.
    @app.route('/docente/registro_accesos', methods=['POST'])
    def descargar_registro_accesos():
        if not rol_requerido('docente') or not es_administrador():
            return 'Solo la administración puede ver el registro de accesos.', 403
        alumno = request.form.get('email', '').strip().lower()
        with db() as conn:
            filas = conn.execute(
                'SELECT t,usuario,alumno_id,session_id,via FROM accesos_dialogos '
                + ('WHERE alumno_id=? ' if alumno else '') + 'ORDER BY id DESC',
                (alumno,) if alumno else ()).fetchall()
        salida = io.StringIO()
        planilla = csv.writer(salida)
        planilla.writerow(['fecha_utc', 'quien_consulto', 'estudiante', 'actividad', 'via'])
        for f in filas:
            planilla.writerow([_celda(f[c]) for c in ('t', 'usuario', 'alumno_id', 'session_id', 'via')])
        return Response('\ufeff' + salida.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': 'attachment; filename="registro-de-accesos.csv"',
                                 'Cache-Control': 'no-store, private'})
