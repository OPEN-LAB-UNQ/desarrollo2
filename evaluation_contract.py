# -*- coding: utf-8 -*-
"""Contrato canonico entre interfaz, API y persistencia de evaluaciones."""
import re
import unicodedata

EVALUACION_DOCENTE_CAMPOS = (
    "comprension_problema",
    "decision_justificada",
    "uso_datos",
    "riesgos_ia",
    "dimension_humana",
    "uso_critico_ia",
    "claridad",
)

EVALUACION_DOCENTE_IDENTIFICADORES = ("alumno_id", "caso_id", "session_id")


ESCALA_NOTA = 10  # escala de toda evaluación docente nueva desde el 12/10/2026


def nota_sobre_10(total, maximo):
    """Nota entera sobre 10, con redondeo hacia arriba en .5 (26/35 -> 7). None si no hay puntaje."""
    if total is None or total == "" or not maximo:
        return None
    return (2 * int(total) * ESCALA_NOTA + int(maximo)) // (2 * int(maximo))


def modo_evaluacion(existente, maximo):
    # Evaluación nueva, o guardada con escala propia: suma de criterios 0-5 llevada a la escala.
    if not existente or existente.get("escala"):
        return 'escala'
    # Compatibilidad con registros históricos; nunca inferirla del nuevo payload.
    if maximo == 10 and any(
        (existente.get(k) or 0) > 5 for k in EVALUACION_DOCENTE_CAMPOS
    ):
        return 'promedio_10'
    return 'suma'


def calcular_puntaje(valores, maximo, modo='suma'):
    limite = 10 if modo == 'promedio_10' else 5
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > limite
           for v in valores.values()):
        raise ValueError('Los criterios deben ser enteros entre 0 y ' + str(limite))
    total = sum(valores.values())
    if modo == 'escala':
        cantidad = len(valores) or 1
        return (2 * total * maximo + 5 * cantidad) // (10 * cantidad)  # .5 hacia arriba, como la rúbrica
    if modo == 'promedio_10':
        total = (total * 2 + 7) // 14  # promedio de 7 criterios, redondeo positivo
    if total > maximo:
        raise ValueError('El puntaje supera la escala de ' + str(maximo))
    return total


def validar_payload_evaluacion(payload):
    permitidos = set(EVALUACION_DOCENTE_CAMPOS) | set(EVALUACION_DOCENTE_IDENTIFICADORES) | {
        "docente", "devolucion", "observaciones", "sugerencia_ia", "estado", "criterios_rubrica", "sin_puntuar"
    }
    desconocidos = sorted(set(payload) - permitidos)
    if desconocidos:
        raise ValueError("Campos de evaluacion no reconocidos: " + ", ".join(desconocidos))
    rubrica = payload.get("criterios_rubrica")
    if rubrica is not None and not isinstance(rubrica, dict):
        raise ValueError("criterios_rubrica debe ser un objeto {criterio: puntaje}")
    faltan = payload.get("sin_puntuar")
    if faltan is not None and not (isinstance(faltan, list) and len(faltan) <= 40
                                   and all(isinstance(c, str) and len(c) <= 80 for c in faltan)):
        raise ValueError("sin_puntuar debe ser una lista de criterios")
    if faltan and payload.get("estado") == "cerrada":
        raise ValueError("Faltan puntajes: no se puede cerrar la evaluación.")
    return payload


RUBRICA_MAX_CRITERIO = 5
RUBRICA_MAX_PONDERADA = 4  # rúbricas con pesos: niveles 0 (sin evidencia) a 4 (destacado)
_PESO = re.compile(r"\s*\(\s*peso\s*(\d{1,3})\s*\)\s*$", re.I)


