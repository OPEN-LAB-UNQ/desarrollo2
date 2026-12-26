"""Declaración del uso de IA en la corrección, para que el estudiante sepa en qué intervino.

Lo que ya queda guardado (evidencias, puntajes, juicio docente, lista del curso) se lee de sus tablas. Lo que no
queda en ninguna (borrador de devolución, análisis) se anota acá. Al cerrar la evaluación todo se consolida,
porque las conversaciones se depuran y la declaración tiene que seguir.
"""
import json
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# El orden es el de la oración que lee el estudiante.
USOS = {
    "entrega": "comparó tu entrega con el diálogo",
    "analisis": "analizó tu recorrido",
    "evidencias": "buscó pasajes de tu trabajo para cada criterio",
    "puntajes": "propuso puntajes",
    "devolucion": "preparó un borrador de devolución",
    "juicio": "conversó con tu docente sobre tu trabajo",
}


def ensure_schema(db):
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS apoyo_ia_correccion (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL,
                caso_id INTEGER NOT NULL,
                session_id INTEGER NOT NULL,
                uso TEXT NOT NULL,
                modelo TEXT,
                t TEXT NOT NULL)"""
        )
        c.execute("CREATE INDEX IF NOT EXISTS apoyo_ia_alumno ON apoyo_ia_correccion(alumno_id, caso_id, session_id)")


def _clave(alumno_id, caso_id, session_id):
    return (str(alumno_id or "").strip().lower(), int(caso_id), int(session_id))


def anotar(db, alumno_id, caso_id, session_id, uso, modelo=None):
    """Nunca hace fallar la función que lo llama: si no se puede anotar, queda en el registro del servidor."""
    if uso not in USOS:
        return
    try:
        with db() as c:
            c.execute(
                "INSERT INTO apoyo_ia_correccion (alumno_id, caso_id, session_id, uso, modelo, t) VALUES (?, ?, ?, ?, ?, ?)",
                (*_clave(alumno_id, caso_id, session_id), uso, str(modelo or ""),
                 datetime.now(timezone.utc).isoformat()))
    except Exception as e:
        logger.error("No se pudo anotar el uso de IA en la corrección: %s", type(e).__name__)


def _filas(db, columnas, tabla, clave):
    try:
        with db() as c:
            return c.execute(
                f"SELECT {columnas} FROM {tabla} WHERE lower(alumno_id)=? AND caso_id=? AND session_id=?",
                clave).fetchall()
    except Exception as e:
        logger.error("No se pudo leer %s para la declaración de IA: %s", tabla, type(e).__name__)
        return []


def usos(db, alumno_id, caso_id, session_id):
    try:
        clave = _clave(alumno_id, caso_id, session_id)
    except (TypeError, ValueError):
        return []
    hallados = {r["uso"] for r in _filas(db, "uso", "apoyo_ia_correccion", clave)}
    for fila in _filas(db, "payload_json", "sugerencias_evaluacion_ia", clave):
        try:
            datos = json.loads(fila["payload_json"] or "{}")
        except ValueError:
            datos = {}
        hallados.add("puntajes" if str(datos.get("formato") or "").startswith("puntajes_") else "evidencias")
    if _filas(db, "id", "juicio_docente_dialogos", clave):
        hallados.add("juicio")
    if _filas(db, "id", "lista_evidencias", clave):
        hallados.add("evidencias")
    return [u for u in USOS if u in hallados]


def consolidar(db, alumno_id, caso_id, session_id):
    guardados = {r["uso"] for r in _filas(db, "uso", "apoyo_ia_correccion", _clave(alumno_id, caso_id, session_id))}
    for uso in usos(db, alumno_id, caso_id, session_id):
        if uso not in guardados:
            anotar(db, alumno_id, caso_id, session_id, uso)


def frase(lista):
    partes = [USOS[u] for u in USOS if u in lista]
    if not partes:
        return ""
    unidas = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]
    return f"Uso de IA en esta corrección: la IA {unidas}. La nota y la devolución son de tu docente."


def texto(db, alumno_id, caso_id, session_id):
    return frase(usos(db, alumno_id, caso_id, session_id))
