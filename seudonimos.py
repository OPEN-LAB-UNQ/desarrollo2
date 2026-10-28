"""Secretos de sesión y seudónimos estables.

Los seudónimos que viajan a proveedores de IA y los de la exportación de investigación
deben ser los mismos entre reinicios y aunque se rote la clave de sesión. Por eso salen
de SEUDONIMO_SECRETO y, si no está definida, de FLASK_SECRET_KEY (continuidad con lo
ya exportado). Los formatos se conservan exactamente: "estudiante-" + 12 hexadecimales
para la IA; 12 hexadecimales sin prefijo para la exportación.
"""
import hashlib
import secrets


def resolver_secretos(environ, logger=None):
    """Devuelve (clave_de_sesion, secreto_de_seudonimos) o termina el proceso.

    Fuera de pruebas (DESARROLLO2_TESTING != "1") la aplicación no arranca sin
    FLASK_SECRET_KEY: una clave efímera invalidaría sesiones y seudónimos en cada reinicio.
    """
    clave = (environ.get("FLASK_SECRET_KEY") or "").strip()
    if not clave:
        if environ.get("DESARROLLO2_TESTING") == "1":
            clave = secrets.token_hex(32)
            if logger:
                logger.warning("FLASK_SECRET_KEY ausente: clave efímera, solo válida en pruebas.")
        else:
            if logger:
                logger.critical("FLASK_SECRET_KEY no está configurada en .env: la aplicación no arranca. "
                                "Las sesiones y los seudónimos dependen de esa clave.")
            raise SystemExit(1)
    seudonimo = (environ.get("SEUDONIMO_SECRETO") or "").strip() or clave
    return clave, seudonimo


def _huella(alumno_id, secreto):
    return hashlib.sha256((str(secreto) + "|" + alumno_id).encode("utf-8")).hexdigest()[:12]


def seudonimo_ia(alumno_id, secreto):
    """Identificador no reversible para lo que se envía a proveedores de IA."""
    return "estudiante-" + _huella(str(alumno_id or "").strip().lower(), secreto)


def seudonimo_exportacion(alumno_id, secreto):
    """Seudónimo de la exportación de investigación (sin prefijo, formato histórico)."""
    return _huella(str(alumno_id or "").lower(), secreto)
