"""Llave de instalación para el análisis de la IA sobre cada estudiante.

Apagada por defecto. Con ANALISIS_POR_ESTUDIANTE=1 en el entorno, el docente puede pedirle a la IA que analice el recorrido de una persona
(análisis del historial, sugerencia de evaluación y de puntaje, borrador de devolución, diálogo de juicio docente y
evidencias de la lista del curso).

Por qué: esas funciones podrían considerarse de alto riesgo bajo el Reglamento (UE) 2024/1689 (anexo III, punto 3, y posible elaboración
de perfiles). Quien instala debe habilitarlas a conciencia. Ver la guía de instalación (variables ANALISIS_POR_ESTUDIANTE y VOZ_ACTIVA).
No cubre el análisis grupal (alias) ni la nota, que siempre pone una persona.
"""
import modulos
import os

from flask import jsonify, request

RUTAS = (
    "/api/docente/analizar/",
    "/api/docente/sugerir_evaluacion_integral/",
    "/api/docente/sugerir_devolucion/",
    "/api/docente/sugerir_puntajes/",
    "/api/docente/juicio/",
    "/api/docente/lista_curso/preparar",
)

MENSAJE = "Esta instalación tiene desactivado el análisis con IA del recorrido de cada estudiante."


def activo():
    return modulos.activo("analisis_estudiante")


def bloqueada(ruta):
    return (not activo()) and str(ruta).startswith(RUTAS)


def register(app):
    @app.context_processor
    def analisis_por_estudiante_en_plantillas():
        return {"analisis_estudiante_activo": activo()}

    @app.before_request
    def analisis_por_estudiante_apagado():
        if bloqueada(request.path):
            return jsonify({"error": MENSAJE, "desactivado_por_instalacion": True}), 403
        return None
