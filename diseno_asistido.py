"""Asistencia de la IA para diseñar, por separado, la actividad (consigna y preguntas guía) y los criterios con sus niveles.

Trabaja solo con lo que escribe la persona docente sobre la actividad; no lee datos de estudiantes. No guarda nada:
devuelve una propuesta que el docente pasa al formulario del caso, corrige y guarda si quiere.
Cada ayuda tiene su módulo, apagado de fábrica (DISENO_IA=1 y CRITERIOS_IA=1 los encienden).
"""
import json
import logging
import re

from flask import jsonify, request

import modulos

logger = logging.getLogger(__name__)

CAMPOS = {"tema": 300, "proposito": 600, "objetivos": 1200, "destinatarios": 300}
CAMPOS_CRITERIOS = {"consigna": 3000, "objetivos": 1200}
NIVELES = ("Inicial", "En proceso", "Logrado", "Destacado")
MENSAJE_APAGADO = "Esta instalación tiene apagada esta ayuda de diseño."


def activo(clave):
    return modulos.activo(clave)


def _linea(valor, tope):
    return re.sub(r"\s+", " ", str(valor or "")).strip()[:tope]


def _lista(valor, maximo, tope):
    if not isinstance(valor, list):
        return []
    return [t for t in (_linea(v, tope) for v in valor[:maximo]) if t]


def texto_de_rubrica(criterios):
    """Un criterio por renglón, «- Nombre: qué evalúa», el formato que lee evaluation_contract."""
    renglones = []
    for c in criterios:
        niveles = " ".join(f"{n}: {d.rstrip('.')}." for n, d in c["niveles"])
        descripcion = c["descripcion"].rstrip(".") + "."
        renglones.append(f"- {c['nombre']}: {descripcion} Niveles de desempeño. {niveles}".strip()
                         if niveles else f"- {c['nombre']}: {descripcion}")
    return "\n".join(renglones)


def normalizar_actividad(data):
    data = data if isinstance(data, dict) else {}
    consigna = str(data.get("consigna") or "").strip()[:3000]
    if not consigna:
        return None
    return {
        "consigna": consigna,
        "preguntas_guia": "\n".join(_lista(data.get("preguntas_guia"), 6, 300)),
        "otros_instrumentos": _lista(data.get("otros_instrumentos"), 4, 300),
    }


def normalizar_criterios(data):
    data = data if isinstance(data, dict) else {}
    criterios = []
    for c in data.get("criterios")[:6] if isinstance(data.get("criterios"), list) else []:
        if not isinstance(c, dict):
            continue
        nombre = _linea(str(c.get("nombre") or "").replace(":", " "), 70).rstrip(".")
        descripcion = _linea(c.get("descripcion"), 300)
        if len(nombre) < 3 or not descripcion:
            continue
        dados = c.get("niveles") if isinstance(c.get("niveles"), dict) else {}
        niveles = [(n, _linea(dados.get(n), 200)) for n in NIVELES if _linea(dados.get(n), 200)]
        criterios.append({"nombre": nombre, "descripcion": descripcion, "niveles": niveles})
    return {"rubrica": texto_de_rubrica(criterios)} if len(criterios) >= 3 else None


def pedido_actividad(campos):
    return f"""
Sos un asistente de diseño didáctico. Una persona docente va a armar una actividad en la que el estudiante trabaja un caso
dialogando con una IA. Proponé un borrador que la persona docente va a revisar, cambiar y decidir.

Reglas:
- Usá solo lo que escribió la persona docente. No inventes bibliografía, datos ni normativa.
- La consigna tiene que pedir que el estudiante fundamente y revise sus decisiones, no que busque una única respuesta.
- Sumá hasta 3 instrumentos de evaluación posibles además de la actividad.
- No propongas criterios, puntajes ni notas.
- Escribí en español rioplatense, sin marcar el género. Devolvé únicamente JSON válido.

Tema: {campos['tema']}
Propósito: {campos['proposito']}
Objetivos de aprendizaje: {campos['objetivos']}
Destinatarios: {campos['destinatarios'] or 'sin indicar'}

Formato exacto:
{{"consigna": "texto", "preguntas_guia": ["pregunta"], "otros_instrumentos": ["instrumento"]}}
"""


def pedido_criterios(campos):
    return f"""
Sos un asistente de diseño didáctico. Proponé criterios de evaluación para la consigna que escribió una persona docente,
que los va a revisar, cambiar y decidir.

Reglas:
- Usá solo lo que escribió la persona docente. No inventes bibliografía, datos ni normativa.
- Entre 3 y 5 criterios, cada uno observable, sin dos puntos en el nombre, con sus cuatro niveles de desempeño.
- No pongas puntajes, pesos ni notas.
- Escribí en español rioplatense, sin marcar el género. Devolvé únicamente JSON válido.

Consigna: {campos['consigna']}
Objetivos de aprendizaje: {campos['objetivos'] or 'sin indicar'}

Formato exacto:
{{"criterios": [{{"nombre": "nombre", "descripcion": "qué evalúa",
"niveles": {{"Inicial": "texto", "En proceso": "texto", "Logrado": "texto", "Destacado": "texto"}}}}]}}
"""


def register(app, limiter, *, rol_requerido, actividad_actual, proveedor_de, completar, leer_json, log_evento, usuario):
    @app.context_processor
    def diseno_en_plantillas():
        return {"diseno_ia_activo": activo("diseno_ia"), "criterios_ia_activo": activo("criterios_ia")}

    def proponer(modulo, limites, obligatorios, falta, armar, normalizar, registro):
        if not rol_requerido("docente"):
            return jsonify({"error": "No autorizado"}), 403
        if not activo(modulo):
            return jsonify({"error": MENSAJE_APAGADO, "desactivado_por_instalacion": True}), 403
        pedido = request.get_json(silent=True)
        pedido = pedido if isinstance(pedido, dict) else {}
        campos = {k: _linea(pedido.get(k), tope) for k, tope in limites.items()}
        if not all(campos[k] for k in obligatorios):
            return jsonify({"error": falta}), 400
        try:
            r = completar(proveedor_de(actividad_actual()), response_format={"type": "json_object"},
                          messages=[{"role": "user", "content": armar(campos)}])
            propuesta = normalizar(leer_json(r.choices[0].message.content))
        except Exception as e:
            logger.error("No se pudo proponer el diseño: %s", type(e).__name__)
            return jsonify({"error": "La IA no respondió. Probá de nuevo en un momento."}), 502
        if not propuesta:
            return jsonify({"error": "La IA devolvió una propuesta incompleta. Probá de nuevo."}), 502
        log_evento(registro, usuario(), "Pidió a la IA una propuesta de diseño.")
        return jsonify(propuesta)

    @app.route("/api/docente/disenar_actividad", methods=["POST"])
    @limiter.limit("30 per hour;100 per day")
    def api_disenar_actividad():
        return proponer("diseno_ia", CAMPOS, ("tema", "proposito", "objetivos"), "Completá tema, propósito y objetivos.",
                        pedido_actividad, normalizar_actividad, "diseno_actividad_ia")

    @app.route("/api/docente/disenar_criterios", methods=["POST"])
    @limiter.limit("30 per hour;100 per day")
    def api_disenar_criterios():
        return proponer("criterios_ia", CAMPOS_CRITERIOS, ("consigna",), "Primero escribí la consigna.",
                        pedido_criterios, normalizar_criterios, "diseno_criterios_ia")
