# -*- coding: utf-8 -*-
import os
import datetime
import json
import re
from db_backend import connect
from evaluation_contract import modo_evaluacion, calcular_puntaje, criterios_desde_rubrica, calcular_puntaje_rubrica, nivel_maximo_rubrica, ESCALA_NOTA, nota_sobre_10
from message_channels import message_kind, MESSAGE_KIND_SQL

try:
    from flask import has_request_context, session
except Exception:
    has_request_context = None
    session = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Permite a las pruebas aislarse del archivo de la app sin importar antes db.py.
DB_PATH = os.getenv("DESARROLLO2_SQLITE_PATH") or os.path.join(BASE_DIR, "mensajes_aulas.db")


# Caso con el que arranca una instalación nueva: se edita desde el panel docente.
# En orden: eje, descripción, consigna, preguntas guía, instrucciones para la IA y rúbrica.
CASO_DE_EJEMPLO = (
    "Decidir con evidencia",
    "Caso de ejemplo: una escuela evalúa reemplazar su feria anual de ciencias por proyectos trimestrales.",
    "Proponé qué debería hacer la escuela y justificalo con al menos una evidencia y una alternativa que hayas considerado.",
    "¿A quiénes afecta la decisión? ¿Qué dato te haría cambiar de opinión?",
    "Acompañá con preguntas breves. No des la respuesta ni resuelvas la consigna.",
    "Fundamentación de la decisión, uso de evidencia y consideración de alternativas.",
)


class DBConn:
    def __enter__(self):
        self.conn = connect(DB_PATH)
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            self.conn.commit()
        else:
            self.conn.rollback()
        self.conn.close()


def ahora():
    return datetime.datetime.now().isoformat()


def row_to_dict(row):
    return dict(row) if row else None


def _safe_json_loads(valor, default=None):
    if default is None:
        default = []
    try:
        return json.loads(valor) if valor else default
    except Exception:
        return default


# Lee caso_id/session_id desde la sesión Flask solo para alumnos.
# El docente debe operar con contexto explícito para evitar cruces entre cursos.
def _session_int(nombre):
    try:
        if has_request_context and has_request_context() and session:
            if session.get("rol") != "alumno":
                return None
            valor = session.get(nombre)
            return int(valor) if valor else None
    except Exception:
        return None
    return None


