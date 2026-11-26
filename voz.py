"""Voz opcional: dictado por micrófono y lectura en voz alta.

- Dictado: el navegador graba, el servidor pasa el audio a texto con un proveedor de IA y devuelve SOLO el texto.
  El audio no se guarda: vive en memoria durante el pedido. La persona revisa el texto antes de enviarlo.
- Lectura en voz alta: la hace el navegador con la voz del dispositivo; el texto no sale de la computadora.
- No se infiere nada de la voz (ni emociones, ni identidad, ni nivel): solo se transcribe.

Doble llave, apagada por defecto: VOZ_ACTIVA=1 en la instalación y el docente la habilita por actividad.
"""
import os

from db import get_config, set_config

MAX_BYTES = 2 * 1024 * 1024
MAX_SEGUNDOS = 60
EXTENSIONES = {
    "audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "mp4", "audio/mpeg": "mp3",
    "audio/wav": "wav", "audio/x-wav": "wav", "audio/x-m4a": "m4a", "audio/aac": "aac",
}


def activa_en_la_instalacion():
    return os.getenv("VOZ_ACTIVA", "0").strip() == "1"


def _clave(session_id):
    return f"voz:sesion:{int(session_id)}"


def marcada(session_id):
    """Lo que decidió el docente para esa actividad, sin mirar la llave de la instalación."""
    if not session_id:
        return False
    try:
        return str(get_config(_clave(session_id), "") or "").strip() == "1"
    except Exception:
        return False


def habilitada(session_id):
    return activa_en_la_instalacion() and marcada(session_id)


def fijar(session_id, valor):
    set_config(_clave(session_id), "1" if valor else "0")


def tipo_valido(content_type):
    base = (content_type or "").split(";")[0].strip().lower()
    return base if base in EXTENSIONES else None


def transcribir(cliente, datos, tipo, modelo=None):
    """Devuelve el texto dicho. `cliente` es un cliente OpenAI; `datos` son los bytes del audio."""
    modelo = modelo or os.getenv("VOZ_MODELO", "gpt-4o-mini-transcribe")
    respuesta = cliente.audio.transcriptions.create(
        model=modelo, file=("voz." + EXTENSIONES[tipo], datos, tipo), language="es")
    texto = getattr(respuesta, "text", respuesta)
    return " ".join(str(texto or "").split())[:2000]
