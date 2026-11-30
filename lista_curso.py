"""Lista del curso por criterios: citas de cada recorrido y qué conviene comprobar. No califica.

El docente define qué quiere mirar. La IA señala evidencias, estudiante por estudiante, a pedido.
La única nota que se muestra es la que puso una persona.
"""
import hashlib
import json
import re

from flask import jsonify, request, session

from ai_privacy import educational_history
from db import ahora, get_caso, get_config, set_config, get_historial, get_entrega_final, get_evaluacion_docente
import hitos
import verificacion_citas

CRITERIOS_MAXIMO = 8
TEXTO_MAXIMO = 1500
NOMBRE_MAXIMO = 80
# Intercambios recientes que se envían, además de los que el estudiante marcó como hitos.
RECIENTES = 20
NOTA_MUESTRA = ("Recibís una parte del diálogo con IA (los intercambios más recientes y algunos anteriores), no el recorrido "
                "completo. El chat privado docente/pares y las alertas automáticas están excluidos. Recibir una parte no prueba "
                "falta de aprendizaje.")


def ensure_schema(db):
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS lista_evidencias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL,
                session_id INTEGER NOT NULL,
                caso_id INTEGER NOT NULL,
                huella TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                docente TEXT NOT NULL,
                t TEXT NOT NULL,
                UNIQUE (alumno_id, caso_id, session_id))"""
        )
        c.execute("CREATE INDEX IF NOT EXISTS idx_lista_evidencias_session ON lista_evidencias(session_id)")


def leer_criterios(texto):
    """Una línea por criterio: «Nombre: qué querés mirar». La explicación es optativa."""
    texto = str(texto or "").strip()
    if len(texto) > TEXTO_MAXIMO:
        raise ValueError(f"Los criterios pueden tener hasta {TEXTO_MAXIMO} caracteres en total.")
    criterios, vistos = [], set()
    for linea in texto.splitlines():
        linea = re.sub(r"^\s*(?:[-•*]|\d+[.)])\s*", "", linea).strip()
        if not linea:
            continue
        nombre, _, descripcion = linea.partition(":")
        nombre, descripcion = nombre.strip(), descripcion.strip()
        if not nombre:
            raise ValueError("Cada línea tiene que empezar con el nombre del criterio.")
        if len(nombre) > NOMBRE_MAXIMO:
            raise ValueError(f"El nombre de cada criterio puede tener hasta {NOMBRE_MAXIMO} caracteres. "
                             "Separá la explicación con dos puntos.")
        if nombre.lower() in vistos:
            raise ValueError(f"El criterio «{nombre}» está repetido.")
        vistos.add(nombre.lower())
        criterios.append({"id": f"c{len(criterios) + 1}", "nombre": nombre, "descripcion": descripcion or nombre})
    if len(criterios) > CRITERIOS_MAXIMO:
        raise ValueError(f"Podés usar hasta {CRITERIOS_MAXIMO} criterios.")
    return criterios


def muestra(historial_ia, marcados=()):
    """Mensajes de los últimos intercambios y de los marcados como hitos, en su orden. Sin las explicaciones del estudiante."""
    propios = [m.get("id") for m in historial_ia if m.get("from") == "Alumno"]
    elegidos = set(propios[-RECIENTES:]) | set(marcados)
    salida, dentro = [], False
    for m in historial_ia:
        if m.get("from") == "Alumno":
            dentro = m.get("id") in elegidos
        if dentro and m.get("from") in ("Alumno", "IA"):
            salida.append(m)
    return salida


def huella(criterios, historial_ia, entrega_txt):
    """Cambia si cambian los criterios, hay mensajes nuevos o se actualiza la entrega."""
    base = [[(c["nombre"], c["descripcion"]) for c in criterios],
            max((m.get("id") or 0 for m in historial_ia), default=0), entrega_txt or ""]
    return hashlib.sha256(json.dumps(base, ensure_ascii=False).encode("utf-8")).hexdigest()


def register(app, db, limiter, *, rol_requerido, exigir_actividad, actividad_actual, puede, analisis_activo,
             criterios_del_caso, analizar, log_evento, error_publico):
    clave_criterios = lambda session_id: f"criterios_lista:{int(session_id)}"

    def propios_de(session_id):
        texto = get_config(clave_criterios(session_id), "") or ""
        return texto, leer_criterios(texto)

    def criterios_para(caso_id, propios):
        """(criterios, rúbrica que se muestra a la IA, origen)."""
        if propios:
            return propios, "", "propios"
        caso = get_caso(caso_id) or {}
        criterios, de_rubrica = criterios_del_caso(caso)
        return criterios, caso.get("rubrica", "") if de_rubrica else "", "rubrica" if de_rubrica else "generales"

    def estudiantes_de(conn, session_id, caso_actividad):
        filas = conn.execute(
            "SELECT DISTINCT lower(trim(alumno_id)) AS a, caso_id FROM estado_alumnos "
            "WHERE session_id=? AND alumno_id IS NOT NULL", (session_id,)).fetchall()
        casos = {}
        for f in filas:
            # Si alguien tiene más de un caso en la actividad, vale el de la actividad.
            if f["a"] and (f["a"] not in casos or f["caso_id"] == caso_actividad):
                casos[f["a"]] = int(f["caso_id"] or caso_actividad)
        ocultos = {f["a"] for f in conn.execute(
            "SELECT lower(trim(alumno_id)) AS a FROM alumnos_visibilidad WHERE session_id=? AND oculto=1",
            (session_id,)).fetchall()}
        return casos, ocultos

    def recorrido(alumno_id, caso_id, session_id):
        historial_ia, _ = get_historial(alumno_id, caso_id=caso_id, session_id=session_id)
        entrega = get_entrega_final(alumno_id, caso_id=caso_id, session_id=session_id)
        entrega_txt = (entrega or {}).get("contenido_entrega", "") or ""
        return historial_ia, entrega_txt

    def fila_estudiante(alumno_id, caso_id, session_id, criterios, guardada):
        historial_ia, entrega_txt = recorrido(alumno_id, caso_id, session_id)
        intercambios = len(hitos.intercambios(historial_ia))
        evaluacion = get_evaluacion_docente(alumno_id, caso_id=caso_id, session_id=session_id)
        if guardada:
            estado = "lista" if guardada["huella"] == huella(criterios, historial_ia, entrega_txt) else "desactualizada"
        else:
            estado = "pendiente" if intercambios or entrega_txt else "sin_registro"
        return {
            "alumno": alumno_id,
            "intercambios": intercambios,
            "hitos": hitos.marcados(db, alumno_id, caso_id, session_id),
            "entrego": bool(entrega_txt),
            "evaluacion": {"estado": evaluacion.get("estado") or "borrador", "nota_10": evaluacion.get("nota_10")} if evaluacion else None,
            "estado_evidencias": estado,
            "evidencias": json.loads(guardada["payload_json"]) if guardada else None,
            "preparada_t": guardada["t"] if guardada else "",
        }

    def actividad_pedida(valor, accion):
        try:
            session_id = int(valor or actividad_actual())
        except (TypeError, ValueError):
            session_id = 0
        caso_id, session_id = exigir_actividad(accion, session_id=session_id or -1)
        return caso_id, session_id

    @app.route("/api/docente/lista_curso")
    def api_lista_curso():
        if not rol_requerido("docente"):
            return jsonify({"error": "No autorizado"}), 403
        caso_id, session_id = actividad_pedida(request.args.get("session_id"), "ver")
        texto, propios = propios_de(session_id)
        criterios, _, origen = criterios_para(caso_id, propios)
        with db() as conn:
            casos, ocultos = estudiantes_de(conn, session_id, caso_id)
            guardadas = {(f["alumno_id"], f["caso_id"]): dict(f) for f in conn.execute(
                "SELECT * FROM lista_evidencias WHERE session_id=?", (session_id,)).fetchall()}
        filas = []
        for alumno_id in sorted(set(casos) - ocultos):
            caso_alumno = casos[alumno_id]
            propios_alumno = criterios if caso_alumno == caso_id else criterios_para(caso_alumno, propios)[0]
            filas.append(fila_estudiante(alumno_id, caso_alumno, session_id, propios_alumno,
                                         guardadas.get((alumno_id, caso_alumno))))
        return jsonify({
            "session_id": session_id,
            "criterios": criterios,
            "criterios_origen": origen,
            "criterios_texto": texto,
            "puede_editar": puede(session_id, "editar"),
            "analisis_activo": analisis_activo(),
            "ocultos": len(ocultos & set(casos)),
            "estudiantes": filas,
        })

    @app.route("/api/docente/lista_curso/criterios", methods=["POST"])
    def api_lista_curso_criterios():
        if not rol_requerido("docente"):
            return jsonify({"error": "No autorizado"}), 403
        data = request.get_json(silent=True) or {}
        _, session_id = actividad_pedida(data.get("session_id"), "editar")
        texto = str(data.get("texto") or "").strip()
        try:
            criterios = leer_criterios(texto)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        set_config(clave_criterios(session_id), texto if criterios else "")
        log_evento("criterios_lista", session.get("username"),
                   f"Guardó {len(criterios)} criterios para la lista del curso." if criterios else
                   "Volvió a la rúbrica del caso en la lista del curso.", session_id=session_id)
        return jsonify({"ok": True, "cantidad": len(criterios)})

    @app.route("/api/docente/lista_curso/preparar", methods=["POST"])
    @limiter.limit("400 per hour;1000 per day")
    def api_lista_curso_preparar():
        if not rol_requerido("docente"):
            return jsonify({"error": "No autorizado"}), 403
        data = request.get_json(silent=True) or {}
        caso_actividad, session_id = actividad_pedida(data.get("session_id"), "editar")
        alumno_id = str(data.get("alumno_id") or "").strip().lower()
        with db() as conn:
            casos, ocultos = estudiantes_de(conn, session_id, caso_actividad)
        if alumno_id not in casos or alumno_id in ocultos:
            return jsonify({"error": "Ese estudiante no está en la actividad."}), 404
        caso_id = casos[alumno_id]
        criterios, rubrica, _ = criterios_para(caso_id, propios_de(session_id)[1])
        historial_ia, entrega_txt = recorrido(alumno_id, caso_id, session_id)
        if not hitos.intercambios(historial_ia) and not entrega_txt:
            return jsonify({"error": "Todavía no hay diálogo ni entrega para mirar."}), 409
        with db() as conn:
            marcas = [f["mensaje_id"] for f in conn.execute(
                "SELECT mensaje_id FROM hitos_dialogo WHERE alumno_id=? AND caso_id=? AND session_id=?",
                (alumno_id, caso_id, session_id)).fetchall()]
        firma = huella(criterios, historial_ia, entrega_txt)
        try:
            partes = muestra(historial_ia, marcas)
            resultado = analizar(alumno_id, session_id, get_caso(caso_id) or {}, criterios,
                                 educational_history(partes, len(partes) or 1),
                                 entrega_txt or "(todavía no hay entrega final)", rubrica, NOTA_MUESTRA,
                                 verificacion_citas.palabras_del_estudiante(partes, entrega_txt))
        except Exception as e:
            app.logger.error("Lista del curso: no se pudieron preparar evidencias: %s", type(e).__name__)
            return error_publico(e)
        resultado["nombres"] = [{"id": c["id"], "nombre": c["nombre"]} for c in criterios]
        with db() as conn:
            conn.execute(
                "INSERT INTO lista_evidencias (alumno_id, session_id, caso_id, huella, payload_json, docente, t) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (alumno_id, caso_id, session_id) DO UPDATE SET "
                "huella=excluded.huella, payload_json=excluded.payload_json, docente=excluded.docente, t=excluded.t",
                (alumno_id, session_id, caso_id, firma, json.dumps(resultado, ensure_ascii=False),
                 session.get("username") or "", ahora()))
            guardada = dict(conn.execute(
                "SELECT * FROM lista_evidencias WHERE alumno_id=? AND caso_id=? AND session_id=?",
                (alumno_id, caso_id, session_id)).fetchone())
        return jsonify({"ok": True, "estudiante": fila_estudiante(alumno_id, caso_id, session_id, criterios, guardada)})
