"""Trabajo sin conexión (prototipo, sin IA).

El docente descarga la actividad como una sola página HTML. Quien estudia la abre sin internet, escribe y descarga
un archivo con su trabajo. El docente lo importa y queda en el recorrido de siempre, con un evento que dice que
se trabajó sin conexión.

Apagado salvo SIN_CONEXION=1. El sello del archivo prueba que corresponde a esta actividad de esta instalación;
NO prueba que el texto no se haya editado: se escribe en un equipo que no controlamos.
"""
import hashlib
import hmac
import json
import os
import uuid

from flask import Response, jsonify, render_template_string, request

import datos_sensibles

FORMATO = "desarrollo2-sin-conexion"
MAXIMO = 200_000
MINIMO = 40  # punto de partida y reflexión: son opcionales, pero si se escriben llevan este mínimo
ETAPAS = (("inicial", "produccion_inicial", "punto de partida"), ("entrega", None, "entrega"),
          ("reflexion", "reflexion_metacognitiva", "reflexión"))


def activo():
    return os.getenv("SIN_CONEXION", "").strip() == "1"


def sello(secreto, session_id, caso_id):
    return hmac.new(str(secreto).encode(), f"sinconexion:{int(session_id)}:{int(caso_id)}".encode(), hashlib.sha256).hexdigest()


