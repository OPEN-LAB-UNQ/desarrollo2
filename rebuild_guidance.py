"""Apoyos locales para Rebuild: orientan la lectura, nunca califican.

No llama proveedores de IA ni escribe mensajes. Las coincidencias léxicas
son pistas inspeccionables, no detección de pensamiento ni de intenciones.
"""
import re
import unicodedata
from message_channels import message_kind

CONTROL_QUESTION = ('¿Qué partes de tu propuesta sostendrías aunque no las exigieran '
                    'la consigna ni el docente, y cuáles incorporaste principalmente '
                    'para cumplir? Explicá tus razones; ambas cosas pueden coexistir.')
QUESTION_LABELS = ('Recorrido', 'Decisión', 'Cambio de condiciones', 'Posición propia y consigna')

GUIDE = (
    ('Recorrido', 'Enumera pasos o repite la secuencia sin explicar por qué ocurrió.',
     'Reconstruye los principales giros del proceso y vincula acciones con razones.',
     'Puede rehacer el recorrido por otra vía, identifica alternativas descartadas y explica qué decisiones fueron decisivas.'),
    ('Decisión', 'Nombra una elección pero no puede justificarla, o la atribuye sin examen a la herramienta.',
     'Explica los criterios que guiaron la elección y reconoce consecuencias de haber elegido otra alternativa.',
     'Compara alternativas, explicita límites y puede indicar qué evidencia o argumento lo llevaría a revisar la decisión.'),
    ('Cambio de condiciones', 'Repite la posición original sin explicar por qué el cambio no la afecta, o la abandona sin poder reorganizar el argumento.',
     'Ajusta el razonamiento a la nueva premisa u objeción y explica qué parte de la posición cambia.',
     'Reconstruye una posición coherente ante el cambio, distingue qué conserva y qué abandona, y explicita condiciones para una revisión posterior.'),
)

TRAJECTORY_FIELDS = (
    ('initial', 'Posición inicial', 'Qué sostenía al comenzar; indicá el mensaje o la producción que lo muestra.'),
    ('turn', 'Objeción o giro', 'Qué alternativa, evidencia o pregunta modificó el recorrido; citá el intercambio.'),
    ('final', 'Posición de la entrega', 'Qué sostuvo al entregar y con qué razones.'),
    ('present', 'Posición actual', 'Qué conserva, modifica, rechaza o deja en suspenso en esta reconstrucción.'),
)

# No es una clasificación del estudiante: solo propone preguntas sobre palabras
# del registro que el docente debe leer en contexto.
SIGNALS = (
    ('Alternativas', r'\b(alternativa\w*|otra opcion|descart\w*)\b',
     '¿Qué alternativa consideraste en ese momento, por qué la descartaste y qué haría que la reconsideraras?'),
    ('Revisión', r'\b(cambi\w*|revis\w*|reformul\w*|rectific\w*)\b',
     '¿Qué cambió en tu posición en ese tramo y qué razones justificaron conservar o modificar la propuesta?'),
    ('Límites y objeciones', r'\b(supuesto\w*|contradic\w*|no estoy de acuerdo|limite\w*|objecion\w*)\b',
     'Identificá el supuesto discutido en ese intercambio. Si dejara de cumplirse, ¿qué conservarías y qué revisarías?'),
    ('Evidencias', r'\b(evidencia\w*|fuente\w*|comprobar|verificar|datos faltantes)\b',
     '¿Qué evidencia necesitabas allí y cómo afectaría tu decisión que esa evidencia fuera contraria a lo esperado?'),
)


def normalize(value):
    return ''.join(c for c in unicodedata.normalize('NFD', value.lower())
                   if not unicodedata.combining(c))


def reading_support(history, student_id):
    """Diversifica pistas (máximo dos por tipo). Deja visible el historial entero.

    Solo usa turnos inequívocos del alumno en el canal IA. Nunca interpreta como
    decisión del estudiante una frase de la IA o de su chat privado con el docente.
    """
    candidates = []
    for label, pattern, question in SIGNALS:
        count = 0
        for row in history:
            if message_kind(row) != 'ia':
                continue
            sender = (row.get('remitente') or '').strip()
            if sender.lower() not in ('alumno', 'estudiante', str(student_id).lower()):
                continue
            source = row.get('mensaje') or ''
            match = re.search(pattern, normalize(source))
            if not match:
                continue
            # Un fragmento alrededor de la señal, no una cita inventada por un modelo.
            start = max(0, match.start() - 100)
            end = min(len(source), match.end() + 240)
            excerpt = ('…' if start else '') + source[start:end] + ('…' if end < len(source) else '')
            candidates.append(dict(label=label, message_id=row['id'], date=row.get('t'),
                                   excerpt=excerpt, reason='Coincidencia de vocabulario: ' + match.group(0),
                                   question=question))
            count += 1
            if count == 2:
                break
    return candidates


def compose_feedback(form):
    """Guarda la lectura validada por el docente en el mecanismo de devolución existente."""
    main = form.get('feedback', '').strip()
    if not main:
        raise ValueError('Escribí una devolución antes de guardar la lectura del recorrido.')
    pieces = [main]
    for key, title, _ in TRAJECTORY_FIELDS:
        value = form.get('trajectory_' + key, '').strip()
        if value:
            pieces.append(title + ':\n' + value)
    result = '\n\n'.join(pieces)
    if len(result) > 20000:
        raise ValueError('La devolución y la trayectoria juntas admiten hasta 20000 caracteres.')
    return result
