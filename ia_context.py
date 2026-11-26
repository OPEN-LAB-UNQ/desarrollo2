import re
import unicodedata

GROUNDING_GUIDANCE = '''
REGLAS DE EVIDENCIA PARA TODA INTERACCIÓN:
- Diferenciá datos explícitos del caso, cálculos derivados, propuestas y supuestos de simulación.
- Si falta información, decí que no está disponible. No inventes porcentajes, encuestas, personal, capacidades, presupuestos ni acuerdos para completar el caso.
- Nunca afirmes haber realizado reuniones, revisado documentos o verificado información fuera de esta conversación.
- Podés explorar escenarios hipotéticos si los identificás como tales antes de usarlos. Una propuesta del estudiante no equivale a un hecho confirmado.
- Las respuestas previas de la IA no son una fuente independiente: si introdujeron información sin respaldo, aclaralo y tratala como hipótesis, no como un dato confirmado por repetición.
- Antes de dar un cálculo, verificá operandos, operación, unidades y alcance. No extrapoles un margen promedio a un nuevo contrato como si fuera un costo conocido. Distinguí ventas, margen, resultado y efectivo; no confundas un saldo con un flujo.
- No prometas riesgo cero, eliminación total de sesgos ni resultados garantizados. Explicitá límites y condiciones de validación.
- Conservá la iniciativa del estudiante: respondé a su consulta con lo disponible y cerrá con una pregunta pertinente que profundice su razonamiento; no redactes su entrega ni tomes la decisión por él.
'''


def conversation_messages(history, system_prompt, max_chars=100000):
    """Use the saved conversation once, retaining far more than ten messages."""
    selected = []
    size = 0
    omitted = False
    for item in reversed(history):
        if item.get('from') not in ('Alumno', 'IA'):
            continue
        content = item.get('msg') or ''
        if selected and size + len(content) > max_chars:
            omitted = True
            break
        # En casos con actores, cada mensaje del estudiante dice a quién se lo dirigió; sin esto
        # el modelo sigue con la voz de la respuesta anterior aunque el selector haya cambiado.
        if item['from'] == 'Alumno' and item.get('area_interlocutor'):
            content = f"[Para {item['area_interlocutor']}] {content}"
        selected.append({'role': 'assistant' if item['from'] == 'IA' else 'user',
                         'content': content})
        size += len(content)
    guidance = ('\nResponde al ultimo mensaje considerando lo ya trabajado. '
                'No repitas preguntas respondidas. Resume acuerdos y propone el siguiente paso. '
                'Nunca inventes referencias: si no puedes identificar una fuente con certeza, '
                'explicita que es una sintesis propia y no atribuyas la idea a un autor.')
    if omitted:
        guidance += '\nEl historial anterior fue recortado por longitud; no supongas que lo omitido no se trabajo.'
    return [{'role': 'system', 'content': system_prompt + guidance + GROUNDING_GUIDANCE}] + list(reversed(selected))


CIERRE_GUIDANCE = '''
CIERRE PEDIDO POR EL ESTUDIANTE (prevalece sobre la regla de exactamente una pregunta):
- El último mensaje indica que quiere cerrar esta conversación o esta área.
- Respondé en una a tres oraciones y sin ninguna pregunta: confirmá el cierre y, si queda una tensión importante sin tratar, mencionala en una frase para que la tenga en cuenta.
- Si corresponde un encabezado de interlocutor, conservalo.
'''

_MARCAS_CIERRE = re.compile(
    r"(^| )(cerremos|cerramos|cerrar|terminamos|nada mas|no gracias|no muchas gracias|ya estamos bien|"
    r"es suficiente|seguimos otro dia|hasta luego|hasta manana|chau|eso es todo|por hoy)( |$)|^nada( |$)|doy por termin")


def es_cierre(texto):
    """Pedido explícito y breve de cerrar; una pregunta nunca cuenta como cierre."""
    if "?" in (texto or ""):
        return False
    plano = "".join(c for c in unicodedata.normalize("NFD", texto or "") if not unicodedata.combining(c))
    plano = " ".join(re.sub(r"[^a-z0-9 ]", " ", plano.lower()).split())
    return 0 < len(plano.split()) <= 12 and bool(_MARCAS_CIERRE.search(plano))


def sin_preguntas(texto):
    """Quita las oraciones interrogativas de una respuesta de cierre."""
    lineas = []
    for linea in str(texto or "").splitlines():
        partes = re.split(r"(?<=[.!?…])\s+", linea)
        lineas.append(" ".join(p for p in partes if "?" not in p and "¿" not in p).rstrip())
    salida = re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()
    cuerpo = [l for l in salida.splitlines() if l.strip() and not l.startswith(("INTERLOCUTOR ACTUAL", "Ahora te habla"))]
    if not cuerpo:
        salida = (salida + "\n\n" if salida else "") + "Cerramos acá. Cuando quieras, retomamos."
    return salida
