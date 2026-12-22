/**
 * Lógica principal del Panel del Alumno (Por Pestañas)
 */

const socket = io();
const alumnoId = window.location.pathname.split("/").pop();

const cleanConfig = { ALLOW_DATA_ATTR: false, ALLOW_ARIA_ATTR: false, 
    ALLOWED_TAGS: ['b', 'i', 'em', 'strong', 'a', 'p', 'br', 'ul', 'li', 'ol', 'code', 'pre', 'blockquote', 'span', 'div', 'h1', 'h2', 'h3'], 
    ALLOWED_ATTR: ['href', 'style', 'class'] 
};

// ==========================================
// SISTEMA DE PESTAÑAS
// ==========================================
window.abrirPestana = function(event, pestanaId) {
    if(pestanaId === 'pares') setTimeout(() => { cargarAsignacionPares(); cargarCoevaluacionesRecibidas(); }, 0);
    // 1. Ocultar todos los contenedores de pestañas
    document.querySelectorAll('.pestana').forEach(p => p.classList.remove('activa'));
    
    // 2. Quitar la clase 'activo' de todos los botones del menú
    document.querySelectorAll('.tab-btn').forEach(b => { b.classList.remove('activo'); b.removeAttribute('aria-current'); });
    
    // 3. Mostrar la pestaña solicitada
    document.getElementById('pestana-' + pestanaId).classList.add('activa');
    
    // 4. Marcar como activo el botón de la etapa (clic o apertura desde código)
    const boton = (event && event.currentTarget) || document.querySelector(`.tab-btn[onclick*="'${pestanaId}'"]`);
    if(boton) { boton.classList.add('activo'); boton.setAttribute('aria-current', 'step'); }

    // 5. Recordar la etapa en la dirección: al recargar (p. ej., tras guardar una evidencia) se vuelve a la misma.
    try { history.replaceState(null, '', '#' + pestanaId); } catch(e) {}
}

document.addEventListener('DOMContentLoaded', () => {
    const inicial = decodeURIComponent((location.hash || '').slice(1));
    if(inicial && document.getElementById('pestana-' + inicial)) abrirPestana(null, inicial);
});

window.abrirPestanaDesdeRecorrido = function(pestanaId) {
    abrirPestana(null, pestanaId);
    window.scrollTo({top: 0, behavior: 'smooth'});
}

// ==========================================
// UTILIDADES
// ==========================================
function autoscroll(el) { el.scrollTo({ top: el.scrollHeight, behavior: "smooth" }); }
function esc(s) { const d = document.createElement("div"); d.textContent = s ?? ""; return d.innerHTML; }
async function fetchJson(url, options = {}) {
    const res = await fetch(url, options);
    const contentType = res.headers.get("content-type") || "";
    if (!contentType.includes("application/json")) {
        const preview = (await res.text()).slice(0, 120).replace(/\s+/g, " ");
        throw new Error(`Respuesta no JSON desde ${url}: ${preview}`);
    }
    const data = await res.json();
    if (!res.ok) throw new Error(data?.error || `Error ${res.status} en ${url}`);
    return data;
}

function setEmptyCompanero(message) {
    const div = document.getElementById("charla-companero");
    if (!div) return;
    div.innerHTML = `<div class="alert info">${esc(message)}</div>`;
}

// ==========================================
// RENDERIZADO DE CHATS
// ==========================================
function pintarGrupal(el, msgId, de, texto) {
    if(!el) return;
    const div = document.createElement("div"); 
    div.className = "msg"; div.id = "msg-grupal-" + msgId;
    const htmlLimpio = DOMPurify.sanitize(marked.parse(texto), cleanConfig);
    const emisorLimpio = de.replace("📢 ", "").replace("🧑‍🎓 ", "");
    div.innerHTML = `<div style="margin-bottom: 6px;"><strong class="rol-${esc(emisorLimpio)}">${esc(de === "Alumno" ? "Estudiante" : de)}:</strong></div> <div class="markdown-body">${htmlLimpio}</div>`;
    el.appendChild(div); autoscroll(el);
}

