"""Hitos del diálogo: el estudiante marca tres momentos y explica por qué; el sistema suma uno al azar.

Al confirmar responde además dos preguntas sobre cómo aprendió. Los hitos ordenan por dónde
empieza a leer el docente. Ni los hitos ni las respuestas puntúan o se envían a la IA, y el
diálogo completo sigue disponible.
"""
import html
import secrets

from db import ahora

ELEGIDOS = 3
MOTIVO_MINIMO = 40
MOTIVO_MAXIMO = 1200
# Preguntan por la forma de aprender, no por el tema: la reflexión posterior ya pregunta qué cambió.
PREGUNTAS = (
    ("ayudo", "¿Qué hiciste vos que te ayudó a entender?"),
    ("distinto", "Cuando tengas que aprender algo parecido, ¿qué vas a hacer distinto?"),
)


class HitosError(ValueError):
    """Error que se puede mostrar al estudiante."""

    def __init__(self, mensaje, codigo=400):
        super().__init__(mensaje)
        self.codigo = codigo


def ensure_schema(db):
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS hitos_dialogo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL,
                session_id INTEGER NOT NULL,
                caso_id INTEGER NOT NULL,
                orden INTEGER NOT NULL,
                mensaje_id INTEGER NOT NULL,
                origen TEXT NOT NULL,
                motivo TEXT NOT NULL DEFAULT '',
                intercambios INTEGER NOT NULL,
                t TEXT NOT NULL,
                UNIQUE (alumno_id, caso_id, session_id, orden))"""
        )
        c.execute("CREATE INDEX IF NOT EXISTS idx_hitos_session ON hitos_dialogo(session_id, caso_id)")
        c.execute(
            """CREATE TABLE IF NOT EXISTS hitos_aprendizaje (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL,
                session_id INTEGER NOT NULL,
                caso_id INTEGER NOT NULL,
                ayudo TEXT NOT NULL,
                distinto TEXT NOT NULL,
                t TEXT NOT NULL,
                UNIQUE (alumno_id, caso_id, session_id))"""
        )


def intercambios(historial_ia):
    """Un intercambio es un mensaje del estudiante con la respuesta que recibió."""
    salida, actual = [], None
    for m in historial_ia:
        if m.get("from") == "Alumno":
            actual = {"mensaje_id": m.get("id"), "estudiante": html.unescape(str(m.get("msg") or "")),
                      "respuesta": "", "respondio_docente": False, "t": m.get("t") or ""}
            salida.append(actual)
        elif m.get("from") == "IA" and actual is not None:
            texto = str(m.get("msg") or "")
            actual["respuesta"] = (actual["respuesta"] + "\n\n" + texto) if actual["respuesta"] else texto
            if m.get("tipo_evento") == "respuesta_docente_como_ia":
                actual["respondio_docente"] = True
    # Sin respuesta todavía no hay intercambio que marcar.
    con_respuesta = [x for x in salida if x["respuesta"]]
    for numero, x in enumerate(con_respuesta, 1):
        x["numero"] = numero
    return con_respuesta


def para_estudiante(items, revelado):
    """Antes del blanqueo, el estudiante no puede saber que una respuesta la escribió el docente."""
    if revelado:
        return items
    return [{**x, "respondio_docente": False} for x in items]


def _filas(conn, alumno_id, caso_id, session_id):
    return [dict(r) for r in conn.execute(
        "SELECT orden, mensaje_id, origen, motivo, intercambios, t FROM hitos_dialogo "
        "WHERE alumno_id=? AND caso_id=? AND session_id=? ORDER BY orden",
        (alumno_id, caso_id, session_id)).fetchall()]


def marcados(db, alumno_id, caso_id, session_id):
    with db() as c:
        return bool(_filas(c, alumno_id, caso_id, session_id))


def leer(db, alumno_id, caso_id, session_id, historial_ia):
    """Hitos confirmados, en el orden en que ocurrieron en el diálogo."""
    with db() as c:
        filas = _filas(c, alumno_id, caso_id, session_id)
        propio = c.execute("SELECT ayudo, distinto FROM hitos_aprendizaje WHERE alumno_id=? AND caso_id=? AND session_id=?",
                           (alumno_id, caso_id, session_id)).fetchone()
    if not filas:
        return None
    todos = intercambios(historial_ia)
    por_id = {x["mensaje_id"]: x for x in todos}
    lista = []
    for f in filas:
        x = por_id.get(f["mensaje_id"])
        if not x:
            continue
        lista.append({**x, "origen": f["origen"], "motivo": f["motivo"]})
    lista.sort(key=lambda h: h["numero"])
    al_confirmar = filas[0]["intercambios"]
    aprendizaje = [{"pregunta": pregunta, "respuesta": propio[clave]} for clave, pregunta in PREGUNTAS] if propio else []
    return {"lista": lista, "aprendizaje": aprendizaje, "t": filas[0]["t"], "intercambios": al_confirmar,
            "posteriores": max(0, len(todos) - al_confirmar)}


def _respuestas(aprendizaje):
    if not isinstance(aprendizaje, dict):
        raise HitosError("Respondé las dos preguntas sobre cómo aprendiste.")
    salida = []
    for clave, pregunta in PREGUNTAS:
        texto = str(aprendizaje.get(clave) or "").strip()
        if len(texto) < MOTIVO_MINIMO:
            raise HitosError(f"Desarrollá un poco más «{pregunta}» (mínimo {MOTIVO_MINIMO} caracteres).")
        if len(texto) > MOTIVO_MAXIMO:
            raise HitosError(f"Cada respuesta puede tener hasta {MOTIVO_MAXIMO} caracteres.")
        salida.append(texto)
    return salida


def confirmar(db, alumno_id, caso_id, session_id, historial_ia, elegidos, aprendizaje, azar=secrets.choice):
    """Guarda los tres elegidos y las respuestas, y sortea uno entre el resto. No se puede repetir ni cambiar."""
    todos = intercambios(historial_ia)
    if len(todos) < ELEGIDOS:
        raise HitosError(f"Necesitás al menos {ELEGIDOS} intercambios con la IA. Llevás {len(todos)}.", 409)
    if not isinstance(elegidos, list) or len(elegidos) != ELEGIDOS:
        raise HitosError(f"Elegí exactamente {ELEGIDOS} momentos.")
    validos = {x["mensaje_id"] for x in todos}
    propios = {}
    for item in elegidos:
        if not isinstance(item, dict):
            raise HitosError("Selección inválida.")
        mensaje_id = item.get("mensaje_id")
        if type(mensaje_id) is not int or mensaje_id not in validos:
            raise HitosError("Uno de los momentos elegidos no pertenece a tu diálogo.")
        motivo = str(item.get("motivo") or "").strip()
        if len(motivo) < MOTIVO_MINIMO:
            raise HitosError(f"Explicá cada hito con un poco más de detalle (mínimo {MOTIVO_MINIMO} caracteres).")
        if len(motivo) > MOTIVO_MAXIMO:
            raise HitosError(f"Cada explicación puede tener hasta {MOTIVO_MAXIMO} caracteres.")
        propios[mensaje_id] = motivo
    if len(propios) != ELEGIDOS:
        raise HitosError("Los tres momentos tienen que ser distintos.")
    ayudo, distinto = _respuestas(aprendizaje)

    filas = [(x["mensaje_id"], "estudiante", propios[x["mensaje_id"]]) for x in todos if x["mensaje_id"] in propios]
    resto = [x["mensaje_id"] for x in todos if x["mensaje_id"] not in propios]
    if resto:
        filas.append((azar(resto), "azar", ""))

    t = ahora()
    try:
        with db() as c:
            if _filas(c, alumno_id, caso_id, session_id):
                raise HitosError("Tus hitos ya están confirmados y no se pueden cambiar.", 409)
            for orden, (mensaje_id, origen, motivo) in enumerate(filas, 1):
                c.execute(
                    "INSERT INTO hitos_dialogo (alumno_id, session_id, caso_id, orden, mensaje_id, origen, motivo, "
                    "intercambios, t) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (alumno_id, session_id, caso_id, orden, mensaje_id, origen, motivo, len(todos), t))
            c.execute("INSERT INTO hitos_aprendizaje (alumno_id, session_id, caso_id, ayudo, distinto, t) "
                      "VALUES (?, ?, ?, ?, ?, ?)", (alumno_id, session_id, caso_id, ayudo, distinto, t))
    except HitosError:
        raise
    except Exception:
        # Dos confirmaciones a la vez: la restricción única deja pasar solo una.
        if marcados(db, alumno_id, caso_id, session_id):
            raise HitosError("Tus hitos ya están confirmados y no se pueden cambiar.", 409)
        raise
    return leer(db, alumno_id, caso_id, session_id, historial_ia)
