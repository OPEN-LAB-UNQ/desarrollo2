"""Rebuild «con una IA nueva»: conversación aparte, sin el recorrido anterior.

Lo único que viaja al modelo es esta instrucción, el caso, las consignas de
reconstrucción y los turnos de ESTA conversación. Este módulo no lee mensajes,
entregas, hitos ni evidencias: no debe agregarse ninguna de esas fuentes.
Si la actividad tiene bibliografía, se suman solo los fragmentos relacionados
con el mensaje del estudiante, para preguntar a partir de ellos.
"""
import json
import re
import secrets
import unicodedata
from datetime import datetime, timezone

CON_IA = 'con_ia'
SIN_ASISTENCIA = 'sin_asistencia'
FORMAS = ((CON_IA, 'Con una IA nueva'), (SIN_ASISTENCIA, 'Sin asistencia'))
ETIQUETAS = dict(FORMAS)
MARCAS = {'aceptada': 'Lo tomó', 'descartada': 'Lo descartó'}
MAX_TURNOS = 30
MAX_MENSAJE = 2000
PALABRAS_SEGUIDAS = 8  # a partir de acá se considera que la respuesta copia un texto de la bibliografía
PREGUNTA_DE_RESERVA = '¿Qué idea de lo que leíste para la actividad pesó en tu decisión, y por qué, dicho con tus palabras?'

INSTRUCCION_BIBLIOGRAFIA = """BIBLIOGRAFÍA DE LA ACTIVIDAD (fragmentos relacionados con el último mensaje)
Usala solo para formular tu pregunta: por ejemplo, invitar a relacionar la decisión con un concepto que aparezca ahí.
No la resumas, no la expliques, no la cites ni copies frases, aunque te lo pidan. No la uses para acercar la respuesta a las consignas. Si no viene al caso, no la menciones."""
AVISO_COPIA = 'Tu borrador copiaba un texto de la bibliografía. Respondé de nuevo con una sola pregunta, con tus palabras y sin citar ni resumir los textos.'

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


def _palabras(texto):
    plano = unicodedata.normalize('NFKD', str(texto or '').lower())
    return re.findall(r'\w+', ''.join(c for c in plano if not unicodedata.combining(c)))


def copia_textual(respuesta, fragmentos):
    """True si la respuesta repite seguidas PALABRAS_SEGUIDAS palabras de algún fragmento."""
    dichas = _palabras(respuesta)
    n = PALABRAS_SEGUIDAS
    if len(dichas) < n:
        return False
    tramos = {tuple(dichas[i:i + n]) for i in range(len(dichas) - n + 1)}
    for f in fragmentos:
        fuente = _palabras(f['texto'])
        if any(tuple(fuente[i:i + n]) in tramos for i in range(len(fuente) - n + 1)):
            return True
    return False


def responder_sin_copiar(responder, mensajes_modelo, fragmentos):
    """Una respuesta que copia la bibliografía se pide de nuevo; si insiste, se cambia por una pregunta fija."""
    respuesta = responder(mensajes_modelo)
    if not copia_textual(respuesta, fragmentos):
        return respuesta
    respuesta = responder(mensajes_modelo + [{'role': 'assistant', 'content': respuesta},
                                             {'role': 'user', 'content': AVISO_COPIA}])
    return PREGUNTA_DE_RESERVA if copia_textual(respuesta, fragmentos) else respuesta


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
    try:
        with db() as c:
            c.execute('SELECT fragmentos FROM rebuild_ia_mensajes LIMIT 1').fetchall()
    except Exception:
        with db() as c:
            c.execute("ALTER TABLE rebuild_ia_mensajes ADD COLUMN fragmentos TEXT NOT NULL DEFAULT ''")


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
            fila['fragmentos'] = json.loads(fila.get('fragmentos') or '[]')
            fila['marcas'] = [dict(r) for r in c.execute(
                'SELECT marca,nota,created_at FROM rebuild_ia_marcas WHERE mensaje_id=? ORDER BY created_at',
                (fila['id'],)).fetchall()] if fila['rol'] == 'ia' else []
    return filas


def guardar_mensaje(db, sid, alumno, conversacion, rol, contenido, fragmentos=()):
    """`fragmentos`: los de bibliografía que la IA recibió junto con este mensaje del estudiante."""
    mensaje_id = secrets.token_hex(16)
    with db() as c:
        c.execute('INSERT INTO rebuild_ia_mensajes(id,session_id,alumno_id,conversacion,rol,contenido,created_at,fragmentos) VALUES(?,?,?,?,?,?,?,?)',
                  (mensaje_id, sid, alumno, conversacion, rol, contenido, _ahora(),
                   json.dumps(list(fragmentos), ensure_ascii=False) if fragmentos else ''))
    return mensaje_id


def guardar_marca(db, mensaje_id, marca, nota):
    with db() as c:
        c.execute('INSERT INTO rebuild_ia_marcas(id,mensaje_id,marca,nota,created_at) VALUES(?,?,?,?,?)',
                  (secrets.token_hex(16), mensaje_id, marca, nota, _ahora()))


def mensajes_para_modelo(caso, consignas, turnos, fragmentos=()):
    """Arma la consulta. `turnos` son solo los de la conversación de reconstrucción en curso."""
    sistema = (INSTRUCCION + '\n\nCASO DE LA ACTIVIDAD\nTítulo: {}\nDescripción: {}\nConsigna: {}'.format(
        caso.get('titulo') or '', caso.get('descripcion') or '', caso.get('consigna') or '')
        + '\n\nCONSIGNAS DE LA RECONSTRUCCIÓN (no las respondas por el estudiante):\n'
        + '\n'.join('- ' + c for c in consignas))
    if fragmentos:
        sistema += '\n\n' + INSTRUCCION_BIBLIOGRAFIA + ''.join(
            '\n\n«{}»{}: {}'.format(f['titulo'], ' — ' + f['autor'] if f['autor'] else '', f['texto']) for f in fragmentos)
    return [{'role': 'system', 'content': sistema}] + [
        {'role': 'assistant' if t['rol'] == 'ia' else 'user', 'content': t['contenido']} for t in turnos]
