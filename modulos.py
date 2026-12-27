"""Módulos opcionales de la instalación: la administración los enciende o apaga sin reiniciar.

El .env fija cómo vienen de fábrica. Lo que decida la administración se guarda en la base, con constancia de
quién y cuándo, y manda sobre el .env. Encender un módulo de posible alto riesgo exige una confirmación.
Los módulos de posible alto riesgo y la voz vienen apagados.
"""
import logging
import os

from flask import jsonify, request, session

logger = logging.getLogger(__name__)

APAGADO = "Esta instalación tiene apagado este módulo."
CONFIRMACION = ("Confirmo que la institución analizó este uso y asume las obligaciones que correspondan antes de usarlo "
                "con estudiantes (las normas de protección de datos y de IA de su país).")
_db = None


def _llave(variable, fabrica):
    """Estado de fábrica según el .env: «1» enciende, «0» apaga y sin valor queda como indica `fabrica`."""
    valor = os.getenv(variable, "").strip()
    if fabrica:
        return valor != "0"
    return valor == "1"


CATALOGO = (
    {"clave": "analisis_estudiante", "nombre": "Análisis por estudiante", "riesgo": "alto",
     "que_hace": "La IA analiza el recorrido de una persona a pedido del docente: sugiere evidencias por criterio, redacta borradores de devolución, conversa sobre su trabajo y prepara la lista del curso. No pone la nota.",
     "datos": "Envía al proveedor de IA el diálogo y la entrega de cada estudiante analizado.",
     "fabrica": lambda: _llave("ANALISIS_POR_ESTUDIANTE", False)},
    {"clave": "analisis_entrega", "nombre": "Análisis de la entrega", "riesgo": "alto",
     "que_hace": "Al entregar, la IA compara el texto con el diálogo previo y le muestra al docente conceptos y evidencias. La entrega se guarda con o sin este análisis.",
     "datos": "Envía al proveedor de IA el diálogo y la entrega.",
     "fabrica": lambda: _llave("ANALISIS_ENTREGA_IA", False)},
    {"clave": "docente_como_ia", "nombre": "Docente respondiendo como IA", "riesgo": "medio",
     "que_hace": "El docente puede responder en lugar de la IA en las actividades donde lo active. El estudiante ve que puede ocurrir, pero no cuándo, hasta que se revela.",
     "datos": "No envía datos a la IA.",
     "fabrica": lambda: _llave("DOCENTE_COMO_IA", True)},
    {"clave": "debate_grupal_ia", "nombre": "IA en el debate grupal", "riesgo": "medio",
     "que_hace": "A pedido del docente, resume participación, temas y dudas del debate, sin niveles ni puntajes.",
     "datos": "Envía al proveedor de IA el debate con alias.",
     "fabrica": lambda: _llave("DEBATE_GRUPAL_IA", True)},
    {"clave": "coevaluacion_ia", "nombre": "IA en la devolución entre pares", "riesgo": "bajo",
     "que_hace": "Cuando el estudiante envía una devolución, deja una observación para revisar. No califica ni impide guardar.",
     "datos": "Envía al proveedor de IA el texto de la devolución.",
     "fabrica": lambda: _llave("COEVALUACION_IA", True)},
    {"clave": "diseno_ia", "nombre": "Diseño de actividades", "riesgo": "bajo",
     "que_hace": "A pedido del docente, propone la consigna y las preguntas guía. No guarda nada: el docente revisa y decide.",
     "datos": "Envía al proveedor de IA lo que escribe el docente sobre la actividad; ningún dato de estudiantes.",
     "fabrica": lambda: _llave("DISENO_IA", False)},
    {"clave": "criterios_ia", "nombre": "Diseño de criterios de evaluación", "riesgo": "bajo",
     "que_hace": "A pedido del docente, propone criterios y niveles de desempeño a partir de la consigna. No guarda nada: el docente revisa y decide.",
     "datos": "Envía al proveedor de IA la consigna y los objetivos; ningún dato de estudiantes.",
     "fabrica": lambda: _llave("CRITERIOS_IA", False)},
    {"clave": "voz", "nombre": "Voz", "riesgo": "audio",
     "que_hace": "Dictado y lectura en voz alta. Además de encenderlo aquí, el docente lo habilita en cada actividad.",
     "datos": "El audio se envía al proveedor de IA para pasarlo a texto; la aplicación no lo guarda.",
     "fabrica": lambda: _llave("VOZ_ACTIVA", False)},
)
POR_CLAVE = {m["clave"]: m for m in CATALOGO}


class ModuloError(ValueError):
    def __init__(self, mensaje, codigo=400):
        super().__init__(mensaje)
        self.codigo = codigo


def bloqueo(clave):
    """Motivo por el que el módulo no se puede encender en esta instalación, o cadena vacía."""
    return ""