# ==============================================================================
# INICIALIZACIÓN DE BASE DE DATOS
# ==============================================================================
def init_db():
    with DBConn() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS configuracion (clave TEXT PRIMARY KEY, valor TEXT)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS casos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL, eje TEXT, descripcion TEXT, consigna TEXT,
                preguntas_guia TEXT, prompt_ia TEXT, rubrica TEXT,
                activo INTEGER DEFAULT 1, creado_en TEXT, actualizado_en TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sesiones_actividad (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL, descripcion TEXT, caso_id INTEGER,
                activa INTEGER DEFAULT 1,
                mecanismo_edid TEXT DEFAULT 'pregunta_socratica',
                requiere_fuentes INTEGER DEFAULT 0,
                requiere_declaracion INTEGER DEFAULT 0,
                retencion_dias TEXT DEFAULT '',
                analizar_diversidad INTEGER DEFAULT 0,
                objetivos_aprendizaje TEXT DEFAULT '',
                reglas_ia TEXT DEFAULT '',
                criterios_aprendizaje TEXT DEFAULT '',
                diseno_actividad TEXT DEFAULT '{}',
                creada_en TEXT, actualizada_en TEXT
            )
        """)
        columnas_sesion = {r["name"] for r in conn.execute("PRAGMA table_info(sesiones_actividad)").fetchall()}
        if "mecanismo_edid" not in columnas_sesion:
            conn.execute("ALTER TABLE sesiones_actividad ADD COLUMN mecanismo_edid TEXT DEFAULT 'pregunta_socratica'")
        if "requiere_fuentes" not in columnas_sesion:
            conn.execute("ALTER TABLE sesiones_actividad ADD COLUMN requiere_fuentes INTEGER DEFAULT 0")
        if "requiere_declaracion" not in columnas_sesion:
            conn.execute("ALTER TABLE sesiones_actividad ADD COLUMN requiere_declaracion INTEGER DEFAULT 0")
        if "retencion_dias" not in columnas_sesion:
            conn.execute("ALTER TABLE sesiones_actividad ADD COLUMN retencion_dias TEXT DEFAULT ''")
        if "analizar_diversidad" not in columnas_sesion:
            conn.execute("ALTER TABLE sesiones_actividad ADD COLUMN analizar_diversidad INTEGER DEFAULT 0")
        if "objetivos_aprendizaje" not in columnas_sesion:
            conn.execute("ALTER TABLE sesiones_actividad ADD COLUMN objetivos_aprendizaje TEXT DEFAULT ''")
        if "reglas_ia" not in columnas_sesion:
            conn.execute("ALTER TABLE sesiones_actividad ADD COLUMN reglas_ia TEXT DEFAULT ''")
        if "criterios_aprendizaje" not in columnas_sesion:
            conn.execute("ALTER TABLE sesiones_actividad ADD COLUMN criterios_aprendizaje TEXT DEFAULT ''")
        if "diseno_actividad" not in columnas_sesion:
            conn.execute("ALTER TABLE sesiones_actividad ADD COLUMN diseno_actividad TEXT DEFAULT '{}'")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS mensajes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT, session_id INTEGER, caso_id INTEGER,
                remitente TEXT, canal TEXT,
                espacio TEXT DEFAULT 'General',
                tipo_evento TEXT DEFAULT 'chat',
                mensaje TEXT, metadatos TEXT, t TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS entregas_finales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT, session_id INTEGER, caso_id INTEGER, t TEXT,
                contenido_entrega TEXT, conceptos_incorporados TEXT,
                evidencia_proceso TEXT, calidad_general TEXT
            )
        """)
        columnas_entrega = {r['name'] for r in conn.execute('PRAGMA table_info(entregas_finales)')}
        if 'submission_id' not in columnas_entrega:
            conn.execute('ALTER TABLE entregas_finales ADD COLUMN submission_id TEXT')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_entrega_solicitud '
                     'ON entregas_finales(alumno_id,caso_id,session_id,submission_id)')
        conn.execute("""
            CREATE TABLE IF NOT EXISTS evidencias_aprendizaje (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL,
                session_id INTEGER NOT NULL,
                caso_id INTEGER NOT NULL,
                produccion_inicial TEXT,
                produccion_inicial_t TEXT,
                reflexion_metacognitiva TEXT,
                reflexion_metacognitiva_t TEXT,
                comprobacion_posterior TEXT,
                comprobacion_posterior_t TEXT,
                fuentes_contrastadas TEXT,
                fuentes_contrastadas_t TEXT,
                actualizado_en TEXT,
                UNIQUE (alumno_id, caso_id, session_id)
            )
        """)
        columnas_evidencia = {r["name"] for r in conn.execute("PRAGMA table_info(evidencias_aprendizaje)").fetchall()}
        if "fuentes_contrastadas" not in columnas_evidencia:
            conn.execute("ALTER TABLE evidencias_aprendizaje ADD COLUMN fuentes_contrastadas TEXT")
        if "fuentes_contrastadas_t" not in columnas_evidencia:
            conn.execute("ALTER TABLE evidencias_aprendizaje ADD COLUMN fuentes_contrastadas_t TEXT")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS comprobaciones_diferidas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL,
                session_id INTEGER NOT NULL,
                caso_id INTEGER NOT NULL,
                dias_objetivo INTEGER NOT NULL,
                contenido TEXT NOT NULL,
                t TEXT NOT NULL,
                UNIQUE (alumno_id, caso_id, session_id, dias_objetivo)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS declaraciones_autoria (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL, session_id INTEGER NOT NULL, caso_id INTEGER NOT NULL,
                herramientas TEXT, usos TEXT, decisiones TEXT,
                confirmacion_autoria INTEGER DEFAULT 0, t TEXT,
                UNIQUE (alumno_id, caso_id, session_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS validaciones_docentes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL, session_id INTEGER NOT NULL, caso_id INTEGER NOT NULL,
                docente TEXT, defensa_oral INTEGER DEFAULT 0, actividad_presencial INTEGER DEFAULT 0,
                produccion_manuscrita INTEGER DEFAULT 0, preguntas_comprobacion INTEGER DEFAULT 0,
                correspondencia TEXT, observaciones TEXT, t TEXT, actualizado_en TEXT,
                UNIQUE (alumno_id, caso_id, session_id)
            )
        """)

        # estado_alumnos con PK compuesta (alumno_id, caso_id, session_id)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS estado_alumnos (
                alumno_id TEXT NOT NULL,
                session_id INTEGER NOT NULL DEFAULT 0,
                caso_id INTEGER NOT NULL DEFAULT 0,
                congelado INTEGER DEFAULT 0,
                evaluando_a TEXT,
                alias_asignado TEXT,
                limite_t TEXT,
                PRIMARY KEY (alumno_id, caso_id, session_id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS alumnos_visibilidad (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL, caso_id INTEGER, session_id INTEGER,
                oculto INTEGER DEFAULT 0, motivo TEXT, actualizado_en TEXT
            )
        """)
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_alumnos_visibilidad_unica ON alumnos_visibilidad(alumno_id, caso_id, session_id)")

        conn.execute("CREATE TABLE IF NOT EXISTS eventos_pedagogicos (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, t TEXT, tipo TEXT, actor TEXT, detalle TEXT, caso_id INTEGER)")
        conn.execute("CREATE TABLE IF NOT EXISTS analisis_grupales (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, t TEXT, marco_tiempo TEXT, reporte_json TEXT, caso_id INTEGER)")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS evaluaciones_docentes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL, caso_id INTEGER, session_id INTEGER,
                docente TEXT, t TEXT, actualizado_en TEXT,
                comprension_problema INTEGER DEFAULT 0,
                decision_justificada INTEGER DEFAULT 0,
                uso_datos INTEGER DEFAULT 0,
                riesgos_ia INTEGER DEFAULT 0,
                dimension_humana INTEGER DEFAULT 0,
                uso_critico_ia INTEGER DEFAULT 0,
                claridad INTEGER DEFAULT 0,
                puntaje_total INTEGER DEFAULT 0,
                devolucion TEXT, observaciones TEXT, sugerencia_ia TEXT,
                estado TEXT DEFAULT 'borrador'
            )
        """)
        columnas_eval = {r["name"] for r in conn.execute("PRAGMA table_info(evaluaciones_docentes)").fetchall()}
        if "criterios_rubrica" not in columnas_eval:
            conn.execute("ALTER TABLE evaluaciones_docentes ADD COLUMN criterios_rubrica TEXT")
        if "escala" not in columnas_eval:
            # Vacía = evaluación anterior al 12/10/2026 (conserva la escala del caso); las nuevas guardan 10.
            conn.execute("ALTER TABLE evaluaciones_docentes ADD COLUMN escala INTEGER")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS evaluaciones_coevaluacion (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                revisor_id TEXT NOT NULL,
                evaluado_id TEXT,
                caso_id INTEGER,
                session_id INTEGER,
                mensaje_id INTEGER,
                docente TEXT,
                t TEXT,
                actualizado_en TEXT,
                pertinencia INTEGER DEFAULT 0,
                fundamentacion INTEGER DEFAULT 0,
                tono INTEGER DEFAULT 0,
                mejora INTEGER DEFAULT 0,
                puntaje_total INTEGER DEFAULT 0,
                devolucion TEXT,
                observaciones TEXT,
                estado TEXT DEFAULT 'borrador'
            )
        """)
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_eval_coeval_unica ON evaluaciones_coevaluacion(revisor_id, caso_id, session_id)")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS sugerencias_evaluacion_ia (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alumno_id TEXT NOT NULL, caso_id INTEGER, session_id INTEGER,
                docente TEXT, t TEXT, payload_json TEXT,
                decision TEXT DEFAULT 'pendiente',
                observacion_docente TEXT, resuelta_en TEXT
            )
        """)

        conn.execute("CREATE INDEX IF NOT EXISTS idx_mensajes_session ON mensajes(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_mensajes_alumno ON mensajes(alumno_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_session ON entregas_finales(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_evidencias_session ON evidencias_aprendizaje(session_id, caso_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_retencion_session ON comprobaciones_diferidas(session_id, caso_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_declaraciones_session ON declaraciones_autoria(session_id, caso_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_validaciones_session ON validaciones_docentes(session_id, caso_id)")

        # Migración: estado_alumnos con PK simple → PK compuesta
        pk_info = conn.execute("PRAGMA table_info(estado_alumnos)").fetchall()
        pk_cols = [r["name"] for r in pk_info if r["pk"] > 0]
        if pk_cols == ["alumno_id"]:
            conn.execute("ALTER TABLE estado_alumnos RENAME TO _estado_alumnos_bak")
            conn.execute("""
                CREATE TABLE estado_alumnos (
                    alumno_id TEXT NOT NULL,
                    session_id INTEGER NOT NULL DEFAULT 0,
                    caso_id INTEGER NOT NULL DEFAULT 0,
                    congelado INTEGER DEFAULT 0,
                    evaluando_a TEXT, alias_asignado TEXT, limite_t TEXT,
                    PRIMARY KEY (alumno_id, caso_id, session_id)
                )
            """)
            conn.execute("""
                INSERT INTO estado_alumnos (alumno_id, session_id, caso_id, congelado, evaluando_a, alias_asignado, limite_t)
                SELECT alumno_id, COALESCE(session_id, 0), COALESCE(caso_id, 0),
                       congelado, evaluando_a, alias_asignado, limite_t
                FROM _estado_alumnos_bak
            """)
            conn.execute("DROP TABLE _estado_alumnos_bak")

        conn.execute("INSERT OR IGNORE INTO configuracion (clave, valor) VALUES ('prompt_marco', 'Respondé de forma clara y breve. Guiá sin resolver la consigna completa.')")

        if conn.execute("SELECT COUNT(*) AS c FROM casos").fetchone()["c"] == 0:
            cur = conn.execute(
                "INSERT INTO casos (titulo, eje, descripcion, consigna, preguntas_guia, prompt_ia, rubrica, activo, creado_en, actualizado_en) VALUES ('Caso Inicial', ?, ?, ?, ?, ?, ?, 1, ?, ?)",
                CASO_DE_EJEMPLO + (ahora(), ahora())
            )
            conn.execute("INSERT OR REPLACE INTO configuracion (clave, valor) VALUES ('caso_activo_id', ?)", (str(cur.lastrowid),))


init_db()


# ==============================================================================
# CONFIGURACIÓN GENERAL
# ==============================================================================
def get_config(clave, default=None):
    with DBConn() as conn:
        row = conn.execute("SELECT valor FROM configuracion WHERE clave = ?", (clave,)).fetchone()
        return row["valor"] if row else default


def set_config(clave, valor):
    with DBConn() as conn:
        conn.execute(
            "INSERT INTO configuracion (clave, valor) VALUES (?, ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
            (clave, str(valor))
        )


def get_prompt_marco(session_id=None):
    # Por actividad: la instrucción de una actividad no se aplica a las demás (la global vieja queda guardada, sin uso).
    return get_config(f"prompt_marco:{int(session_id)}", "") if session_id else ""
def set_prompt_marco(v, session_id=None):
    if session_id:
        set_config(f"prompt_marco:{int(session_id)}", v)
MAX_POLITICAS = 6000
def get_politicas_institucionales(): return get_config("politicas_institucionales", "") or ""
def set_politicas_institucionales(v): set_config("politicas_institucionales", (v or "").strip()[:MAX_POLITICAS])
def get_prompt_coevaluacion(): return get_config("prompt_coevaluacion", "Evaluá si la devolución fue constructiva.")
def set_prompt_coevaluacion(v): set_config("prompt_coevaluacion", v)


# ==============================================================================
# CASOS
# ==============================================================================
def get_casos(incluir_archivados=False):
    sql = "SELECT * FROM casos" + ("" if incluir_archivados else " WHERE activo = 1") + " ORDER BY actualizado_en DESC, id DESC"
    with DBConn() as conn:
        return [row_to_dict(r) for r in conn.execute(sql).fetchall()]


def get_caso(caso_id):
    if not caso_id:
        return None
    with DBConn() as conn:
        return row_to_dict(conn.execute("SELECT * FROM casos WHERE id = ?", (caso_id,)).fetchone())


def get_puntaje_max_evaluacion(caso_id):
    """Devuelve la escala declarada por la rúbrica, con compatibilidad histórica."""
    caso = get_caso(caso_id) or {}
    rubrica = str(caso.get("rubrica") or "")
    match = re.search(r"\btotal\s*:?\s*(10|35)\b", rubrica, flags=re.IGNORECASE)
    if match:
        return int(match.group(1))
    return 10 if 17 <= int(caso_id or 0) <= 30 else 35


PUNTAJE_MAX_COEVALUACION = 20  # cuatro criterios de 0 a 5; se guarda así y se muestra sobre 10


def escala_evaluacion(ev, caso_id):
    """Escala de una evaluación docente: la propia si la guardó, la histórica del caso si es anterior, 10 si es nueva."""
    if ev and ev.get("escala"):
        return int(ev["escala"])
    if ev:
        return get_puntaje_max_evaluacion(caso_id)
    return ESCALA_NOTA


def get_caso_activo_id():
    caso_id_sesion = _session_int("caso_id")
    if caso_id_sesion:
        return caso_id_sesion
    try:
        caso_id = int(get_config("caso_activo_id"))
    except Exception:
        caso_id = None
    if caso_id:
        return caso_id
    casos = get_casos()
    if casos:
        set_config("caso_activo_id", casos[0]["id"])
        return casos[0]["id"]
    return None


def get_caso_activo():
    return get_caso(get_caso_activo_id())


def set_caso_activo(caso_id):
    caso = get_caso(caso_id)
    if not caso:
        return False
    set_config("caso_activo_id", caso_id)
    try:
        sid = get_sesion_activa_id()
        with DBConn() as conn:
            conn.execute("UPDATE sesiones_actividad SET caso_id = ?, actualizada_en = ? WHERE id = ?", (caso_id, ahora(), sid))
    except Exception:
        pass
    return True


def guardar_caso(caso_id=None, titulo="", eje="", descripcion="", consigna="", preguntas_guia="", prompt_ia="", rubrica=""):
    fecha = ahora()
    with DBConn() as conn:
        if caso_id:
            conn.execute(
                "UPDATE casos SET titulo=?, eje=?, descripcion=?, consigna=?, preguntas_guia=?, prompt_ia=?, rubrica=?, actualizado_en=? WHERE id=?",
                (titulo, eje, descripcion, consigna, preguntas_guia, prompt_ia, rubrica, fecha, caso_id)
            )
            return int(caso_id)
        cur = conn.execute(
            "INSERT INTO casos (titulo, eje, descripcion, consigna, preguntas_guia, prompt_ia, rubrica, activo, creado_en, actualizado_en) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (titulo, eje, descripcion, consigna, preguntas_guia, prompt_ia, rubrica, fecha, fecha)
        )
        return int(cur.lastrowid)


def duplicar_caso(caso_id):
    c = get_caso(caso_id)
    return guardar_caso(None, f"{c['titulo']} (copia)", c['eje'], c['descripcion'], c['consigna'], c['preguntas_guia'], c['prompt_ia'], c['rubrica']) if c else None


def archivar_caso(caso_id):
    """No archiva un caso que alguna actividad usa: la invitación seguiría a la vista y las altas fallarían."""
    with DBConn() as conn:
        if conn.execute("SELECT 1 FROM sesiones_actividad WHERE caso_id=? LIMIT 1", (caso_id,)).fetchone():
            return False
        conn.execute("UPDATE casos SET activo=0 WHERE id=?", (caso_id,))
    return True


# ==============================================================================
# SESIONES
# ==============================================================================
def get_sesion_activa_id():
    session_id_sesion = _session_int("session_id")
    if session_id_sesion:
        return session_id_sesion
    valor = get_config("sesion_activa_id")
    try:
        session_id = int(valor)
    except Exception:
        session_id = None

    with DBConn() as conn:
        if session_id:
            row = conn.execute("SELECT id FROM sesiones_actividad WHERE id = ?", (session_id,)).fetchone()
            if row:
                return int(row["id"])

        row = conn.execute("SELECT id FROM sesiones_actividad WHERE activa = 1 ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            row = conn.execute("SELECT id FROM sesiones_actividad ORDER BY id ASC LIMIT 1").fetchone()

        if row:
            set_config("sesion_activa_id", row["id"])
            return int(row["id"])
    return None


def get_sesion_activa():
    sid = get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            "SELECT s.*, c.titulo AS caso_titulo FROM sesiones_actividad s LEFT JOIN casos c ON c.id = s.caso_id WHERE s.id = ?",
            (sid,)
        ).fetchone()
    return row_to_dict(row)


def get_sesiones():
    with DBConn() as conn:
        rows = conn.execute("""
            SELECT s.*, c.titulo AS caso_titulo,
                (SELECT COUNT(DISTINCT alumno_id) FROM mensajes m WHERE m.session_id = s.id AND alumno_id IS NOT NULL AND alumno_id NOT IN ('', 'Todos')) AS alumnos,
                (SELECT COUNT(*) FROM mensajes m WHERE m.session_id = s.id) AS mensajes,
                (SELECT COUNT(*) FROM entregas_finales e WHERE e.session_id = s.id) AS entregas
            FROM sesiones_actividad s
            LEFT JOIN casos c ON c.id = s.caso_id
            ORDER BY s.id DESC
        """).fetchall()
    return [row_to_dict(r) for r in rows]


def normalizar_mecanismo_edid(valor):
    opciones = {"produccion_previa", "pregunta_socratica", "exploracion_flexible"}
    valor = str(valor or "").strip().lower()
    return valor if valor in opciones else "pregunta_socratica"


def get_mecanismo_edid(session_id=None):
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute("SELECT mecanismo_edid FROM sesiones_actividad WHERE id=?", (session_id,)).fetchone()
    return normalizar_mecanismo_edid(row["mecanismo_edid"] if row else None)


def set_mecanismo_edid(session_id, mecanismo):
    mecanismo = normalizar_mecanismo_edid(mecanismo)
    with DBConn() as conn:
        conn.execute("UPDATE sesiones_actividad SET mecanismo_edid=?, actualizada_en=? WHERE id=?", (mecanismo, ahora(), session_id))
    return mecanismo


def normalizar_retencion_dias(valor):
    dias = []
    for parte in str(valor or "").split(","):
        try:
            n = int(parte.strip())
            if 0 <= n <= 365 and n not in dias:
                dias.append(n)
        except Exception:
            continue
    return sorted(dias)[:6]


def get_configuracion_pedagogica_sesion(session_id=None):
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            "SELECT mecanismo_edid, requiere_fuentes, requiere_declaracion, retencion_dias, analizar_diversidad, objetivos_aprendizaje, reglas_ia, criterios_aprendizaje, diseno_actividad FROM sesiones_actividad WHERE id=?",
            (session_id,)
        ).fetchone()
    return {
        "mecanismo": normalizar_mecanismo_edid(row["mecanismo_edid"] if row else None),
        "requiere_fuentes": bool(row["requiere_fuentes"]) if row else False,
        "requiere_declaracion": bool(row["requiere_declaracion"]) if row else False,
        "retencion_dias": normalizar_retencion_dias(row["retencion_dias"] if row else ""),
        "analizar_diversidad": bool(row["analizar_diversidad"]) if row else False,
        "objetivos_aprendizaje": row["objetivos_aprendizaje"] if row else "",
        "reglas_ia": row["reglas_ia"] if row else "",
        "criterios_aprendizaje": row["criterios_aprendizaje"] if row else "",
        "diseno_actividad": _safe_json_loads(row["diseno_actividad"] if row else "{}", {}),
    }


def set_configuracion_pedagogica_sesion(session_id, mecanismo=None, requiere_fuentes=False, requiere_declaracion=False,
                                        retencion_dias="", analizar_diversidad=False, objetivos_aprendizaje="",
                                        reglas_ia="", criterios_aprendizaje="", diseno_actividad=None):
    mecanismo = normalizar_mecanismo_edid(mecanismo)
    dias = normalizar_retencion_dias(retencion_dias)
    with DBConn() as conn:
        conn.execute(
            "UPDATE sesiones_actividad SET mecanismo_edid=?, requiere_fuentes=?, requiere_declaracion=?, retencion_dias=?, analizar_diversidad=?, objetivos_aprendizaje=?, reglas_ia=?, criterios_aprendizaje=?, diseno_actividad=?, actualizada_en=? WHERE id=?",
            (mecanismo, int(bool(requiere_fuentes)), int(bool(requiere_declaracion)), ",".join(map(str, dias)),
             int(bool(analizar_diversidad)), objetivos_aprendizaje or "", reglas_ia or "", criterios_aprendizaje or "",
             json.dumps(diseno_actividad or {}, ensure_ascii=False), ahora(), session_id)
        )
    return get_configuracion_pedagogica_sesion(session_id)


def crear_sesion(titulo="", caso_id=None, descripcion="", activar=True, mecanismo_edid="pregunta_socratica", responsable_id=None, asignado_por=""):
    titulo = (titulo or "").strip() or f"Sesión {datetime.datetime.now().strftime('%d/%m/%Y %H:%M')}"
    caso_id = caso_id if caso_id is not None else get_caso_activo_id()
    fecha = ahora()

    with DBConn() as conn:
        cur = conn.execute(
            "INSERT INTO sesiones_actividad (titulo, descripcion, caso_id, activa, mecanismo_edid, creada_en, actualizada_en) VALUES (?, ?, ?, 1, ?, ?, ?)",
            (titulo, descripcion or "", caso_id, normalizar_mecanismo_edid(mecanismo_edid), fecha, fecha)
        )
        sid = int(cur.lastrowid)
        if responsable_id:
            import permisos
            permisos.asignar(conn, responsable_id, sid, "responsable", asignado_por or "")

    if activar:
        activar_sesion(sid)
    return sid


def activar_sesion(session_id):
    with DBConn() as conn:
        row = conn.execute("SELECT id, caso_id FROM sesiones_actividad WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return False
        conn.execute("UPDATE sesiones_actividad SET actualizada_en = ? WHERE id = ?", (ahora(), session_id))
        conn.execute(
            "INSERT INTO configuracion (clave, valor) VALUES (?, ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
            ("sesion_activa_id", str(int(row["id"])))
        )
        if row["caso_id"]:
            conn.execute(
                "INSERT INTO configuracion (clave, valor) VALUES (?, ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
                ("caso_activo_id", str(int(row["caso_id"])))
            )
    return True


# ==============================================================================
# ALUMNOS Y MENSAJES
# ==============================================================================
def get_estado_alumno(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id() or 0
    session_id = session_id or get_sesion_activa_id() or 0
    with DBConn() as conn:
        row = conn.execute(
            "SELECT congelado, evaluando_a FROM estado_alumnos WHERE alumno_id=? AND caso_id=? AND session_id=?",
            (alumno_id, caso_id, session_id)
        ).fetchone()
        return {"congelado": bool(row["congelado"]), "evaluando_a": row["evaluando_a"]} if row else {"congelado": False, "evaluando_a": None}


def set_estado_alumno(alumno_id, congelado=None, evaluando_a=None, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id() or 0
    session_id = session_id or get_sesion_activa_id() or 0
    act = get_estado_alumno(alumno_id, caso_id, session_id)
    n_cong = congelado if congelado is not None else act["congelado"]
    n_eval = evaluando_a if evaluando_a is not None else act["evaluando_a"]
    with DBConn() as conn:
        conn.execute("""
            INSERT INTO estado_alumnos (alumno_id, congelado, evaluando_a, caso_id, session_id)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(alumno_id, caso_id, session_id) DO UPDATE SET
                congelado=excluded.congelado, evaluando_a=excluded.evaluando_a
        """, (alumno_id, int(n_cong), n_eval, caso_id, session_id))


def log_evento(tipo, actor, detalle, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        conn.execute(
            "INSERT INTO eventos_pedagogicos (t, tipo, actor, detalle, caso_id, session_id) VALUES (?, ?, ?, ?, ?, ?)",
            (ahora(), tipo, actor, detalle, caso_id, session_id)
        )


def guardar(alumno_id, sender, canal, msg, espacio="General", tipo_evento="chat", metadatos=None, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    kind = message_kind({'alumno_id': alumno_id, 'canal': canal, 'espacio': espacio, 'tipo_evento': tipo_evento})
    if kind == 'ia':
        espacio, canal = 'IA', ('IA' if sender == 'Alumno' else 'Alumno')
    elif kind == 'docente':
        espacio, canal = 'Docente', 'Canal'
    md_str = json.dumps(metadatos, ensure_ascii=False) if metadatos else None
    with DBConn() as conn:
        cur = conn.execute(
            "INSERT INTO mensajes (alumno_id, remitente, canal, espacio, tipo_evento, mensaje, metadatos, t, caso_id, session_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (alumno_id, sender, canal, espacio, tipo_evento, msg, md_str, ahora(), caso_id, session_id)
        )
        return int(cur.lastrowid)


def borrar_mensaje(msg_id):
    with DBConn() as conn:
        conn.execute("DELETE FROM mensajes WHERE id = ?", (msg_id,))


def get_historial(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()

    with DBConn() as conn:
        rows = conn.execute(
            "SELECT id, remitente, canal, espacio, tipo_evento, mensaje, metadatos, t FROM mensajes WHERE lower(alumno_id)=lower(?) AND caso_id=? AND session_id=? ORDER BY id ASC",
            (alumno_id, caso_id, session_id)
        ).fetchall()

    hist_ia, hist_doc = [], []
    for r in rows:
        item = {"id": r["id"], "from": r["remitente"], "canal": r["canal"], "espacio": r["espacio"], "tipo_evento": r["tipo_evento"], "msg": r["mensaje"], "t": r["t"]}
        kind = message_kind(dict(r))
        if kind == 'ia':
            item['canal'], item['espacio'] = ('IA' if r['remitente']=='Alumno' else 'Alumno'), 'IA'
            # Actor del caso elegido en el selector para ese turno (casos con actores).
            area = (_safe_json_loads(r["metadatos"], {}) or {}).get("area") if r["metadatos"] else None
            if area:
                item['area_interlocutor'] = area
            hist_ia.append(item)
        elif kind in ('docente', 'pares'):
            if kind == 'docente':
                item['canal'], item['espacio'] = 'Canal', 'Docente'
            hist_doc.append(item)
    return hist_ia, hist_doc


def get_ultimo_interlocutor(alumno_id, caso_id, session_id):
    """Actor al que el estudiante le escribió por última vez en esta actividad, o None."""
    with DBConn() as conn:
        row = conn.execute(
            "SELECT metadatos FROM mensajes WHERE lower(alumno_id)=lower(?) AND caso_id=? AND session_id=? "
            "AND tipo_evento='consulta_ia' AND metadatos LIKE ? ORDER BY id DESC LIMIT 1",
            (alumno_id, caso_id, session_id, '%"interlocutor"%')
        ).fetchone()
    return (_safe_json_loads(row["metadatos"], {}) or {}).get("interlocutor") if row else None


# ==============================================================================
# ENTREGAS FINALES
# ==============================================================================
def guardar_entrega_final(alumno_id, contenido, conceptos, evidencia, calidad, session_id=None, caso_id=None, submission_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        cur = conn.execute(
            "INSERT INTO entregas_finales (alumno_id, caso_id, session_id, t, contenido_entrega, conceptos_incorporados, evidencia_proceso, calidad_general, submission_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
            + (' ON CONFLICT(alumno_id,caso_id,session_id,submission_id) DO NOTHING' if submission_id else ''),
            (alumno_id, caso_id, session_id, ahora(), contenido, json.dumps(conceptos or [], ensure_ascii=False), evidencia or "", calidad or "", submission_id)
        )
        if submission_id:
            row = conn.execute('SELECT id,contenido_entrega FROM entregas_finales WHERE alumno_id=? '
                               'AND caso_id=? AND session_id=? AND submission_id=?',
                               (alumno_id,caso_id,session_id,submission_id)).fetchone()
            if row['contenido_entrega'] != contenido:
                raise ValueError('La misma solicitud no puede contener dos entregas distintas.')
            return row['id']
        return cur.lastrowid


def actualizar_analisis_entrega(entrega_id, conceptos, evidencia):
    # Solo actualiza la entrega persistida; un análisis tardío no recrea datos borrados.
    with DBConn() as conn:
        conn.execute('UPDATE entregas_finales SET conceptos_incorporados=?,evidencia_proceso=? WHERE id=?',
                     (json.dumps(conceptos or [],ensure_ascii=False), evidencia or '', entrega_id))


def get_entrega_final(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            "SELECT * FROM entregas_finales WHERE alumno_id=? AND caso_id=? AND session_id=? ORDER BY id DESC LIMIT 1",
            (alumno_id, caso_id, session_id)
        ).fetchone()
        if row:
            d = row_to_dict(row)
            d["conceptos_incorporados"] = _safe_json_loads(d.get("conceptos_incorporados"), [])
            # Etiqueta automática retirada: no sale en ninguna respuesta (la exportación por derecho de acceso lee la tabla aparte).
            d.pop("calidad_general", None)
            return d
    return None


# ==============================================================================
# EVIDENCIAS DE APRENDIZAJE (RECORRIDO EDID)
# ==============================================================================
ETAPAS_EVIDENCIA = {
    "inicial": ("produccion_inicial", "produccion_inicial_t"),
    "reflexion": ("reflexion_metacognitiva", "reflexion_metacognitiva_t"),
    "transferencia": ("comprobacion_posterior", "comprobacion_posterior_t"),
    "fuentes": ("fuentes_contrastadas", "fuentes_contrastadas_t"),
}


def get_evidencias_aprendizaje(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            "SELECT * FROM evidencias_aprendizaje WHERE alumno_id=? AND caso_id=? AND session_id=?",
            (alumno_id, caso_id, session_id)
        ).fetchone()
    return row_to_dict(row) or {
        "alumno_id": alumno_id, "caso_id": caso_id, "session_id": session_id,
        "produccion_inicial": "", "produccion_inicial_t": None,
        "reflexion_metacognitiva": "", "reflexion_metacognitiva_t": None,
        "comprobacion_posterior": "", "comprobacion_posterior_t": None,
        "fuentes_contrastadas": "", "fuentes_contrastadas_t": None,
        "actualizado_en": None,
    }


def guardar_evidencia_aprendizaje(alumno_id, etapa, contenido, caso_id=None, session_id=None):
    if etapa not in ETAPAS_EVIDENCIA:
        raise ValueError("Etapa de evidencia inválida")
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    campo, campo_t = ETAPAS_EVIDENCIA[etapa]
    t = ahora()
    with DBConn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO evidencias_aprendizaje (alumno_id, caso_id, session_id, actualizado_en) VALUES (?, ?, ?, ?)",
            (alumno_id, caso_id, session_id, t)
        )
        conn.execute(
            f"UPDATE evidencias_aprendizaje SET {campo}=?, {campo_t}=?, actualizado_en=? WHERE alumno_id=? AND caso_id=? AND session_id=?",
            (contenido, t, t, alumno_id, caso_id, session_id)
        )
    return get_evidencias_aprendizaje(alumno_id, caso_id=caso_id, session_id=session_id)


def tiene_trabajo_preexistente(alumno_id, caso_id=None, session_id=None):
    """Compatibilidad: no bloquea a quien ya había dialogado o entregado antes del circuito EDID."""
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            # Solo cuenta lo escrito por el estudiante: la bienvenida automática se guarda
            # como mensaje de la IA y eximía a todo alumno nuevo del recorrido EDID.
            "SELECT EXISTS(SELECT 1 FROM mensajes WHERE alumno_id=? AND caso_id=? AND session_id=? "
            "AND lower(trim(coalesce(remitente,'')))='alumno' AND (espacio='IA' OR canal IN ('IA','Alumno'))) "
            "OR EXISTS(SELECT 1 FROM entregas_finales WHERE alumno_id=? AND caso_id=? AND session_id=?) AS existe",
            (alumno_id, caso_id, session_id, alumno_id, caso_id, session_id)
        ).fetchone()
    return bool(row["existe"])


def get_comprobaciones_diferidas(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    config = get_configuracion_pedagogica_sesion(session_id)
    evidencia = get_evidencias_aprendizaje(alumno_id, caso_id=caso_id, session_id=session_id)
    referencia_txt = evidencia.get("comprobacion_posterior_t")
    try:
        referencia = datetime.datetime.fromisoformat(referencia_txt) if referencia_txt else None
    except Exception:
        referencia = None
    with DBConn() as conn:
        rows = conn.execute(
            "SELECT * FROM comprobaciones_diferidas WHERE alumno_id=? AND caso_id=? AND session_id=? ORDER BY dias_objetivo",
            (alumno_id, caso_id, session_id)
        ).fetchall()
    hechas = {int(r["dias_objetivo"]): row_to_dict(r) for r in rows}
    ahora_dt = datetime.datetime.now()
    salida = []
    for dias in config["retencion_dias"]:
        vencimiento = referencia + datetime.timedelta(days=dias) if referencia else None
        completada = dias in hechas
        salida.append({
            "dias": dias,
            "vence_en": vencimiento.isoformat() if vencimiento else None,
            "disponible": bool(vencimiento and ahora_dt >= vencimiento and not completada),
            "completada": completada,
            "contenido": hechas.get(dias, {}).get("contenido", ""),
            "t": hechas.get(dias, {}).get("t"),
        })
    return salida


def guardar_comprobacion_diferida(alumno_id, dias_objetivo, contenido, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    dias_objetivo = int(dias_objetivo)
    checkpoint = next((x for x in get_comprobaciones_diferidas(alumno_id, caso_id, session_id) if x["dias"] == dias_objetivo), None)
    if not checkpoint:
        raise ValueError("Ese plazo no está configurado para la sesión")
    if checkpoint["completada"]:
        raise ValueError("La comprobación ya fue respondida")
    if not checkpoint["disponible"]:
        raise ValueError("La comprobación todavía no está habilitada")
    with DBConn() as conn:
        conn.execute(
            "INSERT INTO comprobaciones_diferidas (alumno_id, caso_id, session_id, dias_objetivo, contenido, t) VALUES (?, ?, ?, ?, ?, ?)",
            (alumno_id, caso_id, session_id, dias_objetivo, contenido, ahora())
        )
    return get_comprobaciones_diferidas(alumno_id, caso_id, session_id)


def get_declaracion_autoria(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            "SELECT * FROM declaraciones_autoria WHERE alumno_id=? AND caso_id=? AND session_id=?",
            (alumno_id, caso_id, session_id)
        ).fetchone()
    return row_to_dict(row)


def guardar_declaracion_autoria(alumno_id, herramientas, usos, decisiones, confirmacion, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    t = ahora()
    with DBConn() as conn:
        conn.execute("""
            INSERT INTO declaraciones_autoria (alumno_id, caso_id, session_id, herramientas, usos, decisiones, confirmacion_autoria, t)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(alumno_id, caso_id, session_id) DO UPDATE SET
                herramientas=excluded.herramientas, usos=excluded.usos, decisiones=excluded.decisiones,
                confirmacion_autoria=excluded.confirmacion_autoria, t=excluded.t
        """, (alumno_id, caso_id, session_id, herramientas, usos, decisiones, int(bool(confirmacion)), t))
    return get_declaracion_autoria(alumno_id, caso_id, session_id)


def get_validacion_docente(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            "SELECT * FROM validaciones_docentes WHERE alumno_id=? AND caso_id=? AND session_id=?",
            (alumno_id, caso_id, session_id)
        ).fetchone()
    return row_to_dict(row)


def guardar_validacion_docente(alumno_id, docente, defensa_oral=False, actividad_presencial=False,
                               produccion_manuscrita=False, preguntas_comprobacion=False,
                               correspondencia="", observaciones="", caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    t = ahora()
    with DBConn() as conn:
        conn.execute("""
            INSERT INTO validaciones_docentes
            (alumno_id, caso_id, session_id, docente, defensa_oral, actividad_presencial, produccion_manuscrita,
             preguntas_comprobacion, correspondencia, observaciones, t, actualizado_en)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(alumno_id, caso_id, session_id) DO UPDATE SET
                docente=excluded.docente, defensa_oral=excluded.defensa_oral,
                actividad_presencial=excluded.actividad_presencial, produccion_manuscrita=excluded.produccion_manuscrita,
                preguntas_comprobacion=excluded.preguntas_comprobacion, correspondencia=excluded.correspondencia,
                observaciones=excluded.observaciones, actualizado_en=excluded.actualizado_en
        """, (alumno_id, caso_id, session_id, docente, int(bool(defensa_oral)), int(bool(actividad_presencial)),
              int(bool(produccion_manuscrita)), int(bool(preguntas_comprobacion)), correspondencia or "",
              observaciones or "", t, t))
    return get_validacion_docente(alumno_id, caso_id, session_id)


# ==============================================================================
# ESTADÍSTICAS Y TABLEROS
# ==============================================================================
def get_alumnos_activos(caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        rows = conn.execute("""
            SELECT DISTINCT alumno_id FROM (
                SELECT alumno_id FROM mensajes WHERE alumno_id IS NOT NULL AND alumno_id NOT IN ('', 'Todos') AND caso_id=? AND session_id=?
                UNION
                SELECT alumno_id FROM entregas_finales WHERE alumno_id IS NOT NULL AND alumno_id NOT IN ('', 'Todos') AND caso_id=? AND session_id=?
                UNION
                SELECT alumno_id FROM evidencias_aprendizaje WHERE alumno_id IS NOT NULL AND alumno_id NOT IN ('', 'Todos') AND caso_id=? AND session_id=?
            ) AS alumnos_union ORDER BY alumno_id ASC
        """, (caso_id, session_id, caso_id, session_id, caso_id, session_id)).fetchall()
    return [r["alumno_id"] for r in rows]


def get_alumnos_activos_con_stats(caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    alumnos = get_alumnos_activos(caso_id, session_id)
    if not alumnos:
        return []

    placeholders = ",".join("?" * len(alumnos))
    base_params = [caso_id, session_id] + alumnos

    with DBConn() as conn:
        # Conteos de mensajes por tipo — una sola query agregada para todos los alumnos
        stats_rows = conn.execute(f"""
            SELECT alumno_id,
                SUM(CASE WHEN ({MESSAGE_KIND_SQL})='ia' THEN 1 ELSE 0 END) AS msg_ia,
                SUM(CASE WHEN ({MESSAGE_KIND_SQL})='docente' THEN 1 ELSE 0 END) AS msg_doc,
                SUM(CASE WHEN ({MESSAGE_KIND_SQL})='pares' THEN 1 ELSE 0 END) AS msg_pares
            FROM mensajes
            WHERE caso_id=? AND session_id=? AND alumno_id IN ({placeholders})
            GROUP BY alumno_id
        """, base_params).fetchall()
        stats = {r["alumno_id"]: dict(r) for r in stats_rows}

        ent_rows = conn.execute(f"""
            SELECT alumno_id, COUNT(*) AS c FROM entregas_finales
            WHERE caso_id=? AND session_id=? AND alumno_id IN ({placeholders})
            GROUP BY alumno_id
        """, base_params).fetchall()
        entregas = {r["alumno_id"]: r["c"] for r in ent_rows}

        # Última evaluación por alumno
        ev_rows = conn.execute(f"""
            SELECT ed.alumno_id, ed.estado, ed.puntaje_total, ed.escala
            FROM evaluaciones_docentes ed
            WHERE ed.caso_id=? AND ed.session_id=? AND ed.alumno_id IN ({placeholders})
              AND ed.id = (
                  SELECT MAX(id) FROM evaluaciones_docentes
                  WHERE alumno_id=ed.alumno_id AND caso_id=ed.caso_id AND session_id=ed.session_id
              )
        """, base_params).fetchall()
        evaluaciones = {r["alumno_id"]: dict(r) for r in ev_rows}

        vis_rows = conn.execute(f"""
            SELECT alumno_id, oculto, motivo FROM alumnos_visibilidad
            WHERE caso_id=? AND session_id=? AND alumno_id IN ({placeholders})
        """, base_params).fetchall()
        visibilidades = {r["alumno_id"]: dict(r) for r in vis_rows}

    resultado = []
    for al in alumnos:
        s = stats.get(al, {"msg_ia": 0, "msg_doc": 0, "msg_pares": 0})
        ent = entregas.get(al, 0)
        ev = evaluaciones.get(al)
        vis = visibilidades.get(al, {"oculto": 0, "motivo": ""})

        eval_estado = ev["estado"] if ev else ""
        puntaje_total = ev["puntaje_total"] if ev else None
        nota_10 = nota_sobre_10(puntaje_total, escala_evaluacion(ev, caso_id)) if ev and not _faltan_puntajes(dict(ev)) else None
        motivo_sugerido = _motivo_sugerido_prueba_v5(al, s["msg_ia"], s["msg_doc"], s["msg_pares"], ent > 0)

        estado_general = "en_proceso"
        if eval_estado == "cerrada":    estado_general = "evaluacion_cerrada"
        elif eval_estado == "borrador": estado_general = "evaluacion_borrador"
        elif ent > 0:                   estado_general = "entregado"

        resultado.append({
            "id": al, "msg_ia": s["msg_ia"] or 0, "msg_doc": s["msg_doc"] or 0, "msg_pares": s["msg_pares"] or 0,
            "entregado": ent > 0, "evaluacion_estado": eval_estado, "puntaje_total": puntaje_total, "nota_10": nota_10,
            "estado_general": estado_general, "oculto": bool(vis["oculto"]), "motivo_oculto": vis["motivo"] or "",
            "sugerido_prueba": bool(motivo_sugerido), "motivo_sugerido": motivo_sugerido,
        })
    return resultado


def get_resumen_sesion_docente_v3(caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        sesion = row_to_dict(conn.execute('SELECT * FROM sesiones_actividad WHERE id=?', (session_id,)).fetchone())
    caso = get_caso(caso_id)

    with DBConn() as conn:
        alumnos = conn.execute(
            "SELECT COUNT(DISTINCT alumno_id) AS c FROM (SELECT alumno_id FROM mensajes WHERE session_id=? AND caso_id=? AND alumno_id IS NOT NULL AND alumno_id NOT IN ('', 'Todos') UNION SELECT alumno_id FROM entregas_finales WHERE session_id=? AND caso_id=? AND alumno_id IS NOT NULL AND alumno_id NOT IN ('', 'Todos')) AS actividad_alumnos",
            (session_id, caso_id, session_id, caso_id)
        ).fetchone()["c"]
        mensajes = conn.execute("SELECT COUNT(*) AS c FROM mensajes WHERE session_id=? AND caso_id=?", (session_id, caso_id)).fetchone()["c"]
        mensajes_ia = conn.execute(f"SELECT COUNT(*) AS c FROM mensajes WHERE session_id=? AND caso_id=? AND ({MESSAGE_KIND_SQL})='ia'", (session_id, caso_id)).fetchone()["c"]
        mensajes_docente = conn.execute(f"SELECT COUNT(*) AS c FROM mensajes WHERE session_id=? AND caso_id=? AND ({MESSAGE_KIND_SQL})='docente'", (session_id, caso_id)).fetchone()["c"]
        mensajes_grupales = conn.execute(f"SELECT COUNT(*) AS c FROM mensajes WHERE session_id=? AND caso_id=? AND ({MESSAGE_KIND_SQL})='grupal'", (session_id, caso_id)).fetchone()["c"]
        coevaluaciones = conn.execute(f"SELECT COUNT(*) AS c FROM mensajes WHERE session_id=? AND caso_id=? AND ({MESSAGE_KIND_SQL})='pares'", (session_id, caso_id)).fetchone()["c"]
        entregas = conn.execute("SELECT COUNT(DISTINCT alumno_id) AS c FROM entregas_finales WHERE session_id=? AND caso_id=?", (session_id, caso_id)).fetchone()["c"]
        eval_borrador = conn.execute("SELECT COUNT(*) AS c FROM evaluaciones_docentes WHERE session_id=? AND caso_id=? AND estado='borrador'", (session_id, caso_id)).fetchone()["c"]
        eval_cerrada = conn.execute("SELECT COUNT(*) AS c FROM evaluaciones_docentes WHERE session_id=? AND caso_id=? AND estado='cerrada'", (session_id, caso_id)).fetchone()["c"]

    return {
        "session_id": session_id, "sesion_titulo": (sesion or {}).get("titulo") or "",
        "caso_id": caso_id, "caso_titulo": (caso or {}).get("titulo") or "",
        "alumnos": alumnos or 0, "mensajes": mensajes or 0, "mensajes_ia": mensajes_ia or 0,
        "mensajes_docente": mensajes_docente or 0, "mensajes_grupales": mensajes_grupales or 0,
        "coevaluaciones": coevaluaciones or 0, "entregas": entregas or 0,
        "pendientes_entrega": max((alumnos or 0) - (entregas or 0), 0),
        "evaluaciones_borrador": eval_borrador or 0, "evaluaciones_cerradas": eval_cerrada or 0,
        "pendientes_evaluacion": max((entregas or 0) - ((eval_borrador or 0) + (eval_cerrada or 0)), 0),
    }


def get_resumen_alumno_v3(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    entrega = get_entrega_final(alumno_id, caso_id=caso_id, session_id=session_id)
    evidencias = get_evidencias_aprendizaje(alumno_id, caso_id=caso_id, session_id=session_id)

    with DBConn() as conn:
        mensajes_ia = conn.execute(f"SELECT COUNT(*) AS c FROM mensajes WHERE alumno_id=? AND session_id=? AND caso_id=? AND ({MESSAGE_KIND_SQL})='ia'", (alumno_id, session_id, caso_id)).fetchone()["c"]
        mensajes_docente = conn.execute(f"SELECT COUNT(*) AS c FROM mensajes WHERE alumno_id=? AND session_id=? AND caso_id=? AND ({MESSAGE_KIND_SQL})='docente'", (alumno_id, session_id, caso_id)).fetchone()["c"]
        coeval_recibidas = conn.execute("SELECT COUNT(DISTINCT remitente) AS c FROM mensajes WHERE alumno_id=? AND session_id=? AND caso_id=? AND tipo_evento='coevaluacion'", (alumno_id, session_id, caso_id)).fetchone()["c"]
        coeval_enviadas = conn.execute("SELECT CASE WHEN EXISTS(SELECT 1 FROM mensajes WHERE alumno_id=? AND session_id=? AND caso_id=? AND tipo_evento='coevaluacion_enviada') THEN 1 ELSE 0 END AS c", (alumno_id, session_id, caso_id)).fetchone()["c"]
        ev = conn.execute("SELECT estado, puntaje_total, devolucion, escala FROM evaluaciones_docentes WHERE alumno_id=? AND session_id=? AND caso_id=? ORDER BY id DESC LIMIT 1", (alumno_id, session_id, caso_id)).fetchone()
    ev = dict(ev) if ev else None
    escala = escala_evaluacion(ev, caso_id)

    return {
        "alumno_id": alumno_id, "session_id": session_id, "caso_id": caso_id,
        "mensajes_ia": mensajes_ia or 0, "mensajes_docente": mensajes_docente or 0,
        "coevaluaciones_recibidas": coeval_recibidas or 0, "coevaluaciones_enviadas": coeval_enviadas or 0,
        "entrega": bool(entrega), "estado_entrega": "entregado" if entrega else "pendiente",
        "produccion_inicial": bool(evidencias.get("produccion_inicial")),
        "reflexion_metacognitiva": bool(evidencias.get("reflexion_metacognitiva")),
        "comprobacion_posterior": bool(evidencias.get("comprobacion_posterior")),
        "evaluacion_estado": ev["estado"] if ev else "", "puntaje_total": ev["puntaje_total"] if ev else None,
        "puntaje_max": escala, "nota_10": nota_sobre_10(ev["puntaje_total"], escala) if ev and not _faltan_puntajes(dict(ev)) else None,
        "devolucion_docente": ev["devolucion"] if ev else "",
    }


def get_coevaluaciones_enviadas(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        rows = conn.execute(
            "SELECT id, alumno_id, remitente, canal, espacio, tipo_evento, mensaje, metadatos, t FROM mensajes WHERE alumno_id=? AND caso_id=? AND session_id=? AND tipo_evento='coevaluacion_enviada' ORDER BY id DESC",
            (alumno_id, caso_id, session_id)
        ).fetchall()
        if not rows:
            etiqueta = f"🧑‍🎓 Eval de {alumno_id}"
            rows = conn.execute(
                "SELECT id, alumno_id, remitente, canal, espacio, tipo_evento, mensaje, metadatos, t FROM mensajes WHERE remitente=? AND caso_id=? AND session_id=? AND tipo_evento='coevaluacion' ORDER BY id DESC",
                (etiqueta, caso_id, session_id)
            ).fetchall()
    salida = []
    for r in rows:
        md = _safe_json_loads(r["metadatos"], {})
        item = {"id": r["id"], "evaluado": md.get("evaluado") or r["alumno_id"], "mensaje": r["mensaje"], "t": r["t"], "tipo_evento": r["tipo_evento"]}
        ev = get_evaluacion_coevaluacion_docente(alumno_id, caso_id=caso_id, session_id=session_id)
        if ev and ev.get("estado") == "cerrada":
            item["correccion_docente"] = {
                "puntaje_total": ev.get("puntaje_total"),
                "nota_10": nota_sobre_10(ev.get("puntaje_total"), PUNTAJE_MAX_COEVALUACION),
                "devolucion": ev.get("devolucion") or "",
                "actualizado_en": ev.get("actualizado_en") or ev.get("t") or "",
            }
        salida.append(item)
    return salida


def get_coevaluaciones_recibidas(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        rows = conn.execute(
            "SELECT id, alumno_id, remitente, canal, espacio, tipo_evento, mensaje, metadatos, t "
            "FROM mensajes WHERE alumno_id=? AND caso_id=? AND session_id=? "
            "AND tipo_evento='coevaluacion' ORDER BY id DESC",
            (alumno_id, caso_id, session_id)
        ).fetchall()
    salida = []
    vistos = set()
    for r in rows:
        md = _safe_json_loads(r["metadatos"], {})
        revisor_real = md.get("revisor") or (r["remitente"] or "").replace("Eval de ", "").strip() or f"mensaje-{r['id']}"
        if revisor_real in vistos:
            continue
        vistos.add(revisor_real)
        salida.append({
            "id": r["id"],
            "revisor": "Compañero/a",
            "mensaje": r["mensaje"],
            "t": r["t"],
            "tipo_evento": r["tipo_evento"],
        })
    return salida


def get_evaluacion_coevaluacion_docente(revisor_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            "SELECT * FROM evaluaciones_coevaluacion WHERE revisor_id=? AND caso_id=? AND session_id=? ORDER BY id DESC LIMIT 1",
            (revisor_id, caso_id, session_id)
        ).fetchone()
    d = row_to_dict(row)
    if d:
        d["nota_10"] = nota_sobre_10(d.get("puntaje_total"), PUNTAJE_MAX_COEVALUACION)
    return d


def guardar_evaluacion_coevaluacion_docente(
    revisor_id, evaluado_id=None, caso_id=None, session_id=None, mensaje_id=None,
    docente=None, pertinencia=0, fundamentacion=0, tono=0, mejora=0,
    devolucion="", observaciones="", estado="borrador"
):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    t = ahora()
    vals = [int(pertinencia or 0), int(fundamentacion or 0), int(tono or 0), int(mejora or 0)]
    vals = [max(0, min(5, v)) for v in vals]
    total = sum(vals)
    with DBConn() as conn:
        existente = conn.execute(
            "SELECT id FROM evaluaciones_coevaluacion WHERE revisor_id=? AND caso_id=? AND session_id=?",
            (revisor_id, caso_id, session_id)
        ).fetchone()
        if existente:
            conn.execute(
                """
                UPDATE evaluaciones_coevaluacion
                SET evaluado_id=?, mensaje_id=?, docente=?, actualizado_en=?,
                    pertinencia=?, fundamentacion=?, tono=?, mejora=?, puntaje_total=?,
                    devolucion=?, observaciones=?, estado=?
                WHERE id=?
                """,
                (evaluado_id, mensaje_id, docente, t, vals[0], vals[1], vals[2], vals[3], total,
                 devolucion, observaciones, estado, existente["id"])
            )
            return existente["id"]
        cur = conn.execute(
            """
            INSERT INTO evaluaciones_coevaluacion
            (revisor_id, evaluado_id, caso_id, session_id, mensaje_id, docente, t, actualizado_en,
             pertinencia, fundamentacion, tono, mejora, puntaje_total, devolucion, observaciones, estado)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (revisor_id, evaluado_id, caso_id, session_id, mensaje_id, docente, t, t,
             vals[0], vals[1], vals[2], vals[3], total, devolucion, observaciones, estado)
        )
        return cur.lastrowid