function pintar(el, de, texto) {
    if(!el) return;
    delete el.dataset.historySignature;
    if(de !== "Alumno") { const ty = document.getElementById("typing-ia"); if(ty) ty.style.display = "none"; }
    const rol = de === "IA" ? "ia" : (de.includes("Docente") || de.includes("Compañero") ? "docente" : "alumno");
    const div = document.createElement("div"); div.className = `msg ${rol}`;
    const htmlLimpio = DOMPurify.sanitize(marked.parse(texto), cleanConfig);
    const emisorLimpio = de.replace("📢 ", "").replace("🧑‍🎓 ", "");
    div.innerHTML = `<div style="margin-bottom: 6px;"><strong class="rol-${esc(emisorLimpio)}">${esc(de === "Alumno" ? "Estudiante" : de)}:</strong></div> <div class="markdown-body">${htmlLimpio}</div>`;
    el.appendChild(div); autoscroll(el);
}

// ==========================================
// ENVÍO DE MENSAJES Y ENTREGAS
// ==========================================
// Los avisos que no se guardan (datos sensibles, IA pausada, mensaje largo, conexión) van en un recuadro propio, no en
// el chat: el chat se redibuja cada 5 s desde lo guardado y los borraría. role="alert" lo anuncia a quien usa lector de
// pantalla; queda hasta que la persona edita o vuelve a enviar, o hasta que el motivo deja de aplicar.
function mostrarAvisoSensible(idCampo, texto) { mostrarAvisoChat(idCampo, "🔒 " + texto); }

function mostrarAvisoChat(idCampo, texto, motivo = "") {
    const campo = document.getElementById(idCampo);
    if(!campo) return;
    let aviso = document.getElementById("alerta-" + idCampo);
    if(!aviso) {
        aviso = document.createElement("div");
        aviso.id = "alerta-" + idCampo;
        aviso.className = "alert alerta-datos-sensibles";
        aviso.setAttribute("role", "alert");
        aviso.style.cssText = "margin-top:.5rem;background:var(--warning-light);border:1px solid #fde68a;color:#854d0e;";
        (campo.closest(".chat-inputs") || campo.parentNode).insertAdjacentElement("afterend", aviso);
        campo.addEventListener("input", () => { aviso.hidden = true; });
    }
    aviso.textContent = texto;
    aviso.dataset.motivo = motivo;
    aviso.hidden = false;
}

// Con motivo, solo oculta el aviso que se mostró por ese motivo.
function ocultarAvisoChat(idCampo, motivo) {
    const aviso = document.getElementById("alerta-" + idCampo);
    if(aviso && (!motivo || aviso.dataset.motivo === motivo)) aviso.hidden = true;
}

function ocultarEscribiendoIA() {
    const ty = document.getElementById("typing-ia"); if(ty) ty.style.display = "none";
}

function enviarADocente() { 
    const inputDoc = document.getElementById("msg-docente");
    const msg = inputDoc.value.trim(); 
    if (!msg) return;
    ocultarAvisoChat("msg-docente");
    socket.timeout(12000).emit("chat_docente", { message: msg, context: window.chatStudentContext }, (err, ack) => {
        if (err || ack?.error) {
            if (!inputDoc.value) inputDoc.value = msg;
            mostrarAvisoChat("msg-docente", ack?.error || 'No se pudo confirmar el envio. Revisa el historial antes de reenviar.');
        }
    });
    inputDoc.value = ""; inputDoc.focus(); 
}

function enviarAIA() { 
    const inputIA = document.getElementById("msg-ia");
    const msg = inputIA.value.trim(); 
    if (!msg) return;
    if(!socket.connected) {
        mostrarAvisoChat("msg-ia", "No se pudo enviar porque la conexión con la plataforma está caída. Actualizá la página e intentá nuevamente.", "conexion");
        return;
    }
    ocultarAvisoChat("msg-ia");
    const btn = document.getElementById("btn-ia");
    if(btn) btn.disabled = true;
    const selectorIA = document.getElementById("selector-ia");
    const iaProvider = selectorIA ? selectorIA.value : "openai";
    const selectorInterlocutor = document.getElementById("interlocutor-caso");
    const interlocutorArea = selectorInterlocutor ? selectorInterlocutor.value : null;
    socket.timeout(12000).emit("chat_ia", { message: msg, ia_provider: iaProvider, interlocutor_area: interlocutorArea, context: window.chatStudentContext }, (err, ack) => {
        if(btn) btn.disabled = false;
        if(err) {
            if(inputIA && !inputIA.value) inputIA.value = msg;
            ocultarEscribiendoIA();
            mostrarAvisoChat("msg-ia", "No recibí confirmación del servidor. Revisá la conexión; dejé el texto en el campo para que puedas reenviarlo si no aparece.");
            return;
        }
        if(ack && ack.error) {
            if(inputIA && !inputIA.value) inputIA.value = msg;
            if(ack.datos_sensibles) mostrarAvisoSensible("msg-ia", ack.error);
            else mostrarAvisoChat("msg-ia", ack.error, ack.motivo);
            if(ack.motivo !== "ia_ocupada") ocultarEscribiendoIA();  // no se envió: la IA no está pensando
        }
    });
    inputIA.value = ""; inputIA.focus();
    const ty = document.getElementById("typing-ia"); if(ty) ty.style.display = "flex"; 
    autoscroll(document.getElementById("chat-ia")); 
}

