"""Minimización local antes de enviar texto a un proveedor. No anonimiza relatos."""
import html
import json
import re


class ProveedorIAError(RuntimeError):
    """Falla del proveedor elegido, con un mensaje sin partes del pedido (apto para mostrar)."""

EMAIL = re.compile(r"(?<![\w@])[\w.!#$%&'*+/=?^`{|}~-]+@(?:[\w-]+\.)+[\w-]{2,63}\b", re.UNICODE)
DOCUMENT = re.compile(r"\b(DNI|CUIT|CUIL|pasaporte)\s*[:#=]?\s*((?:\d[ .-]?){6,12}\d)\b", re.I)
PHONE = re.compile(r"\b(tel(?:[ée]fono)?\.?|celular|whatsapp)\s*[:=]?\s*(\+?[\d(][\d() .-]{6,24}\d)", re.I)


def minimize_text(text, identifiers=()):
    if not isinstance(text, str):
        raise TypeError('Sólo se admite contenido textual')
    text = html.unescape(text)
    for identifier in sorted(set(str(v).strip() for v in identifiers if v), key=len, reverse=True):
        if len(identifier) >= 3:
            text = re.sub(r'(?<!\w)' + re.escape(identifier) + r'(?!\w)', '[identificador omitido]', text, flags=re.I)
    text = EMAIL.sub('[correo omitido]', text)
    text = DOCUMENT.sub(lambda m: m.group(1) + ': [documento omitido]', text)
    return PHONE.sub(lambda m: m.group(1) + ': [teléfono omitido]', text)


def private_completion(client, *, messages, identifiers=(), provider='openai', **kwargs):
    # Lista explícita de campos: no reenviar name, user, metadata u otros identificadores.
    clean = []
    for message in messages:
        if message.get('role') not in ('system', 'user', 'assistant'):
            raise ValueError('Rol no admitido en el acompañamiento textual')
        clean.append({'role': message['role'], 'content': minimize_text(message['content'], identifiers)})
    for field in ('user', 'metadata', 'safety_identifier', 'prompt_cache_key', 'store'):
        kwargs.pop(field, None)
    if provider == 'openai':
        kwargs['store'] = False  # No activa Zero Data Retention ni elimina registros de abuso.
    try:
        return client.chat.completions.create(messages=clean, **kwargs)
    except Exception:
        # Los errores del proveedor pueden incluir partes del pedido. No propagarlos al navegador/journal.
        raise RuntimeError('El proveedor de IA no pudo completar la solicitud. Intentá nuevamente.') from None


def json_de_respuesta(texto):
    """Objeto JSON de la respuesta. Algunos modelos locales lo envuelven en ```json ... ```."""
    texto = texto.strip() if isinstance(texto, str) else ''
    bloque = re.match(r'^```(?:json)?\s*(.*?)\s*```$', texto, re.S | re.I)
    if bloque:
        texto = bloque.group(1)
    try:
        data = json.loads(texto)
    except ValueError:
        inicio, fin = texto.find('{'), texto.rfind('}')
        if inicio < 0 or fin <= inicio:
            raise ProveedorIAError('La IA respondió en un formato que no se pudo leer. Intentá nuevamente.') from None
        try:
            data = json.loads(texto[inicio:fin + 1])
        except ValueError:
            raise ProveedorIAError('La IA respondió en un formato que no se pudo leer. Intentá nuevamente.') from None
    if not isinstance(data, dict):
        raise ProveedorIAError('La IA respondió en un formato que no se pudo leer. Intentá nuevamente.')
    return data


def educational_history(history, limit):
    """Roles genéricos: sólo intercambio IA, sin avisos del sistema ni etiquetas automáticas."""
    selected = [m for m in history if m.get('from') in ('Alumno', 'IA')][-limit:]

    def rol(m):
        if m['from'] == 'Alumno':
            return 'Estudiante'
        # Respuestas que escribió el docente desde el lugar de la IA: el análisis no se las atribuye a la IA.
        return 'Docente (respondiendo como IA)' if m.get('tipo_evento') == 'respuesta_docente_como_ia' else 'IA'
    return '\n'.join(rol(m) + ': ' + str(m.get('msg') or '') for m in selected)


# Tipos de evento de versiones anteriores que clasificaban al estudiante de forma automática. Ya no se generan;
# si quedan registros, se muestran neutros y no como evidencia de conducta.
CLASIFICACIONES_AUTOMATICAS_HEREDADAS = ('ALERTA_IA', 'ALERTA_IA_AUTOMATICA')


def public_event(event):
    """Conservar el original en base, sin presentar una etiqueta automática como evidencia."""
    result = dict(event)
    if result.get('tipo') in CLASIFICACIONES_AUTOMATICAS_HEREDADAS:
        result.update(tipo='REGISTRO_AUTOMATICO_NO_VALIDADO',
            detalle='Clasificación automática no validada. No constituye evidencia de conducta ni debe fundamentar una calificación.',
            clasificacion_automatica=True)
    return result