def ensure_schema(db):
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS modulos_instalacion (
                clave TEXT PRIMARY KEY,
                activo INTEGER NOT NULL,
                usuario TEXT NOT NULL,
                t TEXT NOT NULL)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS modulos_historial (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                clave TEXT NOT NULL,
                activo INTEGER NOT NULL,
                confirmado INTEGER NOT NULL DEFAULT 0,
                usuario TEXT NOT NULL,
                t TEXT NOT NULL)"""
        )


def configurar(db):
    global _db
    ensure_schema(db)
    _db = db


def _leer():
    with _db() as c:
        return {f["clave"]: dict(f) for f in c.execute("SELECT clave, activo, usuario, t FROM modulos_instalacion").fetchall()}


def _decisiones():
    if _db is None:
        return {}
    try:
        return _leer()
    except Exception:
        # Base recién creada: todavía no hay tabla ni decisiones. Cualquier otra falla vuelve a aparecer.
        ensure_schema(_db)
        return _leer()


def activo(clave):
    modulo = POR_CLAVE[clave]
    if bloqueo(clave):
        return False
    try:
        decision = _decisiones().get(clave)
    except Exception:
        # Si no se puede leer la decisión de la administración, el módulo queda apagado.
        logger.exception("No se pudo leer el estado del módulo %s", clave)
        return False
    return bool(decision["activo"]) if decision else modulo["fabrica"]()


def estados():
    return {m["clave"]: activo(m["clave"]) for m in CATALOGO}


def cambios():
    """Decisiones de la administración distintas de como viene cada módulo, en el orden del catálogo."""
    try:
        decisiones = _decisiones()
    except Exception:
        logger.exception("No se pudieron leer los cambios de módulos")
        return []
    return [(m, bool(decisiones[m["clave"]]["activo"])) for m in CATALOGO
            if m["clave"] in decisiones and not bloqueo(m["clave"])
            and bool(decisiones[m["clave"]]["activo"]) != m["fabrica"]()]


def listado():
    decisiones = _decisiones()
    salida = []
    for m in CATALOGO:
        d = decisiones.get(m["clave"])
        salida.append({"clave": m["clave"], "nombre": m["nombre"], "riesgo": m["riesgo"], "que_hace": m["que_hace"],
                       "datos": m["datos"], "activo": activo(m["clave"]), "de_fabrica": m["fabrica"]() and not bloqueo(m["clave"]),
                       "bloqueo": bloqueo(m["clave"]),
                       "ultimo_cambio": {"usuario": d["usuario"], "t": d["t"]} if d else None})
    return salida


def guardar(db, clave, encender, usuario, confirmo, ahora):
    """Guarda la decisión y su constancia. Devuelve False si el módulo ya estaba así."""
    modulo = POR_CLAVE.get(clave)
    if not modulo:
        raise ModuloError("Módulo desconocido.", 404)
    if type(encender) is not bool:
        raise ModuloError("Indicá si querés encender o apagar el módulo.")
    if encender and bloqueo(clave):
        raise ModuloError(bloqueo(clave), 409)
    if encender == activo(clave):
        return False
    alto = modulo["riesgo"] == "alto"
    if encender and alto and confirmo is not True:
        raise ModuloError("Para encender este módulo hay que confirmar: " + CONFIRMACION, 409)
    t = ahora()
    with db() as c:
        c.execute(
            """INSERT INTO modulos_instalacion (clave, activo, usuario, t) VALUES (?, ?, ?, ?)
               ON CONFLICT (clave) DO UPDATE SET activo=excluded.activo, usuario=excluded.usuario, t=excluded.t""",
            (clave, int(encender), usuario, t))
        c.execute("INSERT INTO modulos_historial (clave, activo, confirmado, usuario, t) VALUES (?, ?, ?, ?, ?)",
                  (clave, int(encender), int(bool(encender and alto)), usuario, t))
    return True


def register(app, db, *, rol_requerido, es_administrador, ahora, al_cambiar, log_evento):
    @app.context_processor
    def modulos_en_plantillas():
        return {"modulos": estados()}

    def respuesta():
        return jsonify({"modulos": listado(), "puede_editar": bool(es_administrador()), "confirmacion": CONFIRMACION})

    @app.route("/api/docente/modulos")
    def api_modulos():
        if not rol_requerido("docente"):
            return jsonify({"error": "No autorizado"}), 403
        return respuesta()

    @app.route("/api/admin/modulos/<clave>", methods=["POST"])
    def api_modulo_guardar(clave):
        if not rol_requerido("docente") or not es_administrador():
            return jsonify({"error": "Solo la administración puede cambiar los módulos."}), 403
        datos = request.get_json(silent=True)
        if not isinstance(datos, dict):
            return jsonify({"error": "Se esperaba JSON."}), 400
        usuario = str(session.get("username") or "")
        try:
            cambio = guardar(db, clave, datos.get("activo"), usuario, datos.get("confirmo"), ahora)
        except ModuloError as e:
            return jsonify({"error": str(e)}), e.codigo
        if cambio:
            al_cambiar()
            log_evento("modulo_instalacion", usuario,
                       f"{'Encendió' if datos.get('activo') else 'Apagó'} el módulo «{POR_CLAVE[clave]['nombre']}».")
        return respuesta()