function enviarGrupal() {
    const inputGrupal = document.getElementById("msg-grupal");
    const msg = inputGrupal.value.trim();
    if(!msg) return;
    socket.timeout(12000).emit("chat_grupal", {message: msg}, (err, ack) => {
        if(!err && ack && ack.error) {
            if(!inputGrupal.value) inputGrupal.value = msg;
            if(ack.datos_sensibles) mostrarAvisoSensible("msg-grupal", ack.error);
            else pintar(document.getElementById("chat-grupal"), "Sistema", ack.error);
        }
    });
    inputGrupal.value = ""; inputGrupal.focus();
}

// Borrador de la entrega: las recargas (fuentes, declaración, asignación de pares) no borran lo escrito.
// Queda solo en esta pestaña (sessionStorage) y se descarta al guardar la entrega.
const borradorEntrega = (() => {
    const ctx = window.chatStudentContext || {};
    let marca = 0; for (const c of String(ctx.user || "")) marca = (marca * 31 + c.charCodeAt(0)) >>> 0;
    const clave = `entrega:${marca.toString(36)}:${ctx.session_id}:${ctx.caso_id}`;
    const usar = f => { try { return f(window.sessionStorage); } catch(e) { return null; } };
    return {
        leer: () => usar(s => s.getItem(clave)),
        guardar: v => usar(s => s.setItem(clave, v)),
        borrar: () => usar(s => s.removeItem(clave)),
    };
})();
(() => {
    const campo = document.getElementById("texto-entrega");
    if(!campo || campo.readOnly || campo.disabled) return;
    const guardado = borradorEntrega.leer();
    if(guardado !== null) campo.value = guardado;
    campo.addEventListener("input", () => borradorEntrega.guardar(campo.value));
})();

window.enviarEntrega = async function() {
    const textarea = document.getElementById("texto-entrega");
    const btn = document.getElementById("btn-entregar");
    if(!textarea || !btn) return alert("No se encontró el editor de entrega.");
    const texto = textarea.value.trim();
    if(!texto) return alert("El texto de la entrega está vacío.");
    const guia = document.getElementById("guia-entrega");
    if(guia && !btn.dataset.guiaConfirmada) {
        const puntos = [...guia.querySelectorAll("li")].map((li, i) => `${i + 1}. ${li.textContent}`).join("\n");
        if(!confirm("Antes de enviar, revisá si tu entrega incluye:\n\n" + puntos + "\n\nAceptar: enviar ahora · Cancelar: seguir editando")) return;
        btn.dataset.guiaConfirmada = "1";
    }
    const labelDefault = btn.dataset.defaultLabel || btn.innerText || "📤 Enviar Trabajo Final";
    btn.innerText = "⏳ Guardando entrega..."; btn.disabled = true;
    try {
        // Reintentar el mismo texto conserva la clave si se perdió la respuesta.
        if(btn._entregaTexto !== texto || !btn._entregaId) {
            btn._entregaTexto = texto;
            btn._entregaId = crypto.randomUUID();
        }
        const res = await fetch("/api/alumno/entregar", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({texto, submission_id: btn._entregaId}) });
        if(res.ok) { borradorEntrega.borrar(); alert("Entrega guardada correctamente."); location.reload(); }
        else { const data = await res.json().catch(() => ({})); alert(data.error || "Error al guardar la entrega. Intente nuevamente."); btn.disabled = false; btn.innerText = labelDefault; }
    } catch(e) { alert("Error de red al guardar la entrega."); btn.disabled = false; btn.innerText = labelDefault; }
}

