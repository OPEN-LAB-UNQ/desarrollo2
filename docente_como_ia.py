"""Módulo optativo: el docente responde desde el lugar de la IA.

Reglas del módulo:
- Viene apagado. El docente lo prende por actividad.
- Mientras está prendido, el estudiante ve un aviso general: el docente puede responder en lugar de la IA.
  No se le dice cuándo.
- Cada mensaje queda guardado como respuesta de la IA, con la marca de que lo escribió el docente.
  El equipo docente lo ve marcado; el estudiante y sus pares lo ven como respuesta de la IA.
- Al blanquear, el estudiante ve cuáles respuestas fueron del docente.
"""
import modulos
from datetime import datetime

TIPO_EVENTO = "respuesta_docente_como_ia"
ETIQUETA_DOCENTE = "🎭 Docente como IA"
ETIQUETA_REVELADA = "🎭 Docente (respondió como IA)"

AVISO_ACTIVO = ("En esta actividad, tu docente puede responder en algunos momentos en lugar de la IA. "
                "Esas respuestas se ven como de la IA y no se avisa cuándo. Tu docente puede mostrar más tarde "
                "cuáles fueron suyas; no ocurre automáticamente.")
AVISO_REVELADO = "Tu docente ya mostró qué respuestas del chat fueron suyas: aparecen marcadas con 🎭."


def ensure_schema(db):
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS docente_como_ia_config (
                session_id INTEGER PRIMARY KEY,
                activo INTEGER NOT NULL DEFAULT 0,
                revelado INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                docente TEXT NOT NULL DEFAULT '')"""
        )


def _leer(db, session_id):
    with db() as c:
        return c.execute("SELECT activo, revelado FROM docente_como_ia_config WHERE session_id=?",
                         (int(session_id),)).fetchone()


def config(db, session_id):
    """Estado del módulo en la actividad. Si la tabla todavía no existe (base nueva), la crea: apagado."""
    if not session_id:
        return {"activo": False, "revelado": False}
    try:
        r = _leer(db, session_id)
    except Exception:
        ensure_schema(db)
        r = _leer(db, session_id)
    if not r:
        return {"activo": False, "revelado": False}
    return {"activo": bool(r["activo"]) and modulos.activo("docente_como_ia"), "revelado": bool(r["revelado"])}


def guardar_config(db, session_id, docente, activo=None, revelado=None):
    ensure_schema(db)
    r = _leer(db, session_id)
    # Lo guardado por actividad se conserva aunque el módulo esté apagado.
    actual = {"activo": bool(r["activo"]), "revelado": bool(r["revelado"])} if r else {"activo": False, "revelado": False}
    activo = actual["activo"] if activo is None else bool(activo)
    revelado = actual["revelado"] if revelado is None else bool(revelado)
    with db() as c:
        c.execute(
            """INSERT INTO docente_como_ia_config (session_id, activo, revelado, updated_at, docente)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (session_id) DO UPDATE SET activo=excluded.activo, revelado=excluded.revelado,
                   updated_at=excluded.updated_at, docente=excluded.docente""",
            (int(session_id), int(activo), int(revelado), datetime.now().isoformat(timespec="seconds"), docente or ""),
        )
    return {"activo": activo and modulos.activo("docente_como_ia"), "revelado": revelado}


def es_del_docente(mensaje):
    return (mensaje or {}).get("tipo_evento") == TIPO_EVENTO


def marcar_para_docente(historial):
    """El equipo docente siempre ve qué respuestas escribió el docente."""
    salida = []
    for m in historial or []:
        if es_del_docente(m):
            m = dict(m, **{"from": ETIQUETA_DOCENTE, "docente_como_ia": True})
        salida.append(m)
    return salida


def marcar_para_estudiante(historial, revelado):
    """Antes del blanqueo, la respuesta del docente se ve igual que una de la IA (también en los datos)."""
    salida = []
    for m in historial or []:
        if es_del_docente(m):
            if revelado:
                m = dict(m, **{"from": ETIQUETA_REVELADA, "docente_como_ia": True})
            else:
                m = dict(m, **{"from": "IA", "tipo_evento": "respuesta_ia"})
        salida.append(m)
    return salida


def register(app, db, docente_autorizado, jsonify, request, session):
    """GET/POST /api/docente/como_ia/<session_id>: estado del módulo; prender, apagar o blanquear."""

    @app.route("/api/docente/como_ia/<int:session_id>")
    def api_docente_como_ia_estado(session_id):
        if session.get("rol") != "docente" or not docente_autorizado(session_id, "ver"):
            return jsonify({"error": "No autorizado"}), 403
        return jsonify(config(db, session_id))

    @app.route("/api/docente/como_ia/<int:session_id>", methods=["POST"])
    def api_docente_como_ia_guardar(session_id):
        if session.get("rol") != "docente" or not docente_autorizado(session_id, "editar"):
            return jsonify({"error": "No autorizado"}), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "Se esperaba JSON"}), 400
        activo = data.get("activo")
        revelado = data.get("revelado")
        if activo is None and revelado is None:
            return jsonify({"error": "Indicá activo o revelado."}), 400
        if activo and not modulos.activo("docente_como_ia"):
            return jsonify({"error": modulos.APAGADO}), 409
        return jsonify(guardar_config(db, session_id, session.get("username"), activo=activo, revelado=revelado))
