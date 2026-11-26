"""Verificación de las citas de la IA de apoyo al docente.

La sugerencia de evaluación pide una cita textual «...» por cada evidencia. Una cita que la IA corrige, resume o inventa
no sirve para consultar el original, y mezcla evidencia con interpretación. Esta verificación compara cada cita con el registro
que recibió la IA y, si no figura tal cual, lo avisa en el mismo punto, para que el docente lo revise sin aceptar la lectura automática.
No cambia el contenido de la IA: solo agrega un aviso y cuenta.
"""
import re
import unicodedata

AVISO = " ⚠ Cita no textual: no figura tal cual en el registro; revisá el original."


def normalizar(texto):
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9% ]+", " ", t.lower())).strip()


def marcar(data, fuente):
    """Agrega AVISO a cada punto de `data['criterios']` con una cita que no está textual en `fuente`.

    Devuelve el mismo `data` con la clave `verificacion_citas` = {"citas": n, "no_textuales": m}. Tolera estructuras inesperadas.
    """
    criterios = data.get("criterios") if isinstance(data, dict) else None
    if not isinstance(criterios, dict):
        return data
    fuente_n = normalizar(fuente)
    total = no_textuales = 0
    for criterio in criterios.values():
        if not isinstance(criterio, dict):
            continue
        for lado in ("a_favor", "en_contra"):
            puntos = criterio.get(lado)
            if not isinstance(puntos, list):
                continue
            for i, punto in enumerate(puntos):
                if not isinstance(punto, str):
                    continue
                citas = re.findall(r"«([^»]{3,400})»", punto)
                if not citas:
                    continue
                total += len(citas)
                malas = [c for c in citas if normalizar(c) not in fuente_n]
                no_textuales += len(malas)
                if malas and AVISO not in punto:
                    puntos[i] = punto + AVISO
    data["verificacion_citas"] = {"citas": total, "no_textuales": no_textuales}
    return data