window.guardarEvidencia = async function(etapa) {
    const ids = {inicial: "evidencia-inicial", fuentes: "evidencia-fuentes", reflexion: "evidencia-reflexion", transferencia: "evidencia-transferencia"};
    const textarea = document.getElementById(ids[etapa]);
    if(!textarea) return;
    const contenido = textarea.value.trim();
    if(contenido.length < 40) return alert("Escribí una respuesta un poco más desarrollada (mínimo 40 caracteres).");
    const botones = textarea.parentElement.querySelectorAll("button");
    botones.forEach(b => b.disabled = true);
    try {
        const res = await fetch("/api/alumno/evidencias", {
            method: "POST", headers: {"Content-Type":"application/json"},
            body: JSON.stringify({etapa, contenido})
        });
        const data = await res.json().catch(() => ({}));
        if(!res.ok) throw new Error(data.error || "No se pudo guardar la evidencia.");
        alert("Evidencia guardada. Forma parte del registro de aprendizaje y no puede sobrescribirse.");
        location.reload();
    } catch(e) {
        botones.forEach(b => b.disabled = false);
        alert(e.message);
    }
}

window.guardarRetencion = async function(dias) {
    const textarea = document.getElementById(`retencion-${dias}`);
    if(!textarea) return;
    const contenido = textarea.value.trim();
    if(contenido.length < 40) return alert("Desarrollá un poco más la respuesta (mínimo 40 caracteres).");
    const btn = textarea.parentElement.querySelector("button");
    if(btn) btn.disabled = true;
    try {
        const res = await fetch("/api/alumno/retencion", {
            method: "POST", headers: {"Content-Type":"application/json"},
            body: JSON.stringify({dias, contenido})
        });
        const data = await res.json().catch(() => ({}));
        if(!res.ok) throw new Error(data.error || "No se pudo guardar la comprobación.");
        alert("Comprobación de retención guardada.");
        location.reload();
    } catch(e) {
        if(btn) btn.disabled = false;
        alert(e.message);
    }
}

window.guardarDeclaracionAutoria = async function() {
    const herramientas = document.getElementById("autoria-herramientas")?.value.trim() || "";
    const usos = document.getElementById("autoria-usos")?.value.trim() || "";
    const decisiones = document.getElementById("autoria-decisiones")?.value.trim() || "";
    const confirmacion = !!document.getElementById("autoria-confirmacion")?.checked;
    try {
        const res = await fetch("/api/alumno/declaracion_autoria", {
            method: "POST", headers: {"Content-Type":"application/json"},
            body: JSON.stringify({herramientas, usos, decisiones, confirmacion})
        });
        const data = await res.json().catch(() => ({}));
        if(!res.ok) throw new Error(data.error || "No se pudo guardar la declaración.");
        alert("Declaración de autoría registrada.");
        location.reload();
    } catch(e) { alert(e.message); }
}

// ==========================================
// COEVALUACIONES
// ==========================================

window.cargarAsignacionPares = async function() {
    try {
        const dataAsig = await fetchJson('/api/alumno/mi_asignacion', { cache: 'no-store' });
        const nombre = document.getElementById("nombre-asignado");
        const btn = document.getElementById("btn-cargar-par");
        const tono = document.getElementById("rubrica-tono");
        const utilidad = document.getElementById("rubrica-utilidad");
        const msg = document.getElementById("msg-evaluacion");
        const enviar = document.getElementById("btn-enviar-eval");
        if(!nombre) return;
        if(dataAsig.asignado) {
            asignadoActual = dataAsig.evaluado || dataAsig.asignado;
            nombre.textContent = "Revisando: " + dataAsig.asignado;
            setEmptyCompanero("Tenés un caso asignado. Tocá “Ver caso asignado” para revisar la entrega y las interacciones disponibles del compañero/a.");
            if(btn) {
                btn.style.display = "inline-block";
                btn.textContent = "Ver caso asignado";
            }
            if(tono) tono.disabled = false;
            if(utilidad) utilidad.disabled = false;
            if(msg) msg.disabled = false;
            if(enviar) enviar.disabled = false;
        } else {
            asignadoActual = "";
            nombre.textContent = "Todavía no tenés coevaluación asignada.";
            setEmptyCompanero("Todavía no tenés un caso de compañero/a asignado para revisar.");
            if(btn) btn.style.display = "none";
            if(tono) tono.disabled = true;
            if(utilidad) utilidad.disabled = true;
            if(msg) msg.disabled = true;
            if(enviar) enviar.disabled = true;
        }
    } catch(e) {
        console.error("Error cargando asignación de pares", e);
        const nombre = document.getElementById("nombre-asignado");
        if(nombre) nombre.textContent = "No se pudo cargar la asignación. Actualizá la página.";
    }
}

