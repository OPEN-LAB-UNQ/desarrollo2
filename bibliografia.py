"""Bibliografía de marco por actividad: el docente sube textos y la IA de acompañamiento usa los pasajes pertinentes.

No se guardan los archivos originales: solo título, autor y el texto extraído, dividido en fragmentos.
En cada respuesta, la IA recibe únicamente los fragmentos más relacionados con lo que escribió el estudiante.
Los estudiantes ven la lista (título y autor); no descargan archivos ni leen el texto completo.
"""
import io
import re
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path

from flask import jsonify, request, session

MAX_BYTES = 8 * 1024 * 1024          # igual que MAX_CONTENT_LENGTH de la aplicación
MAX_DOCUMENTOS = 20                  # por actividad
MAX_CARACTERES_DOC = 600_000         # unas 300 páginas
MIN_CARACTERES_DOC = 200             # menos que esto suele ser un PDF escaneado
FRAGMENTO = 1200
SOLAPAMIENTO = 200
MAX_FRAGMENTOS_IA = 3
MAX_CARACTERES_IA = 3600
EXTENSIONES = {".pdf": "pdf", ".docx": "docx", ".txt": "texto", ".md": "texto"}

_STOP = set("""
a al algo algun alguna algunas alguno algunos ante antes aqui asi aun bajo bien cada como con contra cual cuales
cuando de del desde donde dos el ella ellas ello ellos en entre era eran es esa esas ese eso esos esta estaba estado
estan estar este esto estos fue fueron ha habia han hasta hay la las le les lo los mas me mi mientras mismo muy nada
ni no nos nosotros o otra otras otro otros para pero poco por porque que quien se sea segun ser si sido sin sobre
solo son su sus tambien tan tanto te tiene tienen todo todos tu un una uno unos ya yo the and for that with this
""".split())


class BibliografiaError(ValueError):
    """Error con un mensaje para mostrar al docente."""


