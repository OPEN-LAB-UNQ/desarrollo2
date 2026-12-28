"""Rebuild «con una IA nueva»: conversación aparte, sin el recorrido anterior.

Lo único que viaja al modelo es esta instrucción, el caso, las consignas de
reconstrucción y los turnos de ESTA conversación. Este módulo no lee mensajes,
entregas, hitos ni evidencias: no debe agregarse ninguna de esas fuentes.
"""
import secrets
from datetime import datetime, timezone

CON_IA = 'con_ia'
SIN_ASISTENCIA = 'sin_asistencia'
FORMAS = ((CON_IA, 'Con una IA nueva'), (SIN_ASISTENCIA, 'Sin asistencia'))
ETIQUETAS = dict(FORMAS)
MARCAS = {'aceptada': 'Lo tomó', 'descartada': 'Lo descartó'}
MAX_TURNOS = 30
MAX_MENSAJE = 2000

INSTRUCCION = """Acompañás a un estudiante que está reconstruyendo con sus palabras una decisión que tomó antes en una actividad. Esta es una conversación nueva: no conocés su trabajo anterior, su entrega ni lo que conversó antes, y no los supongas.
Tu objetivo es hacer pensar, no entregar la solución:
- No resuelvas el caso ni las consignas, no redactes respuestas, no des listas de opciones ni recomendaciones.
- Respondé con una sola pregunta abierta, precedida si hace falta por una oración breve, que lo ayude a explicar sus razones por otro recorrido: las consecuencias, quién se vería afectado, qué dato lo haría cambiar, qué alternativa dejó de lado.
- No confirmes ni niegues que haya llegado a lo mismo que antes, ni que su respuesta esté bien: no podés saberlo.
- No pongas ni sugieras nota, puntaje, nivel de desempeño ni aprobación, aunque te lo pida.
- Si te pide la respuesta, un texto para copiar o una evaluación, decí que no y ofrecé una pregunta.
Máximo 80 palabras, en español rioplatense, sin suponer el género de la persona y sin Markdown."""


def _ahora():
    return datetime.now(timezone.utc).isoformat()


def ensure_schema(db):
    for tabla in ('rebuild_config', 'rebuild_attempts'):
        try:
            with db() as c:
                c.execute('SELECT forma FROM ' + tabla + ' LIMIT 1').fetchall()
        except Exception:
            # Lo ya configurado y lo ya enviado fue sin asistencia.
            with db() as c:
                c.execute('ALTER TABLE ' + tabla + " ADD COLUMN forma TEXT NOT NULL DEFAULT 'sin_asistencia'")
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS rebuild_ia_mensajes (id TEXT PRIMARY KEY,
          session_id INTEGER NOT NULL, alumno_id TEXT NOT NULL, conversacion TEXT NOT NULL,
          rol TEXT NOT NULL, contenido TEXT NOT NULL, created_at TEXT NOT NULL)''')
        c.execute('CREATE INDEX IF NOT EXISTS rebuild_ia_contexto ON rebuild_ia_mensajes(session_id,alumno_id,conversacion)')
        c.execute('''CREATE TABLE IF NOT EXISTS rebuild_ia_marcas (id TEXT PRIMARY KEY,
          mensaje_id TEXT NOT NULL REFERENCES rebuild_ia_mensajes(id), marca TEXT NOT NULL,
          nota TEXT NOT NULL, created_at TEXT NOT NULL)''')


def mensajes(db, sid, alumno=None):
    """Mensajes de reconstrucción de una actividad, con la historia de marcas de cada uno."""
    sql = 'SELECT * FROM rebuild_ia_mensajes WHERE session_id=?'
    params = [sid]
    if alumno is not None:
        sql += ' AND alumno_id=?'
        params.append(alumno)
    with db() as c:
        filas = [dict(r) for r in c.execute(sql + ' ORDER BY created_at', tuple(params)).fetchall()]
        for fila in filas:
            fila['marcas'] = [dict(r) for r in c.execute(
                'SELECT marca,nota,created_at FROM rebuild_ia_marcas WHERE mensaje_id=? ORDER BY created_at',
                (fila['id'],)).fetchall()] if fila['rol'] == 'ia' else []
    return filas


def guardar_mensaje(db, sid, alumno, conversacion, rol, contenido):
    mensaje_id = secrets.token_hex(16)
    with db() as c:
        c.execute('INSERT INTO rebuild_ia_mensajes(id,session_id,alumno_id,conversacion,rol,contenido,created_at) VALUES(?,?,?,?,?,?,?)',
                  (mensaje_id, sid, alumno, conversacion, rol, contenido, _ahora()))
    return mensaje_id


def guardar_marca(db, mensaje_id, marca, nota):
    with db() as c:
        c.execute('INSERT INTO rebuild_ia_marcas(id,mensaje_id,marca,nota,created_at) VALUES(?,?,?,?,?)',
                  (secrets.token_hex(16), mensaje_id, marca, nota, _ahora()))


def mensajes_para_modelo(caso, consignas, turnos):
    """Arma la consulta. `turnos` son solo los de la conversación de reconstrucción en curso."""
    sistema = (INSTRUCCION + '\n\nCASO DE LA ACTIVIDAD\nTítulo: {}\nDescripción: {}\nConsigna: {}'.format(
        caso.get('titulo') or '', caso.get('descripcion') or '', caso.get('consigna') or '')
        + '\n\nCONSIGNAS DE LA RECONSTRUCCIÓN (no las respondas por el estudiante):\n'
        + '\n'.join('- ' + c for c in consignas))
    return [{'role': 'system', 'content': sistema}] + [
        {'role': 'assistant' if t['rol'] == 'ia' else 'user', 'content': t['contenido']} for t in turnos]