let asignadoActual = "";

window.cargarCharlaAsignada = async function() {
    if(!asignadoActual) return;
    const div = document.getElementById("charla-companero");
    div.innerHTML = "<em>Cargando historiales combinados...</em>";
    try {
        const data = await fetchJson(`/api/alumno/charla_asignada`, { cache: "no-store" });
        if (data.error) throw new Error(data.error);
        div.innerHTML = "";
        if(data.caso_titulo) {
            const header = document.createElement("div");
            header.className = "alert info";
            header.style.marginBottom = "10px";
            header.innerHTML = `<strong>Caso asignado:</strong> ${esc(data.caso_titulo)}<br><small>${esc(data.session_titulo || "")}</small>`;
            div.appendChild(header);
        }
        if(data.entrega && data.entrega.contenido_entrega) {
            const entregaBox = document.createElement("details");
            entregaBox.open = true;
            entregaBox.style.marginBottom = "10px";
            entregaBox.innerHTML = `<summary><strong>Entrega final del compañero/a</strong></summary><div class="msg alumno" style="margin-top:8px;"><div class="markdown-body">${DOMPurify.sanitize(marked.parse(data.entrega.contenido_entrega), cleanConfig)}</div></div>`;
            div.appendChild(entregaBox);
        } else {
            const entregaBox = document.createElement("div");
            entregaBox.className = "alert info";
            entregaBox.style.marginBottom = "10px";
            entregaBox.innerHTML = "El compañero/a todavía no tiene entrega final cargada.";
            div.appendChild(entregaBox);
        }
        const todosLosMensajes = [...(data.hist_ia || []), ...(data.hist_doc || [])].sort((a, b) => a.t.localeCompare(b.t));
        if(todosLosMensajes.length === 0) { 
            const empty = document.createElement("em");
            empty.textContent = "Todavía no hay interacción registrada.";
            div.appendChild(empty);
            return; 
        }
        const subtitulo = document.createElement("div");
        subtitulo.style.margin = "10px 0 6px";
        subtitulo.innerHTML = "<strong>Interacciones del proceso</strong>";
        div.appendChild(subtitulo);
        todosLosMensajes.forEach(m => pintar(div, m.from, m.msg));
    } catch (e) {
        console.error("Error cargando caso asignado", e);
        div.innerHTML = `<div class="alert info">El caso está asignado, pero no se pudo cargar el contenido en este momento. Probá actualizar la página.</div>`;
    }
}



function renderCoevaluacionRecibida(item) {
    const cont = document.getElementById("coevaluaciones-recibidas");
    if(!cont || !item) return;
    const box = document.createElement("details");
    box.open = false;
    box.style.marginTop = "10px";
    const revisor = item.revisor ? ` de ${esc(item.revisor)}` : "";
    box.innerHTML = `<summary><strong>Devolución recibida${revisor}</strong> <small>${esc(item.t || "")}</small></summary><div class="msg docente" style="margin-top:8px;"><div class="markdown-body">${DOMPurify.sanitize(marked.parse(item.mensaje || ""), cleanConfig)}</div></div>`;
    cont.appendChild(box);
}

window.cargarCoevaluacionesRecibidas = async function() {
    const cont = document.getElementById("coevaluaciones-recibidas");
    if(!cont) return;
    try {
        const data = await fetchJson("/api/alumno/mis_coevaluaciones_recibidas", { cache: "no-store" });
        const recibidas = Array.isArray(data.recibidas) ? data.recibidas : [];
        cont.innerHTML = "";
        if(!recibidas.length && !data.correccion_docente) {
            cont.innerHTML = `<em class="text-muted">Todavía no hay devoluciones recibidas sobre tu trabajo.</em>`;
            return;
        }
        recibidas.forEach(renderCoevaluacionRecibida);
        if(data.correccion_docente) {
            const doc = document.createElement("details");
            doc.open = false;
            doc.style.marginTop = "12px";
            const puntaje = data.correccion_docente.nota_10 != null ? ` - ${esc(data.correccion_docente.nota_10)}/10` : "";
            doc.innerHTML = `<summary><strong>Corrección docente${puntaje}</strong> <small>${esc(data.correccion_docente.actualizado_en || "")}</small></summary><div class="msg docente" style="margin-top:8px;"><div class="markdown-body">${DOMPurify.sanitize(marked.parse(data.correccion_docente.devolucion || ""), cleanConfig)}</div></div>${data.correccion_docente.declaracion_ia ? `<p class="text-muted declaracion-ia">🤖 ${esc(data.correccion_docente.declaracion_ia)}</p>` : ""}`;
            cont.appendChild(doc);
        }
    } catch(e) {
        console.error("Error cargando coevaluaciones recibidas", e);
        cont.innerHTML = `<em class="text-muted">No se pudieron cargar las devoluciones recibidas.</em>`;
    }
}

