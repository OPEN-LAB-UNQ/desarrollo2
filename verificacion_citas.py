"""Verificación de las citas de la IA de apoyo al docente.

La sugerencia de evaluación pide una cita textual «...» por cada evidencia. Una cita que la IA corrige, resume o inventa
no sirve para consultar el original, y mezcla evidencia con interpretación. Esta verificación compara cada cita con el registro
que recibió la IA y, si no figura tal cual, lo avisa en el mismo punto, para que el docente lo revise sin aceptar la lectura automática.
Con las palabras del estudiante aparte, distingue además la cita textual que escribió otra voz (la IA o quien respondió en su lugar)
o que sale del enunciado del caso: no es evidencia de lo que hizo el estudiante.
Agrega avisos y cuenta. El único cambio al texto de la IA es quitar las comillas a una frase suya de ausencia («No hay…», «No se…»)
que no figura en ningún texto: no era una cita.
"""
import html
import re
import unicodedata

AVISO = " ⚠ Cita no textual: no figura tal cual en el registro; revisá el original."
AVISO_OTRA_VOZ = " ⚠ Esta frase no la escribió el estudiante: revisá quién la dijo."
AVISO_CASO = " ⚠ La cita sale del enunciado del caso, no del estudiante."
AVISO_SIN_COMILLAS = " ⚠ Cita sin comillas: no se pudo comprobar; revisá el original."
# «Estudiante: …» o «Entrega final: …» al comienzo de un punto es una cita que esquiva el control.
SIN_COMILLAS = re.compile(r"^\W*(?:estudiante|entrega final|ia)\s*:", re.I)
# Los mensajes se guardan escapados (&quot;): se leen como los escribió la persona.
limpiar = html.unescape


def para_ia(texto):
    """Texto legible y con comillas simples: las dobles dentro de un mensaje rompen la respuesta en JSON."""
    return limpiar(str(texto or "")).replace('"', "'")


def palabras_del_estudiante(historial, entrega=""):
    """Lo que escribió el estudiante: sus mensajes del diálogo y su entrega."""
    return "\n".join([str(m.get("msg") or "") for m in historial or [] if m.get("from") == "Alumno"] + [str(entrega or "")])


def texto_del_caso(caso):
    return "\n".join(str((caso or {}).get(k) or "") for k in ("titulo", "descripcion", "consigna", "preguntas_guia", "rubrica"))


def normalizar(texto):
    t = unicodedata.normalize("NFKD", limpiar(str(texto or ""))).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9% ]+", " ", t.lower())).strip()


# Al menos cuatro palabras: una respuesta corta mal copiada del estudiante («no se») conserva el aviso.
FRASE_DE_AUSENCIA = re.compile(r"^\s*no\s+(?:hay|se)(?:\s+\S+){2,}\s*$", re.I)


def sin_comillas_de_ausencia(punto, textos):
    """Devuelve el punto sin «» en las frases de ausencia que no figuran en `textos` (ya normalizados)."""
    def revisar(m):
        cita = m.group(1)
        if FRASE_DE_AUSENCIA.match(cita) and not any(normalizar(cita) in t for t in textos):
            return cita
        return m.group(0)
    return re.sub(r"«([^»]{3,400})»", revisar, punto)


def origenes(data, dialogo, entrega=""):
    """Agrega `data['origenes']`: para cada cita del estudiante, si sale de la entrega o del diálogo con la IA."""
    criterios = data.get("criterios") if isinstance(data, dict) else None
    if not isinstance(criterios, dict):
        return data
    entrega_n, dialogo_n, salida = normalizar(entrega), normalizar(dialogo), {}
    for criterio in criterios.values():
        for punto in (criterio.get("pasajes") or []) if isinstance(criterio, dict) else []:
            for cita in re.findall(r"«([^»]{3,600})»", str(punto)):
                n = normalizar(cita)
                if n and n in entrega_n:
                    salida[cita] = "Entrega final"
                elif n and n in dialogo_n:
                    salida[cita] = "Diálogo con la IA"
    data["origenes"] = salida
    return data


def marcar(data, fuente, propias=None, caso=""):
    """Agrega un aviso a cada punto de `data['criterios']` con una cita que no se sostiene.

    Sin `propias` solo controla que la cita esté textual en `fuente`. Con `propias` (palabras del estudiante) avisa además si la
    cita es de otra voz o del enunciado. Devuelve el mismo `data` con `verificacion_citas`. Tolera estructuras inesperadas.
    """
    criterios = data.get("criterios") if isinstance(data, dict) else None
    if not isinstance(criterios, dict):
        return data
    fuente_n, caso_n = normalizar(fuente), normalizar(caso)
    propias_n = None if propias is None else normalizar(propias)
    cuenta = {AVISO: 0, AVISO_OTRA_VOZ: 0, AVISO_CASO: 0, AVISO_SIN_COMILLAS: 0}
    total = 0

    def problema(cita):
        n = normalizar(cita)
        if propias_n is None:
            return None if n in fuente_n else AVISO
        if n in propias_n:
            return None
        if n in caso_n:
            return AVISO_CASO
        return AVISO_OTRA_VOZ if n in fuente_n else AVISO

    for criterio in criterios.values():
        if not isinstance(criterio, dict):
            continue
        for lado in ("pasajes", "a_favor", "en_contra"):
            puntos = criterio.get(lado)
            if not isinstance(puntos, list):
                continue
            for i, punto in enumerate(puntos):
                if not isinstance(punto, str):
                    continue
                if propias_n is not None:
                    punto = puntos[i] = sin_comillas_de_ausencia(punto, (propias_n, fuente_n, caso_n))
                citas = re.findall(r"«([^»]{3,400})»", punto)
                total += len(citas)
                avisos = [p for p in map(problema, citas) if p]
                if propias_n is not None and not citas and SIN_COMILLAS.match(punto):
                    avisos.append(AVISO_SIN_COMILLAS)
                for aviso in avisos:
                    cuenta[aviso] += 1
                    if aviso not in puntos[i]:
                        puntos[i] += aviso
    data["verificacion_citas"] = {"citas": total, "no_textuales": cuenta[AVISO]}
    if propias is not None:
        data["verificacion_citas"].update(otra_voz=cuenta[AVISO_OTRA_VOZ], del_caso=cuenta[AVISO_CASO],
                                          sin_comillas=cuenta[AVISO_SIN_COMILLAS])
    return data
