"""Borrador de autoevaluación de riesgo, completado con lo que la instalación sabe de sí misma.

Sigue la estructura del formulario de autoevaluación de la Resolución (CS) 640/26 de la UNQ (Anexo IV).
No tilda cumplimientos: eso lo declara quien firma.
"""
import os
from datetime import date
from urllib.parse import urlparse

from flask import abort, render_template, request, session

import modulos

# Módulos que asisten la evaluación o tratan voz: llevan el proyecto a riesgo alto.
EVALUAN = ("analisis_estudiante", "analisis_entrega")


def resumen(listado, proveedor):
    activos = [m for m in listado if m["activo"]]
    claves = {m["clave"] for m in activos}
    evalua = bool(claves & set(EVALUAN))
    voz = "voz" in claves
    eje_a = 3 if voz else 2
    eje_b = 3 if evalua else 2
    motivos = []
    if evalua:
        motivos.append("hay módulos encendidos que asisten la evaluación")
    if voz:
        motivos.append("la voz está encendida (el audio puede ser un dato sensible)")
    return {"activos": activos, "apagados": [m for m in listado if not m["activo"]], "evalua": evalua,
            "eje_a": eje_a, "eje_b": eje_b, "riesgo": "Alto" if motivos else "Moderado",
            "motivos": " y ".join(motivos) or "interactúa con estudiantes y trata datos personales generales",
            "proveedor": proveedor}


def register(app, *, rol_requerido, exigir_actividad, actividad_actual, get_caso, proveedor_de, proveedores):
    @app.route("/docente/ficha_riesgo")
    def ficha_riesgo():
        if not rol_requerido("docente"):
            abort(403)
        caso_id, session_id = exigir_actividad("ver", session_id=request.args.get("session_id") or actividad_actual())
        clave = proveedor_de(session_id)
        config = proveedores[clave]
        base = config.get("base_url") or os.getenv("OPENAI_BASE_URL", "").strip()
        proveedor = {"nombre": config["label"], "modelo": config["model"],
                     "destino": urlparse(base).hostname if base else "api.openai.com (servidores del proveedor)"}
        return render_template("ficha_riesgo.html", caso=get_caso(caso_id) or {}, hoy=date.today().strftime("%d/%m/%Y"),
                               responsable=session.get("username", ""),
                               **resumen(modulos.listado(), proveedor))