def ensure_schema(db):
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS bibliografia_documentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                titulo TEXT NOT NULL,
                autor TEXT NOT NULL DEFAULT '',
                nombre_archivo TEXT NOT NULL,
                tipo TEXT NOT NULL,
                caracteres INTEGER NOT NULL,
                subido_por TEXT NOT NULL,
                t TEXT NOT NULL)"""
        )
        c.execute(
            """CREATE TABLE IF NOT EXISTS bibliografia_fragmentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                documento_id INTEGER NOT NULL,
                session_id INTEGER NOT NULL,
                orden INTEGER NOT NULL,
                texto TEXT NOT NULL)"""
        )
        c.execute("CREATE INDEX IF NOT EXISTS bibliografia_doc_sesion ON bibliografia_documentos(session_id)")
        c.execute("CREATE INDEX IF NOT EXISTS bibliografia_frag_sesion ON bibliografia_fragmentos(session_id)")


# ------------------------------------------------------------------ extracción

def _limpiar(texto):
    texto = texto.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    texto = re.sub(r"[ \t\f\v]+", " ", texto)
    texto = re.sub(r"-\n(?=[a-záéíóúñ])", "", texto)          # palabras cortadas al final de línea
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def _texto_pdf(datos):
    from pypdf import PdfReader
    try:
        lector = PdfReader(io.BytesIO(datos))
        if lector.is_encrypted:
            lector.decrypt("")
        return "\n\n".join((pagina.extract_text() or "") for pagina in lector.pages)
    except Exception as e:  # PDF dañado o protegido
        raise BibliografiaError("No se pudo leer el PDF. Probá exportarlo de nuevo o subirlo como Word o texto.") from e


def _texto_docx(datos):
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
    except Exception as e:
        raise BibliografiaError("No se pudo leer el documento de Word (.docx).") from e
    parrafos = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        parrafos.append("".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p)))
    import html
    return html.unescape("\n\n".join(parrafos))


def _texto_plano(datos):
    for codificacion in ("utf-8-sig", "latin-1"):
        try:
            return datos.decode(codificacion)
        except UnicodeDecodeError:
            continue
    raise BibliografiaError("No se pudo leer el archivo de texto.")


def extraer_texto(nombre_archivo, datos):
    """(tipo, texto) del archivo; BibliografiaError si el formato no sirve."""
    extension = Path(nombre_archivo or "").suffix.lower()
    tipo = EXTENSIONES.get(extension)
    if not tipo:
        raise BibliografiaError("Formato no admitido. Subí un PDF, un Word (.docx) o un texto (.txt o .md).")
    if not datos:
        raise BibliografiaError("El archivo está vacío.")
    if len(datos) > MAX_BYTES:
        raise BibliografiaError("El archivo supera los 8 MB.")
    if tipo == "pdf":
        if not datos.startswith(b"%PDF"):
            raise BibliografiaError("El archivo no parece un PDF.")
        texto = _texto_pdf(datos)
    elif tipo == "docx":
        texto = _texto_docx(datos)
    else:
        texto = _texto_plano(datos)
    texto = _limpiar(texto)
    if len(texto) < MIN_CARACTERES_DOC:
        raise BibliografiaError("No se encontró texto para leer. Si es un PDF escaneado (una imagen), "
                                "necesita reconocimiento de texto antes de subirlo.")
    if len(texto) > MAX_CARACTERES_DOC:
        raise BibliografiaError("El texto es demasiado largo (más de unas 300 páginas). Subí los capítulos que usa la actividad.")
    return tipo, texto


def fragmentar(texto):
    """Fragmentos de unos 1200 caracteres, cortados en espacios, que se solapan para no perder ideas en el borde."""
    fragmentos, inicio = [], 0
    while inicio < len(texto):
        fin = min(inicio + FRAGMENTO, len(texto))
        if fin < len(texto):
            corte = texto.rfind(" ", inicio + FRAGMENTO // 2, fin)
            fin = corte if corte > inicio else fin
        trozo = texto[inicio:fin].strip()
        if trozo:
            fragmentos.append(trozo)
        if fin >= len(texto):
            break
        inicio = max(fin - SOLAPAMIENTO, inicio + 1)
        espacio = texto.find(" ", inicio)
        inicio = espacio + 1 if 0 <= espacio < fin else inicio
    return fragmentos


# ------------------------------------------------------------------ búsqueda

def _tokens(texto):
    texto = unicodedata.normalize("NFKD", str(texto or "").lower())
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    return [t for t in re.findall(r"[a-z0-9]{3,}", texto) if t not in _STOP]


def buscar(db, session_id, consulta, limite=MAX_FRAGMENTOS_IA):
    """Fragmentos de la actividad más relacionados con la consulta (coincidencia de palabras, ponderada por rareza)."""
    pedidas = set(_tokens(consulta))
    if not pedidas:
        return []
    with db() as c:
        filas = c.execute(
            "SELECT f.id, f.texto, d.titulo, d.autor FROM bibliografia_fragmentos f "
            "JOIN bibliografia_documentos d ON d.id = f.documento_id WHERE f.session_id = ?",
            (int(session_id),),
        ).fetchall()
    if not filas:
        return []
    import math
    tokens_por_fila = [set(_tokens(f["texto"])) for f in filas]
    frecuencia = {}
    for tokens in tokens_por_fila:
        for t in tokens & pedidas:
            frecuencia[t] = frecuencia.get(t, 0) + 1
    total = len(filas)
    puntajes = []
    for fila, tokens in zip(filas, tokens_por_fila):
        comunes = tokens & pedidas
        if not comunes:
            continue
        puntaje = sum(math.log(1 + total / frecuencia[t]) for t in comunes)
        puntajes.append((puntaje, fila))
    puntajes.sort(key=lambda par: par[0], reverse=True)
    return [dict(fila) for _, fila in puntajes[:limite]]


def fragmentos_para_ia(db, session_id, consulta):
    """Los fragmentos relacionados con la consulta, recortados al máximo de texto que se le envía a la IA."""
    usados, salida = 0, []
    for f in buscar(db, session_id, consulta):
        texto = f["texto"][: max(0, MAX_CARACTERES_IA - usados)]
        if not texto:
            break
        usados += len(texto)
        salida.append({"titulo": f["titulo"], "autor": f["autor"], "texto": texto})
    return salida


def bloque_para_ia(db, session_id, consulta):
    """Texto a sumar a la consigna de la IA. Vacío si la actividad no tiene bibliografía."""
    documentos = listar(db, session_id)
    if not documentos:
        return ""
    lista = "; ".join(f"«{d['titulo']}»" + (f" — {d['autor']}" if d["autor"] else "") for d in documentos)
    bloque = (
        "\n\nBIBLIOGRAFÍA DE MARCO DEFINIDA POR EL DOCENTE PARA ESTA ACTIVIDAD:\n"
        "- Usala para orientar: formular preguntas, pedir fundamentos o señalar conceptos. Si citás una idea, nombrá título y autor.\n"
        "- No reproduzcas pasajes largos ni la uses para darle al estudiante la respuesta de la actividad.\n"
        "- Si los fragmentos no se relacionan con lo que plantea el estudiante, no los menciones. No inventes contenidos de los textos.\n"
        f"Textos de la actividad: {lista}.\n"
    )
    fragmentos = []
    for i, f in enumerate(fragmentos_para_ia(db, session_id, consulta), start=1):
        texto = f["texto"]
        autor = f" ({f['autor']})" if f["autor"] else ""
        fragmentos.append(f"[{i}] {f['titulo']}{autor}: «{texto}»")
    if fragmentos:
        bloque += "Fragmentos pertinentes para este turno:\n" + "\n".join(fragmentos) + "\n"
    return bloque


# ------------------------------------------------------------------ datos

def listar(db, session_id):
    with db() as c:
        filas = c.execute(
            "SELECT d.id, d.titulo, d.autor, d.nombre_archivo, d.tipo, d.caracteres, d.subido_por, d.t, "
            "(SELECT COUNT(*) FROM bibliografia_fragmentos f WHERE f.documento_id = d.id) AS fragmentos "
            "FROM bibliografia_documentos d WHERE d.session_id = ? ORDER BY d.id",
            (int(session_id),),
        ).fetchall()
    return [dict(f) for f in filas]


def guardar_documento(db, session_id, titulo, autor, nombre_archivo, datos, docente):
    if len(listar(db, session_id)) >= MAX_DOCUMENTOS:
        raise BibliografiaError(f"La actividad ya tiene {MAX_DOCUMENTOS} textos. Quitá alguno antes de sumar otro.")
    tipo, texto = extraer_texto(nombre_archivo, datos)
    nombre = Path(nombre_archivo).name[:200]
    titulo = (str(titulo or "").strip() or Path(nombre).stem)[:200]
    autor = str(autor or "").strip()[:200]
    fragmentos = fragmentar(texto)
    with db() as c:
        cur = c.execute(
            "INSERT INTO bibliografia_documentos (session_id, titulo, autor, nombre_archivo, tipo, caracteres, subido_por, t) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (int(session_id), titulo, autor, nombre, tipo, len(texto), docente, datetime.now().isoformat(timespec="seconds")),
        )
        documento_id = int(cur.lastrowid)
        for orden, trozo in enumerate(fragmentos):
            c.execute(
                "INSERT INTO bibliografia_fragmentos (documento_id, session_id, orden, texto) VALUES (?, ?, ?, ?)",
                (documento_id, int(session_id), orden, trozo),
            )
    return documento_id


def actividad_de_documento(db, documento_id):
    with db() as c:
        fila = c.execute("SELECT session_id FROM bibliografia_documentos WHERE id = ?", (int(documento_id),)).fetchone()
    return int(fila["session_id"]) if fila else None


def borrar_documento(db, documento_id):
    with db() as c:
        c.execute("DELETE FROM bibliografia_fragmentos WHERE documento_id = ?", (int(documento_id),))
        c.execute("DELETE FROM bibliografia_documentos WHERE id = ?", (int(documento_id),))


# ------------------------------------------------------------------ rutas

def register(app, db, limiter, exigir_actividad, actividad_alumno, log_evento=None):
    """Rutas del docente (con permisos por actividad) y del estudiante (solo la lista de su actividad).

    - exigir_actividad(accion, alumno_id=None, session_id=None) -> (caso_id, session_id), 403 si no hay permiso.
    - actividad_alumno() -> session_id de la actividad asignada al estudiante, o None.
    """

    def _publico(d):
        return {k: d[k] for k in ("id", "titulo", "autor", "nombre_archivo", "tipo", "caracteres", "fragmentos", "subido_por", "t")}

    @app.route("/api/docente/bibliografia")
    def api_docente_bibliografia():
        _, session_id = exigir_actividad("ver", session_id=request.args.get("session_id"))
        return jsonify({"session_id": session_id, "documentos": [_publico(d) for d in listar(db, session_id)],
                        "max_documentos": MAX_DOCUMENTOS})

    @app.route("/api/docente/bibliografia", methods=["POST"])
    @limiter.limit("30 per hour")
    def api_docente_bibliografia_subir():
        _, session_id = exigir_actividad("editar", session_id=request.form.get("session_id"))
        archivo = request.files.get("archivo")
        if not archivo or not archivo.filename:
            return jsonify({"error": "Elegí un archivo para subir."}), 400
        datos = archivo.read(MAX_BYTES + 1)
        docente = session.get("username", "docente")
        try:
            documento_id = guardar_documento(db, session_id, request.form.get("titulo"), request.form.get("autor"),
                                             archivo.filename, datos, docente)
        except BibliografiaError as e:
            return jsonify({"error": str(e)}), 400
        if log_evento:
            log_evento("BIBLIOGRAFIA", docente, f"Sumó bibliografía de marco a la actividad (documento {documento_id}).",
                       session_id=session_id)
        return jsonify({"ok": True, "id": documento_id, "documentos": [_publico(d) for d in listar(db, session_id)]})

    @app.route("/api/docente/bibliografia/<int:documento_id>", methods=["DELETE"])
    def api_docente_bibliografia_borrar(documento_id):
        session_id = actividad_de_documento(db, documento_id)
        if session_id is None:
            return jsonify({"error": "No existe ese texto."}), 404
        exigir_actividad("editar", session_id=session_id)
        borrar_documento(db, documento_id)
        return jsonify({"ok": True, "documentos": [_publico(d) for d in listar(db, session_id)]})

    @app.route("/api/alumno/bibliografia")
    def api_alumno_bibliografia():
        if session.get("rol") != "alumno":
            return jsonify({"error": "No autorizado"}), 403
        session_id = actividad_alumno()
        if not session_id:
            return jsonify({"documentos": []})
        return jsonify({"documentos": [{"titulo": d["titulo"], "autor": d["autor"]} for d in listar(db, session_id)]})