PAGINA = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Actividad sin conexión · Desarrollo2</title>
<style>
body{font:17px/1.55 system-ui,sans-serif;color:#0f172a;background:#f8fafc;margin:0;padding:1rem}
main{max-width:46rem;margin:auto}h1{font-size:1.4rem}h2{font-size:1.1rem;margin-top:1.6rem}
.caja{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:1rem;white-space:pre-wrap}
label{display:block;font-weight:600;margin-top:1.4rem}
input,textarea{box-sizing:border-box;width:100%;font:inherit;border:1px solid #77859b;border-radius:8px;padding:.6rem;background:#fff}
button{font:inherit;font-weight:600;background:#1d4ed8;color:#fff;border:0;border-radius:8px;padding:.8rem 1.2rem;margin-top:1.4rem}
:focus-visible{outline:3px solid #1d4ed8;outline-offset:2px}
</style></head><body><main>
<p>Trabajo sin conexión. En este modo no hay conversación con la IA ni con tu docente.</p>
<h1 id="titulo"></h1>
<h2>Caso</h2><div class="caja" id="descripcion"></div>
<h2>Consigna</h2><div class="caja" id="consigna"></div>
<h2 id="h-rubrica">Criterios</h2><div class="caja" id="rubrica"></div>
<section id="aviso" class="caja" style="white-space:normal" aria-labelledby="h-aviso" hidden>
<h2 id="h-aviso" tabindex="-1" style="margin-top:0">Hay un borrador anterior en este equipo</h2>
<p>No se muestra hasta que elijas. Recuperalo solo si es tuyo. Si comenzás sin recuperarlo, el borrador anterior se borra de este equipo.</p>
<button type="button" id="recuperar">Recuperar mi borrador</button>
<button type="button" id="descartar">Comenzar sin recuperar el borrador anterior</button>
</section>
<div id="formulario">
<p>El borrador queda guardado en este navegador, con tu correo y tus textos, hasta que lo borres.</p>
<label><input id="compartido" type="checkbox" style="width:auto"> Estoy en un equipo compartido: no guardar borrador</label>
<label for="correo">Tu correo de la clase</label><input id="correo" type="email" autocomplete="off">
<label for="inicial">Tu punto de partida: qué pensás antes de resolverlo (opcional; si lo escribís, mínimo __MINIMO__ caracteres)</label><textarea id="inicial" rows="5" autocomplete="off"></textarea>
<label for="entrega">Tu entrega</label><textarea id="entrega" rows="12" autocomplete="off"></textarea>
<label for="reflexion">Cómo cambió tu razonamiento (opcional; si lo escribís, mínimo __MINIMO__ caracteres)</label><textarea id="reflexion" rows="5" autocomplete="off"></textarea>
<p>No escribas datos sensibles (salud, documentos, tarjetas, contraseñas).</p>
<button type="button" id="bajar">Descargar mi trabajo</button>
<button type="button" id="borrar">Borrar el borrador de este equipo</button>
</div>
<p id="estado" role="status"></p>
</main>
<script type="application/json" id="actividad">__DATOS__</script>
<script>
(function(){
  var A = JSON.parse(document.getElementById('actividad').textContent);
  var $ = function(id){ return document.getElementById(id); };
  ['titulo','descripcion','consigna','rubrica'].forEach(function(k){ $(k).textContent = A[k] || ''; });
  if(!A.rubrica){ $('rubrica').hidden = true; $('h-rubrica').hidden = true; }
  var CAMPOS = ['correo','inicial','entrega','reflexion'], CLAVE = 'd2-sc-' + A.sello.slice(0,16), previo = {}, sinDescargar = false;
  try { previo = JSON.parse(localStorage.getItem(CLAVE) || '{}'); } catch(e) {}
  var id = previo.uuid || (Date.now().toString(36) + Math.random().toString(36).slice(2,10));
  function decir(t){ $('estado').textContent = t; }
  function olvidar(){ try { localStorage.removeItem(CLAVE); return true; } catch(e) { return false; } }
  CAMPOS.forEach(function(c){ $(c).value = ''; $(c).addEventListener('input', guardar); });
  // Un borrador anterior puede ser de otra persona: no se carga en pantalla hasta que alguien lo pida.
  function abrir(){ $('aviso').hidden = true; $('formulario').hidden = false; $('correo').focus(); }
  if(CAMPOS.some(function(c){ return previo[c]; })){ $('formulario').hidden = true; $('aviso').hidden = false; $('h-aviso').focus(); }
  $('recuperar').addEventListener('click', function(){
    CAMPOS.forEach(function(c){ $(c).value = previo[c] || ''; }); previo = {}; abrir(); decir('Borrador recuperado.');
  });
  $('descartar').addEventListener('click', function(){
    olvidar(); previo = {}; id = Date.now().toString(36) + Math.random().toString(36).slice(2,10);
    $('compartido').checked = true; abrir();
    decir('Se borró el borrador anterior. Quedó marcado «equipo compartido»: no se guarda borrador. Si el equipo es tuyo, podés desmarcarlo.');
  });
  function datos(){ var d = {uuid:id}; CAMPOS.forEach(function(c){ d[c] = $(c).value; }); return d; }
  function guardar(){
    sinDescargar = true;
    if($('compartido').checked){ decir('No se guarda borrador: descargá antes de cerrar.'); return; }
    try { localStorage.setItem(CLAVE, JSON.stringify(datos())); decir('Borrador guardado en este equipo.'); }
    catch(e) { decir('Este navegador no guarda borradores: descargá antes de cerrar.'); } }
  $('compartido').addEventListener('change', function(){
    if(this.checked){ olvidar(); decir('Se borró el borrador de este equipo y no se guardará otro. Descargá antes de cerrar.'); }
    else guardar();
  });
  window.addEventListener('beforeunload', function(e){ if($('compartido').checked && sinDescargar){ e.preventDefault(); e.returnValue = ''; } });
  $('borrar').addEventListener('click', function(){
    if(!window.confirm('Se borran de esta pantalla y de este equipo el correo y los textos. Si todavía no descargaste tu trabajo, se pierde. ¿Borrar?')) return;
    olvidar(); CAMPOS.forEach(function(c){ $(c).value = ''; }); sinDescargar = false;
    id = Date.now().toString(36) + Math.random().toString(36).slice(2,10);
    decir('Borrador borrado. Si descargaste un archivo, sigue en tu carpeta de descargas.');
  });
  $('bajar').addEventListener('click', function(){
    var d = datos();
    if(!d.correo.trim() || !d.entrega.trim()){ decir('Faltan el correo o la entrega.'); return; }
    var cortos = [['inicial','El punto de partida'],['reflexion','La reflexión']].filter(function(c){ var n = Array.from(d[c[0]].trim()).length; return n > 0 && n < A.minimo; });
    if(cortos.length){ decir(cortos[0][1] + ' tiene menos de ' + A.minimo + ' caracteres. Completalo o dejalo vacío y volvé a descargar.'); $(cortos[0][0]).focus(); return; }
    d.formato = A.formato; d.version = 1; d.session_id = A.session_id; d.caso_id = A.caso_id; d.sello = A.sello;
    d.generado = new Date().toISOString();
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], {type:'application/json'}));
    a.download = 'mi-trabajo-desarrollo2.json'; document.body.appendChild(a); a.click(); a.remove();
    sinDescargar = false;
    decir('Archivo descargado. Enviáselo a tu docente por el canal de la clase. En un equipo que no es tuyo, borrá después el borrador y el archivo de la carpeta de descargas.');
  });
})();
</script></body></html>"""

PANEL = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Trabajo sin conexión · Desarrollo2</title><link rel="stylesheet" href="{{ url_for('static', filename='style.css') }}"></head>
<body><main class="page"><p><a href="/docente">← Volver al panel</a></p><h1>Trabajo sin conexión</h1>
<div class="box"><h2>1. Descargar la actividad</h2><p>Un solo archivo. Se abre en el navegador, sin internet.</p>
<a class="button" href="/docente/sin_conexion/actividad.html?session_id={{ session_id }}">Descargar actividad</a></div>
<div class="box"><h2>2. Importar un trabajo</h2><p>No reemplaza nada que ya esté guardado.</p>
<form method="post" action="/docente/sin_conexion/importar" enctype="multipart/form-data">
<input type="hidden" name="_csrf" value="{{ csrf_token }}"><input type="hidden" name="session_id" value="{{ session_id }}">
<label>Archivo del estudiante<input type="file" name="archivo" accept=".json,application/json" required></label>
<button type="submit">Importar</button></form></div>
{% if mensaje %}<div class="box" role="status"><strong>{{ mensaje }}</strong><ul>{% for d in detalle %}<li>{{ d }}</li>{% endfor %}</ul></div>{% endif %}
</main></body></html>"""


def register(app, deps):
    d = deps

    def actividad(accion):
        sid = request.values.get("session_id")
        if not activo() or not d["rol_requerido"]("docente") or not sid:
            return None
        return d["exigir_actividad"](accion, session_id=sid)

    def panel(session_id, mensaje="", detalle=(), estado=200):
        return render_template_string(PANEL, session_id=session_id, mensaje=mensaje, detalle=list(detalle)), estado

    # El botón del panel docente solo aparece con la función encendida.
    app.context_processor(lambda: {"sin_conexion_activo": activo()})

    @app.route("/docente/sin_conexion")
    def sin_conexion_panel():
        act = actividad("ver")
        if not act:
            return jsonify(error="No disponible"), 404
        return panel(act[1])

    @app.route("/docente/sin_conexion/actividad.html")
    def sin_conexion_paquete():
        act = actividad("editar")
        if not act:
            return jsonify(error="No disponible"), 404
        caso_id, session_id = act
        caso = d["get_caso"](caso_id) or {}
        datos = {"formato": FORMATO, "session_id": session_id, "caso_id": caso_id,
                 "sello": sello(app.secret_key, session_id, caso_id), "minimo": MINIMO}
        # Solo lo que quien estudia ya ve en la aplicación: nada de instrucciones para la IA ni notas del docente.
        for k in ("titulo", "descripcion", "consigna", "rubrica"):
            datos[k] = str(caso.get(k) or "")
        cuerpo = PAGINA.replace("__MINIMO__", str(MINIMO)).replace("__DATOS__", json.dumps(datos, ensure_ascii=False).replace("<", "\\u003c"))
        return Response(cuerpo, mimetype="text/html", headers={
            "Content-Disposition": f'attachment; filename="actividad-{session_id}-sin-conexion.html"'})

    @app.route("/docente/sin_conexion/importar", methods=["POST"])
    def sin_conexion_importar():
        act = actividad("editar")
        if not act:
            return jsonify(error="No disponible"), 404
        caso_id, session_id = act
        archivo = request.files.get("archivo")
        crudo = archivo.read(MAXIMO + 1) if archivo else b""
        if not crudo or len(crudo) > MAXIMO:
            return panel(session_id, "No se importó: el archivo falta o es demasiado grande.", estado=400)
        try:
            t = json.loads(crudo.decode("utf-8"))
            if t.get("formato") != FORMATO or t.get("version") != 1:
                raise ValueError
            valores = {k: str(t.get(k) or "").strip() for k in ("correo", "inicial", "entrega", "reflexion", "uuid")}
            marca = str(t.get("sello") or "")
        except (ValueError, AttributeError, UnicodeDecodeError):
            return panel(session_id, "No se importó: no es un archivo de trabajo de Desarrollo2.", estado=400)
        if not hmac.compare_digest(marca.encode(), sello(app.secret_key, session_id, caso_id).encode()):
            return panel(session_id, "No se importó: el archivo es de otra actividad o de otra instalación.", estado=400)
        correo = valores["correo"].lower()
        with d["DBConn"]() as conn:
            fila = conn.execute("SELECT alumno_id FROM estado_alumnos WHERE lower(alumno_id)=? AND caso_id=? AND session_id=?",
                                (correo, caso_id, session_id)).fetchone()
        if not fila:
            return panel(session_id, "No se importó: ese correo no está en esta actividad.", estado=400)
        if any(datos_sensibles.detectar(valores[k]) for k in ("inicial", "entrega", "reflexion")):
            return panel(session_id, "No se importó: el texto parece incluir datos sensibles.", estado=400)

        alumno = fila["alumno_id"]
        previas = d["get_evidencias"](alumno, caso_id=caso_id, session_id=session_id)
        hay_entrega = bool(d["get_entrega"](alumno, caso_id=caso_id, session_id=session_id))
        # La misma regla que al descargar, antes de guardar nada: así la entrega no queda sin lo que la acompaña.
        cortos = [nombre for etapa, campo, nombre in ETAPAS
                  if etapa != "entrega" and 0 < len(valores[etapa]) < MINIMO and not (previas.get(campo) or "").strip()]
        if cortos:
            return panel(session_id, f"No se importó nada: {' y '.join(cortos)} con menos de {MINIMO} caracteres. "
                         "Pedile que lo complete o lo deje vacío y descargue de nuevo.", estado=400)
        detalle, importado = [], []
        for etapa, campo, nombre in ETAPAS:
            texto = valores[etapa]
            if not texto:
                continue
            if (hay_entrega if etapa == "entrega" else (previas.get(campo) or "").strip()):
                detalle.append(f"{nombre.capitalize()}: se conservó lo que ya estaba guardado.")
                continue
            if etapa == "entrega":
                marca_unica = "sc-" + hashlib.sha256((valores["uuid"] or uuid.uuid4().hex).encode()).hexdigest()[:32]
                d["guardar_entrega"](alumno, texto, [], "", "", session_id=session_id, caso_id=caso_id, submission_id=marca_unica)
            else:
                d["guardar_evidencia"](alumno, etapa, texto, caso_id=caso_id, session_id=session_id)
            importado.append(nombre)
            detalle.append(f"{nombre.capitalize()}: se importó.")
        if importado:
            d["log_evento"]("importacion_sin_conexion", alumno,
                            "Trabajado sin conexión. Importado por el docente: " + ", ".join(importado) + ".",
                            caso_id=caso_id, session_id=session_id)
        return panel(session_id, f"Trabajo de {alumno}: " + ("importado." if importado else "no había nada nuevo."), detalle)
