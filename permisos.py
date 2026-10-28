"""Permisos entre docentes y actividades.

Regla central: `docente_puede(conn, account_id, session_id, accion)`.
- responsable: ver, editar y administrar la actividad (incluye gestionar codocentes y vaciarla).
- codocente: ver y editar; no administra.
- administrador (tabla auth_administradores): todo, sobre todas las actividades.
La identidad sale siempre de `account_auth.current_account()` (id de cuenta), nunca de un
nombre escrito ni de los campos "docente"/"teacher" de los registros.
Migración aditiva e idempotente, compatible con SQLite y PostgreSQL.
"""
from datetime import datetime, timezone

PERMISOS = ("responsable", "codocente")
ACCIONES = ("ver", "editar", "administrar")
_PERMITE = {
    "responsable": {"ver", "editar", "administrar"},
    "codocente": {"ver", "editar"},
}


def ahora():
    return datetime.now(timezone.utc).isoformat()


def ensure_schema(db):
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS docentes_actividades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            docente_id INTEGER NOT NULL REFERENCES auth_accounts(id),
            session_id INTEGER NOT NULL REFERENCES sesiones_actividad(id),
            permiso TEXT NOT NULL,
            asignado_en TEXT NOT NULL,
            asignado_por TEXT NOT NULL DEFAULT '',
            UNIQUE (docente_id, session_id))''')
        c.execute('CREATE INDEX IF NOT EXISTS docentes_actividades_session ON docentes_actividades(session_id)')
        c.execute('''CREATE TABLE IF NOT EXISTS auth_administradores (
            account_id INTEGER PRIMARY KEY REFERENCES auth_accounts(id),
            creado_en TEXT NOT NULL,
            creado_por TEXT NOT NULL DEFAULT '')''')


def es_administrador(c, account_id):
    if not account_id:
        return False
    return c.execute("SELECT 1 FROM auth_administradores WHERE account_id=?", (int(account_id),)).fetchone() is not None


def permiso_en(c, account_id, session_id):
    """'responsable', 'codocente' o None."""
    if not account_id or not session_id:
        return None
    row = c.execute("SELECT permiso FROM docentes_actividades WHERE docente_id=? AND session_id=?",
                    (int(account_id), int(session_id))).fetchone()
    return row["permiso"] if row else None


def docente_puede(c, account_id, session_id, accion):
    if accion not in ACCIONES:
        raise ValueError("Acción desconocida: " + str(accion))
    if not account_id or not session_id:
        return False
    if not c.execute("SELECT 1 FROM sesiones_actividad WHERE id=?", (int(session_id),)).fetchone():
        return False
    if es_administrador(c, account_id):
        return True
    return accion in _PERMITE.get(permiso_en(c, account_id, session_id) or "", set())


def actividades_de(c, account_id):
    """Ids de actividades con permiso; None significa todas (administrador)."""
    if not account_id:
        return []
    if es_administrador(c, account_id):
        return None
    return [int(r["session_id"]) for r in c.execute(
        "SELECT session_id FROM docentes_actividades WHERE docente_id=? ORDER BY session_id", (int(account_id),)).fetchall()]


def filtro_actividades(c, account_id, columna="session_id"):
    """(fragmento SQL, parámetros) para filtrar listados en la consulta, no en la plantilla."""
    ids = actividades_de(c, account_id)
    if ids is None:
        return "1=1", ()
    if not ids:
        return "1=0", ()
    return columna + " IN (" + ",".join("?" * len(ids)) + ")", tuple(ids)


def asignar(c, docente_id, session_id, permiso, asignado_por=""):
    if permiso not in PERMISOS:
        raise ValueError("Permiso inválido: " + str(permiso))
    if not c.execute("SELECT 1 FROM sesiones_actividad WHERE id=?", (int(session_id),)).fetchone():
        raise ValueError("Actividad inexistente")
    cuenta = c.execute("SELECT role, enabled FROM auth_accounts WHERE id=?", (int(docente_id),)).fetchone()
    if not cuenta or cuenta["role"] != "docente":
        raise ValueError("La cuenta no es docente")
    c.execute('''INSERT INTO docentes_actividades (docente_id, session_id, permiso, asignado_en, asignado_por)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (docente_id, session_id) DO UPDATE SET permiso=excluded.permiso,
            asignado_en=excluded.asignado_en, asignado_por=excluded.asignado_por''',
              (int(docente_id), int(session_id), permiso, ahora(), asignado_por or ""))


def quitar(c, docente_id, session_id):
    c.execute("DELETE FROM docentes_actividades WHERE docente_id=? AND session_id=?", (int(docente_id), int(session_id)))


def docentes_de(c, session_id):
    return [dict(r) for r in c.execute('''SELECT d.docente_id, a.email, d.permiso, d.asignado_en
        FROM docentes_actividades d JOIN auth_accounts a ON a.id=d.docente_id
        WHERE d.session_id=? ORDER BY d.permiso, a.email''', (int(session_id),)).fetchall()]


def alta_administrador(c, account_id, creado_por=""):
    cuenta = c.execute("SELECT role FROM auth_accounts WHERE id=?", (int(account_id),)).fetchone()
    if not cuenta or cuenta["role"] != "docente":
        raise ValueError("La cuenta no es docente")
    c.execute('''INSERT INTO auth_administradores (account_id, creado_en, creado_por) VALUES (?, ?, ?)
        ON CONFLICT (account_id) DO NOTHING''', (int(account_id), ahora(), creado_por or ""))


def cuenta_docente_por_correo(c, correo):
    import account_auth
    email = account_auth.normalize_email(correo)
    if not email:
        return None
    row = c.execute("SELECT id, email, enabled FROM auth_accounts WHERE email=? AND role='docente'", (email,)).fetchone()
    return dict(row) if row else None


def actividades_sin_asignacion(c):
    return [dict(r) for r in c.execute('''SELECT s.id, s.titulo, s.caso_id FROM sesiones_actividad s
        WHERE NOT EXISTS (SELECT 1 FROM docentes_actividades d WHERE d.session_id=s.id) ORDER BY s.id''').fetchall()]
