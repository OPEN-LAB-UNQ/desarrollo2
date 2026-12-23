"""Canal de contacto institucional desde la presentación pública.

Guarda la consulta en la base (para poder contarla y responderla) y avisa por correo
al buzón configurado en CONTACTO_DESTINO. No envía nada al remitente: solo registra.
"""
import logging
import os
import re
import secrets
from datetime import datetime
from email.message import EmailMessage

from flask import redirect, render_template, request, session, url_for

import email_access

logger = logging.getLogger(__name__)

MAXIMOS = {"nombre": 120, "institucion": 160, "correo": 200, "mensaje": 2000}
MINIMO_MENSAJE = 10
CORREO_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DESTINO_POR_DEFECTO = ""


def ensure_schema(db):
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS contactos_institucionales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                creado_en TEXT NOT NULL,
                nombre TEXT NOT NULL,
                institucion TEXT NOT NULL,
                correo TEXT NOT NULL,
                mensaje TEXT NOT NULL,
                origen TEXT NOT NULL DEFAULT 'presentacion',
                estado TEXT NOT NULL DEFAULT 'nuevo',
                notificado INTEGER NOT NULL DEFAULT 0)"""
        )


def validar(form):
    """Devuelve (datos, error). Los datos vienen recortados y acotados en longitud."""
    datos = {campo: " ".join(str(form.get(campo, "")).split())[: MAXIMOS[campo]] for campo in MAXIMOS}
    datos["mensaje"] = str(form.get("mensaje", "")).strip()[: MAXIMOS["mensaje"]]
    datos["correo"] = datos["correo"].lower()
    if not datos["nombre"] or not datos["institucion"]:
        return datos, "Completá tu nombre y la institución."
    if not CORREO_RE.match(datos["correo"]):
        return datos, "Revisá el correo: necesitamos una dirección válida para responderte."
    if len(datos["mensaje"]) < MINIMO_MENSAJE:
        return datos, "Contanos brevemente qué te interesa (al menos unas palabras)."
    return datos, None


def registrar(db, datos, origen="presentacion"):
    creado_en = datetime.now().isoformat(timespec="seconds")
    with db() as c:
        c.execute(
            "INSERT INTO contactos_institucionales (creado_en, nombre, institucion, correo, mensaje, origen) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (creado_en, datos["nombre"], datos["institucion"], datos["correo"], datos["mensaje"], origen),
        )
        fila = c.execute(
            "SELECT id FROM contactos_institucionales WHERE creado_en=? AND correo=? ORDER BY id DESC LIMIT 1",
            (creado_en, datos["correo"]),
        ).fetchone()
    return int(fila["id"]) if fila else None


def destino():
    return os.getenv("CONTACTO_DESTINO", DESTINO_POR_DEFECTO)


def notificar(datos, contacto_id):
    """Aviso al buzón del equipo. Reply-To apunta a quien consultó; el remitente es el configurado."""
    msg = EmailMessage()
    msg["Subject"] = f"Consulta institucional #{contacto_id} · {datos['institucion']}"
    msg["From"] = email_access.mail_settings()[4]
    msg["To"] = destino()
    msg["Reply-To"] = datos["correo"]
    msg.set_content(
        "Nueva consulta desde la presentación de Desarrollo2.\n\n"
        f"Nombre: {datos['nombre']}\n"
        f"Institución: {datos['institucion']}\n"
        f"Correo: {datos['correo']}\n\n"
        f"Mensaje:\n{datos['mensaje']}\n\n"
        "Para responder, usá 'Responder' (el Reply-To ya apunta a la persona).\n"
        "Listado completo: /docente/contactos (solo administradores)."
    )
    client = email_access.smtp_connection()
    try:
        client.send_message(msg)
    finally:
        client.quit()


def marcar_notificado(db, contacto_id):
    with db() as c:
        c.execute("UPDATE contactos_institucionales SET notificado=1 WHERE id=?", (contacto_id,))


def listar(db, limite=500):
    with db() as c:
        filas = c.execute(
            "SELECT id, creado_en, nombre, institucion, correo, mensaje, origen, estado, notificado "
            "FROM contactos_institucionales ORDER BY id DESC LIMIT ?",
            (limite,),
        ).fetchall()
    return [dict(f) for f in filas]


def register(app, db, limiter, exigir_administrador, render_presentacion):
    """Rutas: POST /presentacion/contacto (público) y GET /docente/contactos (administradores)."""

    @app.context_processor
    def contacto_context():
        if request.endpoint in ("presentacion", "contacto_enviar") and "contacto_csrf" not in session:
            session["contacto_csrf"] = secrets.token_urlsafe(32)
        return {"contacto_csrf": session.get("contacto_csrf", "")}

    @app.route("/presentacion/contacto", methods=["POST"])
    @limiter.limit("5 per hour")
    @limiter.limit("40 per day")
    def contacto_enviar():
        if request.form.get("sitio_web"):
            # Campo trampa para bots: se responde como si estuviera bien, sin guardar.
            return redirect(url_for("presentacion", contacto="ok") + "#contacto")
        token = session.get("contacto_csrf", "")
        if not token or not secrets.compare_digest(token, request.form.get("csrf", "")):
            return render_presentacion(contacto_error="La página estuvo abierta mucho tiempo. Recargala y volvé a enviar.",
                                       contacto_valores=dict(request.form)), 400
        datos, error = validar(request.form)
        if error:
            return render_presentacion(contacto_error=error, contacto_valores=datos), 400
        contacto_id = registrar(db, datos)
        try:
            if destino():
                notificar(datos, contacto_id)
                marcar_notificado(db, contacto_id)
        except Exception:
            # La consulta ya quedó guardada; el aviso se puede reintentar desde el listado.
            logger.exception("No se pudo enviar el aviso de la consulta institucional %s", contacto_id)
        return redirect(url_for("presentacion", contacto="ok") + "#contacto")

    @app.route("/docente/contactos")
    def contactos_listado():
        exigir_administrador()
        return render_template("contactos.html", filas=listar(db), destino=destino())