function renderCoevaluacionEnviada(item) {
    const cont = document.getElementById("coevaluaciones-enviadas");
    if(!cont || !item) return;
    const box = document.createElement("details");
    box.open = false;
    box.style.marginTop = "10px";
    const correccion = item.correccion_docente ? `<div class="alert info" style="margin-top:8px;"><strong>Corrección docente sobre tu coevaluación${item.correccion_docente.nota_10 != null ? ` - ${esc(item.correccion_docente.nota_10)}/10` : ""}</strong><div class="markdown-body" style="margin-top:6px;">${DOMPurify.sanitize(marked.parse(item.correccion_docente.devolucion || ""), cleanConfig)}</div></div>` : "";
    box.innerHTML = `<summary><strong>Coevaluación enviada</strong> <small>${esc(item.t || "")}</small></summary><div class="msg alumno" style="margin-top:8px;"><div class="markdown-body">${DOMPurify.sanitize(marked.parse(item.mensaje || ""), cleanConfig)}</div></div>${correccion}`;
    cont.prepend(box);
}

window.cargarCoevaluacionesEnviadas = async function() {
    const cont = document.getElementById("coevaluaciones-enviadas");
    if(!cont) return;
    try {
        const data = await fetchJson("/api/alumno/mis_coevaluaciones_enviadas", { cache: "no-store" });
        cont.innerHTML = "";
        if(!Array.isArray(data) || !data.length) return;
        const title = document.createElement("div");
        title.style.marginTop = "10px";
        title.innerHTML = "<strong>Tus coevaluaciones enviadas</strong>";
        cont.appendChild(title);
        data.forEach(renderCoevaluacionEnviada);
    } catch(e) {
        console.error("Error cargando coevaluaciones enviadas", e);
    }
}

window.enviarEvaluacion = async function() {
    const tono = document.getElementById("rubrica-tono").value;
    const utilidad = document.getElementById("rubrica-utilidad").value;
    const textarea = document.getElementById("msg-evaluacion");
    const msg = textarea.value.trim();
    if(!asignadoActual || !msg) return alert("Por favor, escribí un comentario y justificación.");

    const btnEval = document.getElementById("btn-enviar-eval");
    btnEval.disabled = true; btnEval.innerHTML = "⏳ Consultando a la IA...";

    // La IA señala; no califica ni bloquea. Si no responde, se guarda igual.
    let data = {};
    try {
        data = await fetchJson('/api/alumno/validar_feedback', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ feedback: msg }) }) || {};
    } catch (e) { data = {}; }
    if(typeof data.aviso === "string" && data.aviso) alert(data.aviso + "\n\nTu evaluación se guarda igual, sin observación de la IA.");
    const observacion = typeof data.observacion === "string" ? data.observacion.trim() : "";
    if(observacion && !confirm("La IA te deja una observación para revisar (no es una nota):\n\n" + observacion + "\n\nAceptar: guardar así · Cancelar: seguir editando")) {
        btnEval.disabled = false; btnEval.innerHTML = "Enviar Evaluación"; return;
    }

    try {
        const feedbackEst = `📋 **Rúbrica de Coevaluación:**\n- **Tono:** ${tono}\n- **Utilidad:** ${utilidad}\n- **Comentario:** ${msg}`;
        btnEval.innerHTML = "⏳ Guardando...";
        socket.emit("evaluar_companero", { evaluado: asignadoActual, feedback: feedbackEst }, (resp) => {
            btnEval.disabled = false; btnEval.innerHTML = "Enviar Evaluación";
            if(!resp || !resp.ok) {
                alert((resp && resp.error) ? resp.error : "No se pudo confirmar el guardado. Probá de nuevo.");
                return;
            }
            textarea.dataset.lastSaved = textarea.value;
            cargarResumenAlumnoV3();
            cargarCoevaluacionesEnviadas();
            alert("Coevaluación guardada correctamente. El texto queda editable por si querés ajustarlo y reenviarlo.");
        });
    } catch (e) {
        btnEval.disabled = false; btnEval.innerHTML = "Enviar Evaluación";
        alert("No se pudo guardar la coevaluación. Probá de nuevo.");
    }
}

