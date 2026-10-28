import json
import logging
import os

from openai import OpenAI
from prompts_pedagogicos import PROMPT_ANALISIS_GRUPAL
from ai_privacy import private_completion, json_de_respuesta, ProveedorIAError

logger = logging.getLogger(__name__)


def analizar_chat_grupal(historial_mensajes, client=None, completar=None):
    """completar(identifiers=..., messages=..., **kwargs): llamada con la IA elegida (por defecto, OpenAI con client)."""
    if not historial_mensajes:
        return {"error": "No hay suficientes mensajes para analizar."}

    if completar is None:
        if client is None:
            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        completar = lambda **kw: private_completion(client, model="gpt-4o-mini", **kw)

    # Alias limitados a esta solicitud, no identificadores estables entre cursadas.
    aliases = {}
    lines = []
    for message in historial_mensajes:
        sender = str(message.get('from') or 'Sin identificar')
        if sender == 'Caso':
            label = 'Caso'
        else:
            label = aliases.setdefault(sender, 'Participante ' + str(len(aliases) + 1))
        lines.append(label + ': ' + str(message.get('msg') or ''))
    texto_chat = '\n'.join(lines)
    prompt = PROMPT_ANALISIS_GRUPAL.replace("{chat_text}", texto_chat)

    try:
        r = completar(identifiers=tuple(aliases),
            response_format={"type": "json_object"},
            messages=[{"role": "user", "content": prompt}]
        )
        data = json_de_respuesta(r.choices[0].message.content)
    except Exception as e:
        logger.error("Error en análisis grupal: %s", type(e).__name__)
        if isinstance(e, ProveedorIAError):
            return {"error": str(e)}
        return {"error": "No se pudo completar el análisis grupal. Intentá nuevamente."}
    return _normalizar_analisis(data, aliases, historial_mensajes)


def _texto(valor):
    return " ".join(valor.split())[:600] if isinstance(valor, str) else ""


def _normalizar_analisis(data, aliases, historial_mensajes):
    """Solo descripción y listas de texto; los conteos se calculan acá, sin IA.

    Se descarta cualquier otra clave que devuelva el modelo (por ejemplo, un nivel de participación).
    """
    salida = {
        "participacion": {
            "participantes": len(aliases),
            "mensajes": sum(1 for m in historial_mensajes if str(m.get('from') or '') != 'Caso'),
            "descripcion": _texto(data.get("participacion_descripcion")),
        }
    }
    for clave in ("temas", "dudas", "desacuerdos", "sugerencias_docente"):
        valores = data.get(clave) if isinstance(data.get(clave), list) else []
        salida[clave] = [t for t in (_texto(v) for v in valores) if t][:8]
    return salida