def _id_criterio(nombre):
    plano = "".join(c for c in unicodedata.normalize("NFD", nombre) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", plano.lower()).strip("_")[:60]


_TOTAL = re.compile(r"total|puntaje|puntaje_total|escala")
_TRAMO_PUNTOS = r"\s*([^.:;\n][^.:\n]{2,89}?)\s*:\s*(\d{1,3})(?:\s*puntos?)?\s*(?:\.|;|\n|$)"


def _criterios_por_puntos(texto):
    """«Nombre: 2 puntos. Otro: 3. … Total: 10.»: cada criterio pesa sus puntos.

    Solo vale si todo el texto tiene esa forma y, cuando declara un total, la suma coincide.
    """
    plano = str(texto or "").strip()
    if not re.fullmatch("(?:" + _TRAMO_PUNTOS + r")+\s*", plano):
        return []
    tramos = [(n.strip().lstrip("-•* "), int(v)) for n, v in re.findall(_TRAMO_PUNTOS, plano)]
    totales = [v for n, v in tramos if _TOTAL.fullmatch(_id_criterio(n))]
    partes = [(n, v) for n, v in tramos if not _TOTAL.fullmatch(_id_criterio(n))]
    suma = sum(v for _, v in partes)
    if len(partes) < 3 or any(v <= 0 for _, v in partes) or any(t != suma for t in totales):
        return []
    if len({_id_criterio(n) for n, _ in partes}) != len(partes):
        return []
    return [{"id": _id_criterio(n), "nombre": n, "descripcion": f"{v} de {suma} puntos", "peso": v} for n, v in partes]


def _criterios_en_lineas(texto, sin_dos_puntos=False):
    """Un criterio por viñeta: '- Nombre: descripción' y, si se pide, también '- Criterio.'."""
    criterios, vistos = [], set()
    for linea in str(texto or "").splitlines():
        m = re.match(r"^\s*(?:[-•*]|\d+[.)])\s*([^:]{3,80}?)\s*:\s*(\S.*)$", linea)
        if m:
            nombre, descripcion = m.group(1).strip(), m.group(2).strip()
        else:
            m = sin_dos_puntos and re.match(r"^\s*(?:[-•*]|\d+[.)])\s*(\S.{2,219}?)\s*[.;]?\s*$", linea)
            if not m or m.group(1).endswith(":"):
                continue
            nombre, descripcion = m.group(1).strip(), ""
        peso = _PESO.search(nombre)
        if peso:
            nombre = nombre[:peso.start()].strip()
        cid = _id_criterio(nombre)
        if not cid or cid in vistos or _TOTAL.fullmatch(cid):
            continue
        vistos.add(cid)
        criterio = {"id": cid, "nombre": nombre, "descripcion": descripcion}
        if peso and int(peso.group(1)) > 0:
            criterio["peso"] = int(peso.group(1))
        criterios.append(criterio)
    return criterios if len(criterios) >= 3 else []


def criterios_desde_rubrica(texto):
    """Criterios de la rúbrica del caso: '- Nombre: descripción', '- Criterio.' o «Nombre: 2 puntos. …».

    Los dos últimos formatos solo se prueban si el primero no reconoce tres criterios, para no cambiar
    las rúbricas que ya se leían. Si ninguno alcanza se usa el formulario clásico de siete campos.
    """
    criterios = _criterios_en_lineas(texto) or _criterios_en_lineas(texto, sin_dos_puntos=True)
    if not criterios:
        return _criterios_por_puntos(texto)
    # Los pesos valen solo si todos los criterios los tienen; si no, todos pesan lo mismo.
    if not all("peso" in c for c in criterios):
        for c in criterios:
            c.pop("peso", None)
    return criterios


def rubrica_ponderada(criterios):
    return bool(criterios) and all(c.get("peso") for c in criterios)


def nivel_maximo_rubrica(criterios):
    return RUBRICA_MAX_PONDERADA if rubrica_ponderada(criterios) else RUBRICA_MAX_CRITERIO


def calcular_puntaje_rubrica(valores, criterios, maximo):
    """Suma de criterios 0-5 escalada a la escala total del caso, con redondeo hacia arriba en .5.

    Con pesos: cada criterio aporta peso × nivel ÷ 4 y el total se lleva a la escala del caso.
    """
    ids = [c["id"] for c in criterios]
    if not ids:
        raise ValueError("El caso no tiene criterios de rúbrica reconocibles")
    if set(valores) != set(ids):
        raise ValueError("Los criterios no coinciden con la rúbrica del caso")
    tope = nivel_maximo_rubrica(criterios)
    for v in valores.values():
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= tope:
            raise ValueError("Los criterios deben ser enteros entre 0 y " + str(tope))
    if rubrica_ponderada(criterios):
        ponderado = sum(c["peso"] * valores[c["id"]] for c in criterios)
        pesos = sum(c["peso"] for c in criterios)
        return (2 * ponderado * maximo + tope * pesos) // (2 * tope * pesos)
    suma, cantidad = sum(valores.values()), len(ids)
    return (2 * suma * maximo + RUBRICA_MAX_CRITERIO * cantidad) // (2 * RUBRICA_MAX_CRITERIO * cantidad)
