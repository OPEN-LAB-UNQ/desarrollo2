"""Clasificación única, compatible con los nombres históricos; no reescribe datos."""
import re
import unicodedata


def message_kind(row):
    space = (row.get('espacio') or '').strip().lower()
    channel = (row.get('canal') or '').strip().lower()
    event = (row.get('tipo_evento') or '').strip().lower()
    if space == 'pares' or channel == 'evaluacion' or event in ('coevaluacion', 'coevaluacion_enviada'):
        return 'pares'
    if space == 'grupal' or channel == 'grupal' or row.get('alumno_id') == 'Todos':
        return 'grupal'
    if space in ('ia', 'alumno ↔ ia'):
        return 'ia'
    if space == 'docente':
        return 'docente'
    if channel in ('ia', 'alumno'):
        return 'ia'
    if channel in ('canal', 'docente'):
        return 'docente'
    return 'otro'


# Misma precedencia que message_kind para agregaciones PostgreSQL/SQLite.
MESSAGE_KIND_SQL = """CASE
 WHEN lower(trim(coalesce(espacio,'')))='pares' OR lower(trim(coalesce(canal,'')))='evaluacion'
      OR lower(trim(coalesce(tipo_evento,''))) IN ('coevaluacion','coevaluacion_enviada') THEN 'pares'
 WHEN lower(trim(coalesce(espacio,'')))='grupal' OR lower(trim(coalesce(canal,'')))='grupal' OR alumno_id='Todos' THEN 'grupal'
 WHEN lower(trim(coalesce(espacio,''))) IN ('ia','alumno ↔ ia') THEN 'ia'
 WHEN lower(trim(coalesce(espacio,'')))='docente' THEN 'docente'
 WHEN lower(trim(coalesce(canal,''))) IN ('ia','alumno') THEN 'ia'
 WHEN lower(trim(coalesce(canal,''))) IN ('canal','docente') THEN 'docente'
 ELSE 'otro' END"""


def is_acknowledgement(text):
    """Sólo cierres inequívocos; nunca oculta una pregunta que también agradece."""
    text = ''.join(c for c in unicodedata.normalize('NFD', text or '') if not unicodedata.combining(c))
    text = re.sub(r'[^a-z0-9 ]', '', text.lower())
    text = ' '.join(text.split())
    return text in {'gracias', 'muchas gracias', 'muchas gracias profe', 'si profe entiendo',
                    'ok', 'perfecto gracias', 'entendido', 'gracias profe'}