// ==========================================
// INICIALIZACIÓN Y SOCKETS
// ==========================================
window.cargarResumenAlumnoV3 = async function() {
    const set = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val ?? "—"; };
    const estado = document.getElementById("alumno-v3-estado");
    try {
        if (estado) estado.textContent = "Actualizando resumen...";
        const data = await fetchJson("/api/alumno/resumen", { cache: "no-store" });
        if (data.error) throw new Error(data.error);
        set("alumno-v3-ia", data.mensajes_ia); set("alumno-v3-docente", data.mensajes_docente);
        set("alumno-v3-recibidas", data.coevaluaciones_recibidas); set("alumno-v3-enviadas", data.coevaluaciones_enviadas);
        set("alumno-v3-entrega", data.entrega ? "Entregada" : "Pendiente");
        set("alumno-v3-evaluacion", data.evaluacion_estado === "cerrada" ? `${data.nota_10 ?? 0}/10` : (data.evaluacion_estado === "borrador" ? "En revisión" : "Pendiente"));
        if (estado) {
            const modo = {produccion_previa:"producción autónoma previa", pregunta_socratica:"pregunta socrática inicial", exploracion_flexible:"exploración flexible"}[data.mecanismo] || "recorrido pedagógico";
            const retPend = data.retencion_pendiente ? " · Tenés una comprobación de retención disponible." : "";
            estado.textContent = data.transferencia ? `Recorrido principal completo · ${modo}${retPend}` : `${data.completadas || 0} de ${data.requeridas || 4} evidencias registradas · ${modo}${retPend}`;
        }
        const devBox = document.getElementById("alumno-v3-devolucion");
        const devTexto = document.getElementById("alumno-v3-devolucion-texto");
        if (devBox && devTexto) {
            const visible = data.evaluacion_estado === "cerrada" && (data.devolucion_docente || data.declaracion_ia);
            devBox.style.display = visible ? "block" : "none";
            if (visible) devTexto.textContent = [data.devolucion_docente, data.declaracion_ia && "🤖 " + data.declaracion_ia].filter(Boolean).join("\n\n");
        }
    } catch (e) {
        console.error("Error cargando resumen", e);
        if (estado) estado.textContent = "No se pudo actualizar el resumen. El caso y las pestañas siguen disponibles.";
        set("alumno-v3-entrega", "—");
        set("alumno-v3-evaluacion", "—");
    }
}

async function cargarFeedbackPiloto() {
    if(!document.getElementById("feedback-claridad")) return;
    try {
        const res = await fetch("/api/alumno/feedback_piloto", {cache:"no-store"});
        const data = await res.json();
        if(!res.ok) return;
        ["claridad","utilidad","autonomia"].forEach(k => { const n=document.getElementById(`feedback-${k}`); if(n && data[k]) n.value=String(data[k]); });
        const comment = document.getElementById("feedback-comentario"); if(comment) comment.value=data.comentario || "";
        if(data.actualizado_en) document.getElementById("feedback-estado").textContent="Valoración guardada.";
    } catch(e) { console.error(e); }
}

