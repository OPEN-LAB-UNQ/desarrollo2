"""Aviso de datos sensibles en los mensajes del estudiante.

El chat con la IA y el debate grupal son campos abiertos: aunque el caso no lo pida, alguien puede escribir una tarjeta, una
contraseña o su historia clínica. Esos mensajes no se envían a la IA ni se guardan: se le avisa a la persona para que los reescriba.

Qué busca (DATOS, no personas):
  - número de tarjeta (13 a 19 dígitos que pasan la verificación de Luhn), CBU o IBAN;
  - contraseñas, PIN, tokens y claves de API;
  - número de documento (DNI, CUIL, CUIT, pasaporte...) acompañado de su nombre;
  - declaraciones de salud en primera persona («me diagnosticaron...», «tengo diabetes», «estoy embarazada», «tomo medicación»).

Qué NO hace, a propósito:
  - no clasifica emociones, conducta, identidad, orientación ni discapacidad (quien pide un ajuste de accesibilidad no se bloquea);
  - no bloquea temas de salud en tercera persona ni en un caso («el hospital atiende pacientes con diabetes»);
  - no es una garantía: es una detección por reglas, con falsos positivos y falsos negativos. Reduce el riesgo, no lo elimina.
"""
import html
import re
import unicodedata

ETIQUETAS = {
    "tarjeta": "un número de tarjeta o de cuenta bancaria",
    "cuenta": "un número de tarjeta o de cuenta bancaria",
    "clave": "una contraseña o una clave de acceso",
    "documento": "un número de documento",
    "salud": "datos de salud personales",
}

_TARJETA = re.compile(r"(?<!\d)(?<!\d )(?<!\d-)(?:\d[ -]?){12,18}\d(?![ -]?\d)")
_CBU = re.compile(r"(?<!\d)\d{22}(?!\d)")
_IBAN = re.compile(r"\b[a-z]{2}\d{2}(?: ?[a-z0-9]{4}){3,7}(?: ?[a-z0-9]{1,4})?\b")
_CLAVE = re.compile(r"\b(?:contrasena|password|clave de acceso|clave secreta|pin|token|api ?key)\b\s*(?:es|son|:|=)\s*\S{3,}")
_CLAVE_API = re.compile(r"\bsk-[a-z0-9]{20,}|-----begin [a-z ]*private key-----")
_DOCUMENTO = re.compile(r"\b(?:dni|cuil|cuit|pasaporte|nie|nif|documento(?: de identidad)?)\b[^\d\n]{0,15}(?:\d[ .-]?){6,}")
_SALUD = (
    re.compile(r"\b(?:me diagnosticaron|mi diagnostico|mi historia clinica|mis estudios medicos|mi certificado medico|mi obra social)\b"),
    re.compile(r"\btengo (?:diabetes|cancer|hiv|vih|sida|epilepsia|asma|hipertension|esclerosis|covid|una enfermedad|un trastorno|un problema de salud)\b"),
    re.compile(r"\b(?:estoy|ando) (?:embarazada|enferm[oa]|medicad[oa]|en tratamiento|internad[oa])\b"),
    re.compile(r"\btomo (?:medicacion|antidepresivos|ansioliticos|insulina)\b"),
    re.compile(r"\b(?:sufro|padezco) (?:de )?(?:diabetes|cancer|hiv|vih|sida|epilepsia|asma|hipertension|esclerosis|depresion|ansiedad|migranas|una enfermedad|un trastorno)\b"),
    re.compile(r"\bme (?:operaron|internaron|van a operar|van a internar)\b"),
)


def _normalizar(texto):
    t = html.unescape(str(texto or ""))
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[ \t]+", " ", t)


def _luhn(digitos):
    total, doble = 0, False
    for d in reversed(digitos):
        n = int(d)
        if doble:
            n = n * 2 - 9 if n * 2 > 9 else n * 2
        total += n
        doble = not doble
    return total % 10 == 0


def detectar(texto):
    """Devuelve la categoría ('tarjeta', 'cuenta', 'clave', 'documento' o 'salud') o None. No devuelve ni guarda el contenido."""
    t = _normalizar(texto)
    if not t.strip():
        return None
    for m in _TARJETA.finditer(t):
        digitos = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digitos) <= 19 and _luhn(digitos):
            return "tarjeta"
    if _CBU.search(t):
        return "cuenta"
    for m in _IBAN.finditer(t):
        if len(re.sub(r"\s", "", m.group(0))) >= 15:
            return "cuenta"
    if _CLAVE.search(t) or _CLAVE_API.search(t):
        return "clave"
    if _DOCUMENTO.search(t):
        return "documento"
    for patron in _SALUD:
        if patron.search(t):
            return "salud"
    return None


def mensaje_para_estudiante(categoria, canal="ia"):
    """Texto de aviso en voseo. No repite nada de lo que escribió la persona."""
    etiqueta = ETIQUETAS.get(categoria, "datos sensibles")
    quien = "la IA y tu docente pueden leer lo que escribas" if canal == "ia" else "lo que escribas lo ve toda la clase y puede analizarse con IA"
    return ("Tu mensaje parece incluir %s, así que no se envió: %s y la aplicación no necesita ese dato. "
            "Reescribilo sin él, o contalo en tercera persona si es parte del caso." % (etiqueta, quien))