# ==============================================================================
# EVALUACIÓN DOCENTE FINAL
# ==============================================================================
def _faltan_puntajes(ev):
    """True si un borrador tiene criterios sin puntuar: su suma todavía no es una nota."""
    try:
        return bool(json.loads((ev or {}).get("criterios_rubrica") or "").get("sin_puntuar"))
    except Exception:
        return False


def get_evaluacion_docente(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            "SELECT * FROM evaluaciones_docentes WHERE alumno_id=? AND caso_id=? AND session_id=? ORDER BY id DESC LIMIT 1",
            (alumno_id, caso_id, session_id)
        ).fetchone()
    d = row_to_dict(row)
    if d:
        # puntaje_max: escala efectiva de esta evaluación; nota_10: lo que se muestra.
        d["puntaje_max"] = escala_evaluacion(d, caso_id)
        d["nota_10"] = None if _faltan_puntajes(d) else nota_sobre_10(d.get("puntaje_total"), d["puntaje_max"])
    return d


def guardar_evaluacion_docente(alumno_id, docente="", comprension_problema=0, decision_justificada=0, uso_datos=0, riesgos_ia=0, dimension_humana=0, uso_critico_ia=0, claridad=0, devolucion="", observaciones="", sugerencia_ia="", estado="borrador", caso_id=None, session_id=None, criterios_rubrica=None, sin_puntuar=None):
    if sin_puntuar and estado == "cerrada":
        raise ValueError("Faltan puntajes: no se puede cerrar la evaluación.")
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()

    existente = get_evaluacion_docente(alumno_id, caso_id, session_id)
    # Las evaluaciones anteriores conservan su escala; toda evaluación nueva es sobre 10.
    maximo = escala_evaluacion(existente, caso_id)
    modo = modo_evaluacion(existente, maximo)

    def _puntaje(v):
        if isinstance(v, bool) or str(v) != str(int(v)):
            raise ValueError('Los criterios deben ser números enteros')
        return int(v)

    valores = {
        "comprension_problema": _puntaje(comprension_problema),
        "decision_justificada": _puntaje(decision_justificada),
        "uso_datos": _puntaje(uso_datos),
        "riesgos_ia": _puntaje(riesgos_ia),
        "dimension_humana": _puntaje(dimension_humana),
        "uso_critico_ia": _puntaje(uso_critico_ia),
        "claridad": _puntaje(claridad),
    }
    rubrica_json = None
    if criterios_rubrica is not None:
        if not isinstance(criterios_rubrica, dict):
            raise ValueError("criterios_rubrica debe ser un objeto {criterio: puntaje}")
        criterios = criterios_desde_rubrica((get_caso(caso_id) or {}).get("rubrica"))
        valores_rubrica = {str(k): _puntaje(v) for k, v in criterios_rubrica.items()}
        total = calcular_puntaje_rubrica(valores_rubrica, criterios, maximo)
        valores = {k: 0 for k in valores}
        rubrica_json = json.dumps({"maximo_criterio": nivel_maximo_rubrica(criterios), "criterios": [
            dict({"id": c["id"], "nombre": c["nombre"], "valor": valores_rubrica[c["id"]]},
                 **({"peso": c["peso"]} if c.get("peso") else {})) for c in criterios]}, ensure_ascii=False)
    else:
        total = calcular_puntaje(valores, maximo, modo)
    if sin_puntuar:
        datos = json.loads(rubrica_json) if rubrica_json else {}
        datos["sin_puntuar"] = [str(c) for c in sin_puntuar]
        rubrica_json = json.dumps(datos, ensure_ascii=False)
    fecha = ahora()
    existente = get_evaluacion_docente(alumno_id, caso_id, session_id)

    with DBConn() as conn:
        if existente:
            conn.execute("""
                UPDATE evaluaciones_docentes SET docente=?, actualizado_en=?,
                    comprension_problema=?, decision_justificada=?, uso_datos=?, riesgos_ia=?,
                    dimension_humana=?, uso_critico_ia=?, claridad=?, puntaje_total=?,
                    devolucion=?, observaciones=?, sugerencia_ia=?, estado=?, criterios_rubrica=?
                WHERE id=?
            """, (docente, fecha, valores["comprension_problema"], valores["decision_justificada"],
                  valores["uso_datos"], valores["riesgos_ia"], valores["dimension_humana"],
                  valores["uso_critico_ia"], valores["claridad"], total,
                  devolucion or "", observaciones or "", sugerencia_ia or "", estado or "borrador", rubrica_json,
                  existente["id"]))
            return existente["id"]

        cur = conn.execute("""
            INSERT INTO evaluaciones_docentes (alumno_id, caso_id, session_id, docente, t, actualizado_en,
                comprension_problema, decision_justificada, uso_datos, riesgos_ia, dimension_humana,
                uso_critico_ia, claridad, puntaje_total, devolucion, observaciones, sugerencia_ia, estado, criterios_rubrica, escala)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (alumno_id, caso_id, session_id, docente, fecha, fecha,
              valores["comprension_problema"], valores["decision_justificada"], valores["uso_datos"],
              valores["riesgos_ia"], valores["dimension_humana"], valores["uso_critico_ia"],
              valores["claridad"], total, devolucion or "", observaciones or "", sugerencia_ia or "",
              estado or "borrador", rubrica_json, maximo))
        return int(cur.lastrowid)


# ==============================================================================
# VISIBILIDAD V5
# ==============================================================================
def _motivo_sugerido_prueba_v5(alumno_id, msg_ia=0, msg_doc=0, msg_pares=0, entregado=False):
    bajo = (alumno_id or "").strip().lower()
    if not bajo: return "sin_nombre"
    if bajo.isdigit(): return "solo_numeros"
    if (int(msg_ia or 0) + int(msg_doc or 0) + int(msg_pares or 0)) == 0 and entregado: return "entrega_sin_interaccion"
    vocales = sum(1 for c in bajo if c in "aeiouáéíóú")
    letras = sum(1 for c in bajo if c.isalpha())
    if letras >= 5 and vocales == 0: return "nombre_poco_claro"
    if bajo in ("test", "prueba", "asdf", "qwerty", "ewrwer", "ghgrttrgt"): return "nombre_de_prueba"
    return ""


def get_visibilidad_alumno_v5(alumno_id, caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        row = conn.execute(
            "SELECT oculto, motivo, actualizado_en FROM alumnos_visibilidad WHERE alumno_id=? AND caso_id=? AND session_id=? ORDER BY id DESC LIMIT 1",
            (alumno_id, caso_id, session_id)
        ).fetchone()
    return {"oculto": bool(row["oculto"]), "motivo": row["motivo"] or "", "actualizado_en": row["actualizado_en"] or ""} if row else {"oculto": False, "motivo": "", "actualizado_en": ""}


def set_visibilidad_alumno_v5(alumno_id, oculto=False, motivo="", caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        conn.execute(
            "INSERT INTO alumnos_visibilidad (alumno_id, caso_id, session_id, oculto, motivo, actualizado_en) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(alumno_id, caso_id, session_id) DO UPDATE SET oculto=excluded.oculto, motivo=excluded.motivo, actualizado_en=excluded.actualizado_en",
            (alumno_id, caso_id, session_id, int(bool(oculto)), motivo or "", ahora())
        )
    return get_visibilidad_alumno_v5(alumno_id, caso_id, session_id)


def get_resumen_limpieza_visual_v5(caso_id=None, session_id=None):
    alumnos = get_alumnos_activos_con_stats(caso_id, session_id)
    visibles = [a for a in alumnos if not a.get("oculto")]
    ocultos = [a for a in alumnos if a.get("oculto")]
    sugeridos = [a for a in alumnos if a.get("sugerido_prueba") and not a.get("oculto")]
    return {"total": len(alumnos), "visibles": len(visibles), "ocultos": len(ocultos), "sugeridos": len(sugeridos), "alumnos": alumnos}


# ==============================================================================
# SUGERENCIAS EVALUACIÓN IA
# ==============================================================================
def guardar_sugerencia_evaluacion_ia_v8(alumno_id, payload, docente="", caso_id=None, session_id=None):
    caso_id = caso_id or get_caso_activo_id()
    session_id = session_id or get_sesion_activa_id()
    with DBConn() as conn:
        cur = conn.execute(
            "INSERT INTO sugerencias_evaluacion_ia (alumno_id, caso_id, session_id, docente, t, payload_json, decision) VALUES (?, ?, ?, ?, ?, ?, 'pendiente')",
            (alumno_id, caso_id, session_id, docente or "", ahora(), json.dumps(payload or {}, ensure_ascii=False))
        )
        return int(cur.lastrowid)


def get_sugerencia_evaluacion_ia_v8(sugerencia_id):
    with DBConn() as conn:
        row = conn.execute("SELECT * FROM sugerencias_evaluacion_ia WHERE id = ?", (sugerencia_id,)).fetchone()
    if not row:
        return None
    d = row_to_dict(row)
    d["payload"] = _safe_json_loads(d.get("payload_json"), {})
    return d


def get_propuestas_puntaje(alumno_id, caso_id, session_id):
    """Propuestas de puntaje ya pedidas para este estudiante, de la más vieja a la más nueva."""
    with DBConn() as conn:
        filas = conn.execute(
            "SELECT payload_json FROM sugerencias_evaluacion_ia WHERE alumno_id=? AND caso_id=? AND session_id=? ORDER BY id",
            (alumno_id, caso_id, session_id)).fetchall()
    datos = [_safe_json_loads(f["payload_json"], {}) for f in filas]
    return [d for d in datos if str(d.get("formato") or "").startswith("puntajes_")]


def comparar_puntajes_propuestos(alumno_id, caso_id, session_id, puestos, estado):
    """Anota, en la última propuesta de puntajes de la IA, qué puso el docente en cada criterio propuesto.

    Sirve para saber con datos cuánto se aparta el docente de lo sugerido. Devuelve la comparación o None.
    """
    with DBConn() as conn:
        filas = conn.execute(
            "SELECT id, payload_json FROM sugerencias_evaluacion_ia WHERE alumno_id=? AND caso_id=? AND session_id=? ORDER BY id DESC LIMIT 30",
            (alumno_id, caso_id, session_id)).fetchall()
        for fila in filas:
            datos = _safe_json_loads(fila["payload_json"], {})
            if datos.get("formato") == "puntajes_v2":
                lecturas = datos.get("lecturas") or []
                propuestos = {cid for l in lecturas for cid in l.get("propuestas") or {}}
                criterios = {cid: {"propuesto": {l["clave"]: (l["propuestas"].get(cid) or {}).get("puntaje") for l in lecturas},
                                   "antes": (datos.get("antes") or {}).get(cid), "docente": puestos[cid]}
                             for cid in propuestos if cid in puestos}
            elif datos.get("formato") == "puntajes_v1":
                criterios = {cid: {"propuesto": p.get("puntaje"), "docente": puestos[cid]}
                             for cid, p in (datos.get("propuestas") or {}).items() if cid in puestos}
            else:
                continue
            datos["comparacion"] = {"estado": estado, "t": ahora(), "criterios": criterios}
            conn.execute("UPDATE sugerencias_evaluacion_ia SET payload_json=? WHERE id=?", (json.dumps(datos, ensure_ascii=False), fila["id"]))
            return datos["comparacion"]
    return None


# Las sugerencias señalan evidencias; el docente solo las marca como revisadas o las descarta.
# Los registros anteriores conservan sus decisiones históricas (aprobada, rechazada, aplicada).
DECISIONES_SUGERENCIA_EVAL = ("revisada", "descartada")


def resolver_sugerencia_evaluacion_ia_v8(sugerencia_id, decision, observacion_docente=""):
    decision = decision.strip().lower() if decision else "pendiente"
    if decision not in DECISIONES_SUGERENCIA_EVAL:
        decision = "pendiente"
    with DBConn() as conn:
        conn.execute(
            "UPDATE sugerencias_evaluacion_ia SET decision=?, observacion_docente=?, resuelta_en=? WHERE id=?",
            (decision, observacion_docente or "", ahora(), sugerencia_id)
        )
    return get_sugerencia_evaluacion_ia_v8(sugerencia_id)