window.guardarFeedbackPiloto = async function() {
    const value = id => Number(document.getElementById(id)?.value || 0);
    const body = {claridad:value("feedback-claridad"),utilidad:value("feedback-utilidad"),autonomia:value("feedback-autonomia"),comentario:document.getElementById("feedback-comentario")?.value || ""};
    if(!body.claridad || !body.utilidad || !body.autonomia) return alert("Completá las tres valoraciones.");
    try {
        const res = await fetch("/api/alumno/feedback_piloto", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
        const data = await res.json(); if(!res.ok) throw new Error(data.error || "No se pudo guardar.");
        document.getElementById("feedback-estado").textContent="Valoración guardada. Gracias.";
    } catch(e) { alert(e.message); }
}

// Bibliografía de marco de la actividad: solo título y autor; los archivos no se descargan.
async function cargarBibliografiaAlumno() {
    const caja = document.getElementById("bibliografia-alumno"), lista = document.getElementById("bibliografia-alumno-lista");
    if (!caja || !lista) return;
    try {
        const data = await fetchJson("/api/alumno/bibliografia", { cache: "no-store" });
        const documentos = (data && data.documentos) || [];
        if (!documentos.length) { caja.style.display = "none"; return; }
        lista.innerHTML = documentos.map(d => `<li><strong>${esc(d.titulo)}</strong>${d.autor ? ` — ${esc(d.autor)}` : ""}</li>`).join("");
        caja.style.display = "block";
    } catch (e) { caja.style.display = "none"; }
}

document.addEventListener("DOMContentLoaded", async () => {
    document.getElementById("btn-docente")?.addEventListener("click", enviarADocente);
    document.getElementById("btn-ia")?.addEventListener("click", enviarAIA);
    const selectorIA = document.getElementById("selector-ia");
    if (selectorIA) {
        selectorIA.value = "openai";
    }
    
    window.addEventListener('keydown', function(e) {
        if (e.key === 'Enter' && e.target.tagName === 'INPUT') { 
            e.preventDefault(); 
            if (e.target.id === 'msg-docente') enviarADocente(); 
            if (e.target.id === 'msg-ia') enviarAIA(); 
            if (e.target.id === 'msg-grupal') enviarGrupal(); 
        }
    }, true);

    try {
        await window.syncIndividualChats?.();
    } catch(e) { console.error("Error cargando historial individual", e); }

    try {
        const dataGrupal = await fetchJson('/api/grupal/historial', { cache: 'no-store' });
        const cg = document.getElementById("chat-grupal");
        if(cg) { cg.innerHTML = ""; (dataGrupal || []).forEach(m => pintarGrupal(cg, m.id, m.from, m.msg)); }
    } catch(e) { console.error("Error cargando debate grupal", e); }

    cargarResumenAlumnoV3();
    cargarBibliografiaAlumno();
    cargarAsignacionPares();
    cargarCoevaluacionesEnviadas();
    cargarCoevaluacionesRecibidas();
    cargarFeedbackPiloto();
});

socket.on("connect", () => { const b = document.getElementById("btn-ia"); if(b) b.disabled = false; ocultarAvisoChat("msg-ia", "conexion"); });
socket.on("disconnect", () => { const b = document.getElementById("btn-ia"); if(b) b.disabled = true; ocultarEscribiendoIA(); mostrarAvisoChat("msg-ia", "Se perdió la conexión con la plataforma. Cuando vuelva la conexión podés seguir escribiendo.", "conexion"); });
function studentChatEvent(data, avisar) {
    const c = window.chatStudentContext;
    if (!c || Number(data?.caso_id) !== Number(c.caso_id) || Number(data?.session_id) !== Number(c.session_id)) return;
    if (data.alumno_id && data.alumno_id.toLowerCase() !== c.user.toLowerCase()) return;
    if (data.from === 'Sistema' && !data.guardado) return avisar(data.msg);
    if (data.from === 'IA') ocultarAvisoChat("msg-ia", "ia_ocupada");
    window.syncIndividualChats?.();
}
// Por el canal docente llega la confirmación de la coevaluación, que ya tiene su propio cartel.
socket.on("chat_docente_update", data => studentChatEvent(data, texto => pintar(document.getElementById('chat-ia'), 'Sistema', texto)));
socket.on("chat_ia_update", data => studentChatEvent(data, texto => { ocultarEscribiendoIA(); mostrarAvisoChat("msg-ia", texto); }));
socket.on("mensaje_grupal_borrado", data => { document.getElementById("msg-grupal-" + data.id)?.remove(); });
socket.on("chat_grupal_update", data => { pintarGrupal(document.getElementById("chat-grupal"), data.id, data.from + (data.rol === 'docente' ? ' 🧑‍🏫' : ''), data.msg); });
socket.on("nueva_asignacion", (data) => { alert("🔔 Se te asignó un compañero para evaluar."); location.reload(); });
socket.on("reload_alumnos", () => location.reload());
socket.on("recorrido_actualizado", data => {
    if(String(data?.session_id) === String(window.chatStudentContext?.session_id)) location.reload();
});
socket.on("coevaluacion_guardada", () => { cargarCoevaluacionesEnviadas(); cargarCoevaluacionesRecibidas(); cargarResumenAlumnoV3(); });

