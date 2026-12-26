/**
 * LÓGICA PRINCIPAL - PANEL DOCENTE (Con Pestañas)
 */

// ==========================================
// GLOBALS & SETUP
// ==========================================
const socket = io();
// Si el servidor corta la conexión porque cambiaron los permisos, se vuelve a conectar con los nuevos.
socket.on("disconnect", motivo => { if (motivo === "io server disconnect") setTimeout(() => socket.connect(), 1000); });
window.alumnoActual = "";
let estaCongelado = false;
let chartActividad = null;
let noLeidos = new Set();
let sugerenciaEvaluacionActualV8 = null;
let evaluacionDocenteEstadoV81 = "";
let limpiezaAlumnosV5 = [];
window.sesionDocenteActivaId = null;
window.casoAlumnoActual = null;
window.alumnosDocenteCache = [];

const cleanConfig = { ALLOW_DATA_ATTR: false, ALLOW_ARIA_ATTR: false, 
    ALLOWED_TAGS: ['b', 'i', 'em', 'strong', 'a', 'p', 'br', 'ul', 'li', 'ol', 'code', 'pre', 'blockquote', 'span', 'div', 'h1', 'h2', 'h3'], 
    ALLOWED_ATTR: ['href', 'style', 'class'] 
};

function autoscroll(el) { el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' }); }
function esc(s) { const d = document.createElement("div"); d.textContent = s ?? ""; return d.innerHTML; }
function el(id) { return document.getElementById(id); }
function formatearEntrega(texto) {
    let t = String(texto || "").replace(/\r\n/g, "\n").replace(/\r/g, "\n");
    const encabezados = [
        "Presentación", "Presentacion", "Propuestas de Mejora", "Propuesta Prioritaria",
        "Idea Descartada", "Crítica a las Propuestas", "Critica a las Propuestas",
        "Conclusión", "Conclusion", "Chatbots", "Automatización", "Automatizacion",
        "Sistema de recomendaciones", "Generación automática", "Generacion automatica",
        "CRM inteligente"
    ];
    encabezados.forEach(h => {
        t = t.replace(new RegExp(`(?!^)\\s+(${h.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi"), "\n$1");
    });
    ["Problema:", "Beneficio:", "Riesgo:", "Valor agregado:", "Datos necesarios:", "Cuidado o límite:", "Cuidado o limite:"].forEach(label => {
        t = t.replace(new RegExp(`(?!^)\\s+(${label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi"), "\n$1");
    });
    const headingLower = encabezados.map(h => h.toLowerCase());
    return t.split("\n").map(l => l.trim()).filter(Boolean).map(linea => {
        const clean = esc(linea);
        const label = clean.match(/^(Problema|Beneficio|Riesgo|Valor agregado|Datos necesarios|Cuidado o l[ií]mite):\s*(.*)$/i);
        if (label) return `<p class="entrega-label"><strong>${label[1]}:</strong> ${label[2] || ""}</p>`;
        const low = linea.toLowerCase();
        if (headingLower.some(h => low.startsWith(h)) && linea.length <= 110) {
            return `<h4 class="entrega-subtitulo">${clean}</h4>`;
        }
        return `<p>${clean}</p>`;
    }).join("");
}
function sesionVisibleActual() {
    return Number(el("caso-alumno-select")?.value || window.casoAlumnoActual?.session_id || window.sesionDocenteActivaId || 0);
}
function perteneceASesionActiva(data) {
    const sid = Number(data?.session_id || 0);
    const visible = sesionVisibleActual();
    return !sid || !visible || sid === visible;
}
function setEvalValueV8(id, value) {
    const e = el(id);
    if (!e) return;
    let v = parseInt(value ?? 0, 10);
    if (isNaN(v)) v = 0;
    if (v < 0) v = 0;
    if (v > 5) v = 5;
    e.value = v;
}

function n(id) {
    const e = el(id);
    let v = parseInt(e ? e.value : 0, 10);
    if (isNaN(v)) v = 0; if (v < 0) v = 0; if (v > 5) v = 5;
    if (e) e.value = v; return v;
}

// ==========================================
// SISTEMA DE PESTAÑAS
// ==========================================
function estadoDocenteURL() {
    const params = new URLSearchParams(window.location.search);
    return {
        tab: params.get("tab") || "tablero",
        alumno: params.get("alumno") || "",
        sessionId: params.get("session_id") || "",
    };
}

function actualizarURLDocente({tab, alumno, sessionId, replace = false} = {}) {
    const params = new URLSearchParams(window.location.search);
    const tabActual = tab || params.get("tab") || document.querySelector(".tab-btn.activo")?.dataset.tab || "tablero";
    params.set("tab", tabActual);
    const alumnoActualURL = alumno !== undefined ? alumno : (window.alumnoActual || params.get("alumno") || "");
    const sessionActualURL = sessionId !== undefined ? sessionId : (el("caso-alumno-select")?.value || params.get("session_id") || "");
    if (alumnoActualURL) params.set("alumno", alumnoActualURL); else params.delete("alumno");
    if (sessionActualURL) params.set("session_id", sessionActualURL); else params.delete("session_id");
    const nueva = `${window.location.pathname}?${params.toString()}`;
    if (replace) window.history.replaceState({}, "", nueva);
    else window.history.pushState({}, "", nueva);
}

window.abrirPestana = function(event, pestanaId, opts = {}) {
    document.querySelectorAll('.pestana').forEach(p => p.classList.remove('activa'));
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('activo'));
    const panel = document.getElementById('pestana-' + pestanaId);
    if(panel) panel.classList.add('activa');
    const btn = event?.currentTarget || document.querySelector(`.tab-btn[data-tab="${pestanaId}"]`);
    if(btn) btn.classList.add('activo');
    if(!opts.silent) actualizarURLDocente({tab: pestanaId});
}

window.irASeccionAlumno = function(id) {
    const destino = el(id);
    if(!destino) return;
    abrirPestana(null, "supervision");
    const seccion = destino.closest(".ficha-seccion");
    if(!seccion) return destino.scrollIntoView({behavior: "smooth", block: "start"});
    mostrarFicha(seccion.dataset.seccion);
    const ficha = el("ficha-alumno-nav");
    if(ficha && ficha.getBoundingClientRect().top < 0) ficha.scrollIntoView({block: "start"});
}

// La ficha del estudiante muestra una parte a la vez; la elegida se recuerda al cambiar de estudiante.
window.mostrarFicha = function(clave) {
    const area = el("area-reporte");
    if(!area) return;
    const buscar = c => area.querySelector(`.ficha-seccion[data-seccion="${c}"]`);
    let destino = buscar(clave);
    if(!destino || (document.body.classList.contains("vista-basica") && destino.classList.contains("solo-avanzado"))) {
        clave = "interaccion"; destino = buscar(clave);
    }
    if(!destino) return;
    area.querySelectorAll(".ficha-seccion").forEach(s => s.classList.toggle("activa", s === destino));
    area.querySelectorAll(".ficha-tabs button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.ficha === clave)));
    window.fichaSeccion = clave;
    try { sessionStorage.setItem("docente-ficha-seccion", clave); } catch(e) {}
    destino.querySelectorAll(".chat-box").forEach(c => c.scrollTop = c.scrollHeight);
}

function fichaGuardada() {
    try { return sessionStorage.getItem("docente-ficha-seccion") || "interaccion"; } catch(e) { return "interaccion"; }
}

function marcarFichaConAlumno() {
    el("area-reporte")?.classList.toggle("con-alumno", !!window.alumnoActual);
}

function fechaCorta(valor) {
    const m = String(valor || "").match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}:\d{2})/);
    return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}` : String(valor || "");
}

window.copiarEnlaceSeguimiento = async function() {
    actualizarURLDocente({tab: "supervision"});
    try {
        await navigator.clipboard.writeText(window.location.href);
        alert("Enlace de seguimiento copiado.");
    } catch(e) {
        prompt("Copiá este enlace:", window.location.href);
    }
}

function guardarScrollDocente() {
    sessionStorage.setItem("docente-scroll-y", String(window.scrollY || 0));
}

function restaurarScrollDocente() {
    const y = Number(sessionStorage.getItem("docente-scroll-y") || 0);
    if(y > 0) setTimeout(() => window.scrollTo({top: y, behavior: "auto"}), 250);
}

function estadoInicialPanel() {
    // Entrada limpia al panel (dirección sin parámetros): abre el estudiante predeterminado de la cuenta.
    const inicial = el("alumno-select")?.dataset.inicial;
    if(window.location.search || !inicial) return estadoDocenteURL();
    return {tab: "supervision", alumno: inicial, sessionId: el("alumno-select").dataset.inicialSesion || ""};
}

// ==========================================
// INICIALIZACIÓN (On DOM Ready)
// ==========================================
document.addEventListener("DOMContentLoaded", () => {
    const estadoInicial = estadoInicialPanel();
    abrirPestana(null, estadoInicial.tab, {silent: true});
    mostrarFicha(fichaGuardada());
    cargarSesionesDocenteV1();
    cargarResumenSesionV3(); cargarCoevaluacionesAsignadas();
    cargarLimpiezaVisualV5();
    cargarAlumnos().then(() => restaurarEstadoDocenteDesdeURL(estadoInicial)).then(restaurarScrollDocente);
    cargarTrabajosContactos();
    renderRadar();
    actualizarAyudaMecanismoEDID();
    cargarDiversidadColectiva();
    cargarCodigoAcceso();
    cargarBibliografia();
    cargarMetricasEDID();

    el("alumno-select")?.addEventListener("change", handleAlumnoSelect);
    el("ver-conexiones")?.addEventListener("change", pintarEventos);
    iniciarEditorCriterios();
    el("caso-alumno-select")?.addEventListener("change", handleCasoAlumnoSelect);
    el("mecanismo-edid")?.addEventListener("change", actualizarAyudaMecanismoEDID);
    window.addEventListener("beforeunload", guardarScrollDocente);
    el("buscar-alumno-correo")?.addEventListener("keydown", e => {
        if (e.key === "Enter") {
            e.preventDefault();
            buscarAlumnoPorCorreo();
        }
    });
    el("msg-grupal")?.addEventListener("keydown", e => { if (e.key === 'Enter') enviarGrupal(); });
    window.addEventListener('keydown', e => { 
        if (e.key === 'Enter' && e.target.tagName === 'INPUT') { 
            e.preventDefault(); 
            if (e.target.id === 'msg-docente') sendDocente(); 
            if (e.target.id === 'msg-dios') sendModoDios(); 
        } 
    }, true);

    ["eval-comprension", "eval-decision", "eval-datos", "eval-riesgos", "eval-humana", "eval-uso-ia", "eval-claridad"].forEach(id => {
        el(id)?.addEventListener("input", calcularTotalEvaluacionDocenteV2);
    });
    ["coeval-pertinencia", "coeval-fundamentacion", "coeval-tono", "coeval-mejora"].forEach(id => {
        el(id)?.addEventListener("input", calcularTotalCoevalDocente);
    });

    el("btn-borrar-seguro")?.addEventListener("click", vaciarSesionSeguro);

    fetch('/api/grupal/historial').then(r=>r.json()).then(data => { 
        const cg = el("chat-grupal"); 
        if(cg) { cg.innerHTML = ""; data.forEach(m => pintarGrupal(cg, m.id, m.from, m.msg)); }
    });
});

// ==========================================
// SOCKET LISTENERS
// ==========================================
socket.on("chat_docente_update", data => {
    if (!perteneceASesionActiva(data)) return;
    if (data.from === "Alumno" && data.alumno_id !== "Todos" && data.alumno_id !== window.alumnoActual) { 
        noLeidos.add(data.alumno_id); renderRadar(); 
    }
    if (data.alumno_id === "Todos" || data.alumno_id === window.alumnoActual) {
        if(data.from.includes("Compañero") || data.canal === "Evaluacion" || data.from.includes("Eval de")) {
            pintar(el("chat-pares"), data.from, data.msg); 
        } else { pintar(el("chat-docente"), data.from, data.msg); }
        if(chartActividad) { 
            if(data.from.includes('Docente') || data.from.includes('Compañero')) chartActividad.data.datasets[0].data[2]++; 
            else chartActividad.data.datasets[0].data[0]++; 
            chartActividad.update(); 
        }
    }
});

socket.on("chat_ia_update", data => { 
    if (!perteneceASesionActiva(data)) return;
    if (data.from === "Alumno" && data.alumno_id !== window.alumnoActual) { noLeidos.add(data.alumno_id); renderRadar(); }
    if (data.alumno_id === window.alumnoActual) {
        if (data.from === "Alumno") marcarRegistroV10(true);
        pintar(el("chat-ia"), data.from, data.msg); 
        if(chartActividad) { 
            if(data.from === 'IA') chartActividad.data.datasets[0].data[1]++; 
            else chartActividad.data.datasets[0].data[0]++; 
            chartActividad.update(); 
        }
    }
});

socket.on("nuevo_alumno", data => { if (perteneceASesionActiva(data)) cargarAlumnos(); });
socket.on("estado_congelado", data => { if (data.alumno_id === window.alumnoActual) actualizarBotonCongelar(data.congelado); });
socket.on("mensaje_grupal_borrado", data => { el("msg-grupal-" + data.id)?.remove(); });
socket.on("chat_grupal_update", data => {
    if (!perteneceASesionActiva(data)) return;
    pintarGrupal(el("chat-grupal"), data.id, data.from + (data.rol === 'docente' ? ' 🧑‍🏫' : ''), data.msg);
});
socket.on("notificacion_docente", data => {
    if (!perteneceASesionActiva(data)) return;
    const zona = el("zona-alertas"); 
    const div = document.createElement("div"); 
    div.className = "alert danger"; div.innerHTML = data.html;
    zona.prepend(div); setTimeout(() => div.remove(), 15000); 
    if(window.alumnoActual) cargarEventos(window.alumnoActual);
});

// ==========================================
// RENDER & UI
// ==========================================
function pintar(element, de, texto) {
    if(!element) return;
    delete element.dataset.historySignature;
    de = String(de || "Sistema");
    texto = String(texto || "");
    const rol = de === "IA" ? "ia" : (de.includes("Docente") || de.includes("Compañero") || de.includes("Eval de") ? "docente" : "alumno");
    const div = document.createElement("div"); div.className = `msg ${rol}`;
    const parser = window.marked?.parse ? window.marked.parse(texto) : esc(texto);
    const htmlLimpio = window.DOMPurify?.sanitize ? DOMPurify.sanitize(parser, cleanConfig) : esc(texto);
    const emisorLimpio = de.replace("📢 ", "").replace("🧑‍🎓 ", "");
    div.innerHTML = `<div style="margin-bottom: 6px;"><strong class="rol-${esc(emisorLimpio)}">${esc(de === "Alumno" ? "Estudiante" : de)}:</strong></div> <div class="markdown-body">${htmlLimpio}</div>`;
    element.appendChild(div); autoscroll(element);
}

window.pintarGrupal = function(element, msgId, de, texto) {
    if(!element) return;
    const div = document.createElement("div"); div.className = "msg"; div.id = "msg-grupal-" + msgId;
    const htmlLimpio = DOMPurify.sanitize(marked.parse(texto), cleanConfig);
    const emisorLimpio = de.replace("📢 ", "").replace("🧑‍🎓 ", "");
    div.innerHTML = `<div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 6px;"><strong class="rol-${esc(emisorLimpio)}">${esc(de === "Alumno" ? "Estudiante" : de)}:</strong><button type="button" class="ghost" style="padding: 2px 6px; font-size: 14px; border: none; color: var(--danger);" data-security-action="borrar-grupal" data-security-value="${Number(msgId)}" title="Eliminar">🗑️</button></div><div class="markdown-body">${htmlLimpio}</div>`;
    element.appendChild(div); autoscroll(element);
}

function limpiarChats() {
    if(el("punto-partida-docente")) el("punto-partida-docente").style.display = "none";
    if(el("chat-docente")) el("chat-docente").innerHTML = "";
    if(el("chat-ia")) el("chat-ia").innerHTML = "";
    if(el("chat-pares")) el("chat-pares").innerHTML = "";
}

function renderChart(stats) {
    const ctx = el('actividadChart')?.getContext('2d');
    if(!ctx) return;
    if(chartActividad) chartActividad.destroy();
    chartActividad = new Chart(ctx, { 
        type: 'bar', 
        data: { labels: ['🗣️ Estudiante', '🤖 IA', '🧑‍🏫 Doc/Pares'], datasets: [{ label: 'Mensajes', data: [stats.alumno, stats.ia, stats.docente], backgroundColor: ['#3b82f6', '#0d9488', '#ea580c'], borderRadius: 4 }] }, 
        // Sin animación: el PDF copia el gráfico apenas se redibuja, aunque su pestaña esté oculta.
        options: { animation: false, responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } } }, plugins: { legend: { display: false } } } 
    });
}

function renderRadar() {
    const div = el("lista-no-leidos");
    if(!div) return;
    if(noLeidos.size === 0) { div.innerHTML = '<em class="text-muted">Todo tranquilo en el aula.</em>'; return; }
    div.innerHTML = "";
    noLeidos.forEach(al => {
        const btn = document.createElement("button"); btn.className = "badge alert danger"; btn.type = "button";
        btn.textContent = `🔴 ${al} tiene actividad`;
        btn.onclick = () => { 
            const select = el('alumno-select'); select.value = al; select.dispatchEvent(new Event('change')); 
            abrirPestana(null, 'supervision'); // Salta a la pestaña Supervisión
        };
        div.appendChild(btn);
    });
}

// ==========================================
// ACTIONS & FETCHING (Supervisión)
// ==========================================
window.cargarAlumnos = async function() {
    try {
        const res = await fetch('/api/docente/alumnos' + qsSesionActiva());
        const respuesta = await res.json();
        // Sin actividad asignada la ruta responde un objeto de error, no una lista.
        const alumnos = Array.isArray(respuesta) ? respuesta : [];
        window.alumnosDocenteCache = alumnos;
        actualizarDatalistAlumnosCorreo();
        ['alumno-select', 'sel-evaluador', 'sel-evaluado'].forEach(id => {
            const sel = el(id); if(!sel) return;
            const valorActual = sel.value;
            const defaultText = id === 'alumno-select' ? 'Selecciona alumno...' : 'Seleccionar...';
            sel.innerHTML = `<option value="">${defaultText}</option>`;
            
            alumnos.forEach(al => { 
                let status = '⏳';
                if (al.estado_general === 'sin_actividad') status = '📌';
                if (al.estado_general === 'evaluacion_cerrada') status = '🟣';
                else if (al.estado_general === 'evaluacion_borrador') status = '🧾';
                else if (al.entregado) status = '✅';

                const puntaje = (al.nota_10 !== null && al.nota_10 !== undefined) ? `| ${al.nota_10}/10` : '';
                const caso = al.contextos ? ` · ${al.contextos} caso${al.contextos === 1 ? '' : 's'}` : (al.caso_titulo ? ` · ${al.caso_titulo.replace('TP - Como la IA puede potenciar ', '')}` : '');
                const ultima = al.ultima_interaccion || al.ultimo || '';
                const hora = ultima ? ` · ult. ${String(ultima).slice(11, 16)}` : '';
                const extra = al.estado_general === 'sin_actividad' ? `sin actividad${caso}` : `Mensajes:${al.msg_ia}${hora} ${puntaje}${caso}`;
                const option = new Option(`${status} ${al.id} (${extra})`, al.id);
                if(id === 'alumno-select' && el("ocultar-alumnos-v5")?.checked && al.oculto) { option.hidden = true; option.disabled = true; }
                sel.appendChild(option); 
            });
            if(alumnos.some(a => a.id === valorActual)) sel.value = valorActual;
        });
        actualizarVisibilidadBotonBorrarAlumno();
    } catch(e) { console.error("Error cargando estudiantes", e); }
}


function actualizarDatalistAlumnosCorreo() {
    const dl = el("alumnos-correo-list");
    if (!dl) return;
    dl.innerHTML = (window.alumnosDocenteCache || [])
        .map(a => `<option value="${esc(a.id || "")}"></option>`)
        .join("");
}

window.buscarAlumnoPorCorreo = async function() {
    const input = el("buscar-alumno-correo");
    const sel = el("alumno-select");
    const q = (input?.value || "").trim().toLowerCase();
    if (!q) return alert("Escribí un correo o parte del correo.");

    if (!window.alumnosDocenteCache || !window.alumnosDocenteCache.length) {
        await cargarAlumnos();
    }

    const alumnos = window.alumnosDocenteCache || [];
    let match = alumnos.find(a => String(a.id || "").toLowerCase() === q);
    if (!match) {
        const parciales = alumnos.filter(a => String(a.id || "").toLowerCase().includes(q));
        if (parciales.length === 1) match = parciales[0];
        if (parciales.length > 1) {
            alert("Hay varias coincidencias. Escribí más del correo:\n\n" + parciales.slice(0, 8).map(a => a.id).join("\n"));
            return;
        }
    }

    if (!match) {
        alert("No encontré ese estudiante en los casos cargados.");
        return;
    }

    abrirPestana(null, "supervision");
    if (sel) {
        sel.value = match.id;
        await handleAlumnoSelect({ target: sel });
    }
    if (input) input.value = match.id;
}

window.cargarTrabajosContactos = async function() {
    const cont = el("tabla-trabajos-contactos");
    if(!cont) return;
    try {
        const res = await fetch("/api/docente/trabajos_contactos");
        const trabajos = await res.json();
        const trabajoEnVista = Array.isArray(trabajos) ? trabajos.find(t => t.activo) : null;
        window.sesionDocenteActivaId = trabajoEnVista ? Number(trabajoEnVista.session_id || 0) : null;
        if(!Array.isArray(trabajos) || !trabajos.length) {
            cont.innerHTML = '<em class="text-muted">Todavía no hay trabajos cargados.</em>';
            return;
        }

        cont.innerHTML = `
            <div style="overflow-x:auto;">
            <table class="guia-table" style="margin-top:0;">
                <thead>
                    <tr>
                        <th>Trabajo</th>
                        <th>Estudiantes/contactos</th>
                        <th>Actividad</th>
                        <th>Acción</th>
                    </tr>
                </thead>
                <tbody>
                    ${trabajos.map(t => {
                        const contactos = (t.contactos || []).map(c => `<span class="badge alumno" style="margin:2px;">${esc(c)}</span>`).join(" ") || '<em class="text-muted">Sin contactos</em>';
                        const activo = t.activo ? '<span class="badge ia">En vista docente</span>' : '';
                        return `
                            <tr>
                                <td><strong>${esc(t.caso_titulo)}</strong><br><small class="text-muted">${esc(t.session_titulo || '')}</small> ${activo}</td>
                                <td>${contactos}</td>
                                <td><small>Mensajes: <strong>${t.mensajes || 0}</strong><br>Entregas: <strong>${t.entregas || 0}</strong></small></td>
                                <td><button type="button" class="ghost" data-security-action="activar-trabajo" data-security-value="${Number(t.session_id || 0)}" ${t.activo ? 'disabled' : ''}>${t.activo ? 'Viendo' : 'Supervisar'}</button></td>
                            </tr>
                        `;
                    }).join("")}
                </tbody>
            </table>
            </div>
        `;
    } catch(e) {
        console.error("Error cargando trabajos", e);
        cont.innerHTML = '<span class="text-muted">No se pudo cargar el listado de trabajos.</span>';
    }
}

window.activarTrabajoContacto = async function(sessionId) {
    // Supervisar es abrir esa actividad en este panel: se recarga entero, sin mezclar dos actividades.
    if(!sessionId) return;
    const url = new URL(location.href); url.searchParams.set("tab", "supervision"); history.replaceState(null, "", url);
    await window.cambiarActividadDocente(sessionId);
}


async function cargarContextosAlumno(alumno) {
    const sel = el("caso-alumno-select");
    if(!sel) return null;
    sel.innerHTML = '<option value="">Cargando casos...</option>';
    sel.disabled = true;
    if(!alumno) {
        sel.innerHTML = '<option value="">Seleccioná un estudiante...</option>';
        return null;
    }
    const res = await fetch(`/api/docente/alumno_contextos/${encodeURIComponent(alumno)}`);
    const contextos = await res.json();
    if(!Array.isArray(contextos) || !contextos.length) {
        sel.innerHTML = '<option value="">Sin casos para evaluar</option>';
        window.casoAlumnoActual = null;
        return null;
    }
    sel.innerHTML = "";
    contextos.forEach(c => {
        const label = `${c.origen}: ${c.caso_titulo} / ${c.session_titulo} (${c.mensajes || 0} mensajes, ${c.entregas || 0} entregas)`;
        sel.appendChild(new Option(label, c.session_id));
    });
    sel.disabled = false;
    window.casoAlumnoActual = contextos[0];
    sel.value = String(contextos[0].session_id);
    return contextos[0];
}

window.restaurarEstadoDocenteDesdeURL = async function(estado = estadoDocenteURL()) {
    if(estado.tab !== "supervision" || !estado.alumno) return;
    const sel = el("alumno-select");
    if(!sel) return;
    abrirPestana(null, "supervision", {silent: true});
    sel.value = estado.alumno;
    if(sel.value !== estado.alumno) return;
    window.alumnoActual = estado.alumno;
    await handleAlumnoSelect({target: sel, restaurando: true});
    if(estado.sessionId && el("caso-alumno-select")) {
        const casoSel = el("caso-alumno-select");
        casoSel.value = String(estado.sessionId);
        if(casoSel.value === String(estado.sessionId)) {
            await handleCasoAlumnoSelect({restaurando: true});
        }
    }
    const input = el("buscar-alumno-correo");
    if(input) input.value = estado.alumno;
    actualizarURLDocente({tab: "supervision", alumno: estado.alumno, sessionId: estado.sessionId || el("caso-alumno-select")?.value || "", replace: true});
}

async function handleCasoAlumnoSelect(e = {}) {
    const sel = el("caso-alumno-select");
    if(!window.alumnoActual || !sel?.value) return;
    window.casoAlumnoActual = {session_id: Number(sel.value)};
    actualizarURLDocente({tab: "supervision", alumno: window.alumnoActual, sessionId: sel.value, replace: !!e.restaurando});
    await cargarPanelAlumnoActual();
}

function qsSesionActiva(sep = "?") {
    const sid = window.sesionActivaIdV9;
    return sid ? `${sep}session_id=${encodeURIComponent(sid)}` : "";
}

function qsCasoAlumno() {
    const sid = el("caso-alumno-select")?.value || window.casoAlumnoActual?.session_id || "";
    return sid ? `?session_id=${encodeURIComponent(sid)}` : "";
}

function fichaBadge(ok, textoOk, textoNo) {
    return ok ? `<span class="badge" style="background:var(--success); color:white;">${textoOk}</span>` : `<span class="badge" style="background:var(--warning-light); color:var(--warning);">${textoNo}</span>`;
}

window.cargarFichaEstadoAlumno = async function() {
    const cont = el("ficha-estado-grid");
    if(!cont || !window.alumnoActual) return;
    cont.innerHTML = `<em class="text-muted">Actualizando estado...</em>`;
    try {
        const res = await fetch(`/api/docente/ficha_estado/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {cache:"no-store"});
        const data = await res.json();
        if(!res.ok) throw new Error(data.error || "No se pudo cargar el estado");
        const evTrabajo = data.evaluacion_trabajo || {};
        const evCoeval = data.evaluacion_coevaluacion || {};
        const coeval = data.coevaluacion_enviada || {};
        const recibidas = data.coevaluaciones_recibidas || {};
        const dato = (nombre, valor) => `<div class="ficha-dato"><small>${nombre}</small> <strong>${valor}</strong></div>`;
        const correccion = ev => ev.nota_10 == null ? esc(ev.estado || "pendiente") : `${esc(ev.nota_10)}/10 · ${esc(ev.estado || "pendiente")}`;
        cont.innerHTML = dato("Entrega final", data.entrega?.ok ? "entregada" : "pendiente")
            + dato("Corrección del trabajo", correccion(evTrabajo))
            + dato("Coevaluó", coeval.ok ? `sí${coeval.evaluado ? ` · ${esc(coeval.evaluado)}` : ""}` : "no")
            + dato("Corrección de su coevaluación", correccion(evCoeval))
            + dato("Miradas recibidas", Number(recibidas.cantidad || 0));
    } catch(e) {
        cont.innerHTML = `<span class="text-muted">No se pudo cargar el estado de la ficha.</span>`;
    }
}

function actualizarFichaAlumnoNav() {
    const nav = el("ficha-alumno-nav");
    const titulo = el("ficha-alumno-titulo");
    const contexto = el("ficha-alumno-contexto");
    if(!nav) return;
    if(!window.alumnoActual) {
        nav.style.display = "none";
        return;
    }
    nav.style.display = "block";
    if(titulo) titulo.textContent = window.alumnoActual;
    cargarFichaEstadoAlumno();
    const opt = el("caso-alumno-select")?.selectedOptions?.[0];
    if(contexto) contexto.textContent = opt ? opt.textContent : "Caso seleccionado";
}

async function cargarPanelAlumnoActual() {
    if(!window.alumnoActual) return;
    const requestedAlumno = window.alumnoActual;
    const requestedQuery = qsCasoAlumno();
    const stillCurrent = () => window.alumnoActual === requestedAlumno && qsCasoAlumno() === requestedQuery;
    actualizarFichaAlumnoNav();
    limpiarChats();
    let dataH = {};
    try {
        const resH = await fetch(`/api/docente/historial/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {cache:"no-store"});
        dataH = await resH.json();
        if (!stillCurrent()) return;
        if(!resH.ok) throw new Error(dataH.error || "No se pudo cargar el historial");
    } catch(e) {
        if (!stillCurrent()) return;
        pintar(el("chat-ia"), "Sistema", `No se pudo cargar la conversación Estudiante ↔ IA: ${e.message}`);
        pintar(el("chat-docente"), "Sistema", "No se pudo cargar el chat docente para este estudiante.");
        return;
    }
    if(typeof actualizarBotonCongelar === "function") actualizarBotonCongelar(dataH.congelado);
    if(typeof actualizarComoIA === "function") actualizarComoIA(dataH.docente_como_ia, dataH.session_id);
    let stats = { alumno: 0, ia: 0, docente: 0 };
    const histDoc = Array.isArray(dataH.hist_doc) ? dataH.hist_doc : [];
    const histIa = Array.isArray(dataH.hist_ia) ? dataH.hist_ia : [];
    histDoc.forEach(m => {
        const remitente = String(m.from || "Sistema");
        if(remitente.includes("Compañero") || m.canal === "Evaluacion" || remitente.includes("Eval de")) pintar(el("chat-pares"), remitente, m.msg);
        else pintar(el("chat-docente"), remitente, m.msg);
        if(remitente.includes('Docente') || remitente.includes('Compañero')) stats.docente++; else stats.alumno++;
    });
    histIa.forEach(m => { const remitente = String(m.from || "Sistema"); pintar(el("chat-ia"), remitente, m.msg); if(remitente === 'IA') stats.ia++; else stats.alumno++; });
    if(!histDoc.length) pintar(el("chat-docente"), "Sistema", "Todavía no hay mensajes docentes para este caso.");
    if(!histIa.length) pintar(el("chat-ia"), "Sistema", "Todavía no hay intercambio Estudiante ↔ IA para este caso.");
    if(typeof renderChart === "function") renderChart(stats);
    if(typeof cargarEventos === "function") cargarEventos(window.alumnoActual);
    if(typeof cargarEvaluacionDocenteV2 === "function") cargarEvaluacionDocenteV2();
    if(typeof cargarEvaluacionCoevalDocente === "function") cargarEvaluacionCoevalDocente();
    const resE = await fetch(`/api/docente/entrega/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {cache:"no-store"});
    const ent = await resE.json();
    if (!stillCurrent()) return;
    const divEnt = el('info-entrega');
    if(divEnt) {
        if(ent.error) divEnt.innerHTML = `<div class="alert info">El estudiante aún está trabajando en este caso. Revisá sus historiales.</div>`;
        else divEnt.innerHTML = `<div class="alert success entrega-panel" style="background:var(--success-light); border-color:var(--success);"><strong>Texto entregado</strong><div class="entrega-formateada">${formatearEntrega(ent.contenido_entrega)}</div><hr><div class="entrega-meta"><p><strong>Conceptos asimilados:</strong> ${esc((ent.conceptos_incorporados || []).join(", "))}</p><p><strong>Evidencia:</strong> ${esc(ent.evidencia_proceso || "")}</p></div></div>`;
    }
    const resEv = await fetch(`/api/docente/evidencias/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {cache:"no-store"});
    const ev = await resEv.json();
    if (!stillCurrent() || !divEnt || !resEv.ok) return;
    const textos = ev.evidencias || {};
    // El punto de partida, arriba y pegado al diálogo: es lo primero que el docente quiere leer.
    const pp = el("punto-partida-docente");
    if(pp) {
        pp.innerHTML = textos.produccion_inicial
            ? `<strong>✍️ Punto de partida</strong> <small class="text-muted">${esc(fechaCorta(textos.produccion_inicial_t))}</small><div style="white-space:pre-wrap;margin-top:6px;">${esc(textos.produccion_inicial)}</div>`
            : `<strong>✍️ Punto de partida:</strong> <span class="text-muted">todavía no lo escribió.</span>`;
        pp.style.display = "block";
    }
    const mecanismo = {
        produccion_previa: "Producción autónoma previa",
        pregunta_socratica: "Pregunta socrática inicial",
        exploracion_flexible: "Exploración flexible"
    }[ev.mecanismo] || ev.mecanismo;
    const evidenciaBox = (titulo, contenido, fecha) => contenido
        ? `<details open class="evidencia-etapa completa"><summary><strong>${esc(titulo)}</strong> <small>${esc(fechaCorta(fecha))}</small></summary><div style="white-space:pre-wrap;margin-top:10px;">${esc(contenido)}</div></details>`
        : `<div class="evidencia-etapa"><strong>${esc(titulo)}:</strong> <span class="text-muted">pendiente o no requerida.</span></div>`;
    const retenciones = (ev.retenciones || []).map(r => evidenciaBox(`Retención a ${r.dias} días`, r.contenido, r.t)).join("");
    const entregaTexto = ent.error ? "" : (ent.contenido_entrega || "");
    const filaMatriz = (momento, contenido, estado, sePide = true) => `<tr><td>${esc(momento)}</td><td>${estado ? '<span class="badge ok">Registrada</span>' : `<span class="text-muted">${sePide ? "Pendiente" : "No se pide en esta actividad"}</span>`}</td><td>${sePide || estado ? String(contenido || "").length : "—"}</td></tr>`;
    const etapaFinal = (titulo, contenido, fecha) => ev.recorrido_simple && !contenido
        ? `<div class="evidencia-etapa"><strong>${esc(titulo)}:</strong> <span class="text-muted">no se pide en esta actividad.</span></div>`
        : evidenciaBox(titulo, contenido, fecha);
    const matriz = `<div class="box" style="border-color:#6c5ce7;"><h3 style="color:#6c5ce7;">Matriz comparativa del aprendizaje</h3><div style="overflow-x:auto;"><table class="guia-table"><thead><tr><th>Momento</th><th>Estado</th><th>Caracteres</th></tr></thead><tbody>
        ${filaMatriz("Antes de la IA", textos.produccion_inicial, !!textos.produccion_inicial)}
        ${filaMatriz("Producción final", entregaTexto, !!entregaTexto)}
        ${filaMatriz("Reflexión metacognitiva", textos.reflexion_metacognitiva, !!textos.reflexion_metacognitiva, !ev.recorrido_simple)}
        ${filaMatriz("Transferencia sin IA", textos.comprobacion_posterior, !!textos.comprobacion_posterior, !ev.recorrido_simple)}
        ${(ev.retenciones || []).map(r => filaMatriz(`Retención ${r.dias} días`, r.contenido, r.completada)).join("")}
        </tbody></table></div></div>`;
    const dec = ev.declaracion || {};
    const declaracion = ev.requiere_declaracion ? evidenciaBox("Declaración de autoría y uso de IA", dec.confirmacion_autoria ? `Herramientas: ${dec.herramientas || ""}\nUsos: ${dec.usos || ""}\nDecisiones: ${dec.decisiones || ""}` : "", dec.t) : "";
    const hitoHTML = h => `<div class="hito-item"><span class="badge ${h.origen === "azar" ? "hito-azar" : "alumno"}">${h.origen === "azar" ? "Al azar (no lo eligió el estudiante)" : "Elegido por el estudiante"}</span> <strong>Intercambio ${esc(h.numero)}</strong>
        <div class="hito-texto"><strong>Estudiante: </strong>${esc(h.estudiante)}<div class="hito-respuesta"><strong>${h.respondio_docente ? "Respuesta (con intervención docente)" : "IA"}:</strong><div class="markdown-body">${DOMPurify.sanitize(marked.parse(String(h.respuesta || "")), cleanConfig)}</div></div></div>
        ${h.motivo ? `<div class="hito-motivo"><strong>Por qué es un hito: </strong>${esc(h.motivo)}</div>` : ""}</div>`;
    const hitos = ev.hitos
        ? `<div class="box hitos-docente"><h3>📍 Hitos del diálogo: por dónde empezar a leer</h3>
            <p class="text-muted">Confirmados el ${esc(String(ev.hitos.t || "").slice(0, 16).replace("T", " "))}, con ${esc(ev.hitos.intercambios)} intercambios.${ev.hitos.posteriores ? ` Después hubo ${esc(ev.hitos.posteriores)} más.` : ""} El diálogo completo está en «Recorrido de aprendizaje: Estudiante ↔ IA».</p>
            ${ev.hitos.lista.map(hitoHTML).join("")}
            ${(ev.hitos.aprendizaje || []).length ? `<div class="hito-item hitos-aprendizaje"><h4>Cómo aprendió, en sus palabras</h4>${ev.hitos.aprendizaje.map(a => `<strong>${esc(a.pregunta)}</strong><p class="hito-motivo">${esc(a.respuesta)}</p>`).join("")}</div>` : ""}</div>`
        : (ev.hitos_activos ? '<div class="evidencia-etapa"><strong>Hitos del diálogo:</strong> <span class="text-muted">el estudiante todavía no los marcó.</span></div>' : "");
    divEnt.insertAdjacentHTML("afterbegin", `<div class="alert info"><strong>Estrategia:</strong> ${esc(mecanismo)}</div>${hitos}${matriz}
        ${evidenciaBox("Punto de partida", textos.produccion_inicial, textos.produccion_inicial_t)}
        ${ev.requiere_fuentes ? evidenciaBox("Contrastación de fuentes", textos.fuentes_contrastadas, textos.fuentes_contrastadas_t) : ""}
        ${declaracion}
        ${etapaFinal("Reflexión metacognitiva", textos.reflexion_metacognitiva, textos.reflexion_metacognitiva_t)}
        ${etapaFinal("Comprobación posterior sin IA", textos.comprobacion_posterior, textos.comprobacion_posterior_t)}
        ${retenciones}`);
    aplicarValidacionDocente(ev.validacion_docente || {});
}

window.aplicarValidacionDocente = function(v) {
    if(el("val-defensa-oral")) el("val-defensa-oral").checked = !!v.defensa_oral;
    if(el("val-presencial")) el("val-presencial").checked = !!v.actividad_presencial;
    if(el("val-manuscrita")) el("val-manuscrita").checked = !!v.produccion_manuscrita;
    if(el("val-preguntas")) el("val-preguntas").checked = !!v.preguntas_comprobacion;
    if(el("val-correspondencia")) el("val-correspondencia").value = v.correspondencia || "sin_evaluar";
    if(el("val-observaciones")) el("val-observaciones").value = v.observaciones || "";
    if(el("val-estado")) el("val-estado").textContent = v.actualizado_en ? `Guardada: ${fechaCorta(v.actualizado_en)}` : "Sin validación registrada.";
}

window.guardarValidacionDocente = async function() {
    if(!window.alumnoActual) return alert("Seleccioná un estudiante.");
    const payload = {
        defensa_oral: !!el("val-defensa-oral")?.checked,
        actividad_presencial: !!el("val-presencial")?.checked,
        produccion_manuscrita: !!el("val-manuscrita")?.checked,
        preguntas_comprobacion: !!el("val-preguntas")?.checked,
        correspondencia: el("val-correspondencia")?.value || "sin_evaluar",
        observaciones: el("val-observaciones")?.value || ""
    };
    try {
        const res = await fetch(`/api/docente/validacion/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)});
        const data = await res.json();
        if(!res.ok) throw new Error(data.error || "No se pudo guardar la validación.");
        aplicarValidacionDocente(data.validacion || {});
        alert("Validación docente guardada.");
    } catch(e) { alert(e.message); }
}

async function handleAlumnoSelect(e) {
    window.alumnoActual = e.target.value;
    marcarFichaConAlumno();
    if(window.alumnoActual) actualizarURLDocente({tab: "supervision", alumno: window.alumnoActual, sessionId: "", replace: !!e.restaurando});
    const pChats = el('panel-chats'), pGrafico = el('panel-grafico'), pEntrega = el('panel-entrega-final');
    const btnPdf = el('btn-pdf'), titRep = el('titulo-reporte');
    el('panel-analisis').style.display = 'none'; el('panel-eventos').style.display = 'none';
    cargarJuicio();
    actualizarVisibilidadBotonBorrarAlumno();

    if (window.alumnoActual) { noLeidos.delete(window.alumnoActual); renderRadar(); }
    if (!window.alumnoActual) {
        if(pChats) pChats.style.display = 'none'; if(pGrafico) pGrafico.style.display = 'none';
        if(pEntrega) pEntrega.style.display = 'none'; if(btnPdf) btnPdf.style.display = 'none';
        const ficha = el("ficha-alumno-nav"); if(ficha) ficha.style.display = 'none';
        const pCoeval = el("panel-evaluacion-coeval"); if(pCoeval) pCoeval.style.display = 'none';
        actualizarURLDocente({tab: "supervision", alumno: "", sessionId: ""});
        const selCaso = el("caso-alumno-select");
        if(selCaso) { selCaso.innerHTML = '<option value="">Seleccioná un estudiante...</option>'; selCaso.disabled = true; }
        return;
    }

    if(pChats) pChats.style.display = 'grid'; if(pGrafico) pGrafico.style.display = 'block';
    if(pEntrega) pEntrega.style.display = 'block'; if(btnPdf) btnPdf.style.display = 'inline-block';
    if(titRep) { titRep.style.display = 'block'; titRep.textContent = `Reporte Pedagógico: ${window.alumnoActual}`; }

    try {
        const ctx = await cargarContextosAlumno(window.alumnoActual);
        actualizarURLDocente({tab: "supervision", alumno: window.alumnoActual, sessionId: el("caso-alumno-select")?.value || "", replace: !!e.restaurando});
        actualizarFichaAlumnoNav();
        if(!ctx) {
            limpiarChats();
            const divEnt = el('info-entrega');
            if(divEnt) divEnt.innerHTML = `<div class="alert info">Este estudiante no tiene casos disponibles.</div>`;
            return;
        }
        await cargarPanelAlumnoActual();
    } catch(err) { console.error(err); }
}

let eventosFicha = [];

async function cargarEventos(alumno_id) {
    const panel = el('panel-eventos'), lista = el('lista-eventos');
    if(!panel || !lista) return;
    panel.style.display = 'block'; lista.innerHTML = '<em>Cargando eventos...</em>';
    try {
        const res = await fetch(`/api/docente/eventos/${encodeURIComponent(alumno_id)}${qsCasoAlumno()}`);
        const eventos = await res.json();
        if (window.alumnoActual !== alumno_id) return;
        eventosFicha = eventos;
        pintarEventos();
    } catch(e) { lista.innerHTML = '<em>Error al cargar eventos.</em>'; }
}

window.pintarEventos = function() {
    const lista = el('lista-eventos');
    if(!lista) return;
    const esConexion = ev => /_(des)?conectado$/i.test(ev.tipo || "");
    const ver = !!el("ver-conexiones")?.checked;
    const visibles = eventosFicha.filter(ev => ver || !esConexion(ev));
    const ocultos = eventosFicha.length - visibles.length;
    const filas = visibles.map(ev => {
        const date = new Date(ev.t).toLocaleString('es-AR', {hour12: false});
        const tipo = String(ev.tipo || "");
        let color = ev.clasificacion_automatica ? "#777" : (tipo.includes("ALERTA") ? "var(--danger)" : (tipo.includes("EVALUACION") ? "var(--success)" : "var(--primary)"));
        const nombre = tipo.replace(/_/g, " ").toLowerCase();
        return `<div class="ficha-evento" style="border-left-color:${color};"><span class="text-muted">${date} · ${esc(ev.actor)} · ${esc(nombre)}</span><br>${esc(ev.detalle)}</div>`;
    }).join('');
    const vacio = eventosFicha.length ? "Solo hay conexiones y desconexiones." : "No hay eventos.";
    lista.innerHTML = (filas || `<em class="text-muted">${vacio}</em>`)
        + (ocultos ? `<p class="text-muted evid-nota">${ocultos === 1 ? "Hay 1 conexión o desconexión sin mostrar." : `Hay ${ocultos} conexiones y desconexiones sin mostrar.`}</p>` : "");
}

window.analizarAlumno = async function() {
    if(!window.alumnoActual) return alert("Seleccioná un estudiante");
    const foco = el("analisis-foco")?.value.trim() || "";
    const btn = el("btn-analizar"), panel = el("panel-analisis"), contenido = el("analisis-contenido");
    btn.textContent = "⏳ Analizando..."; btn.disabled = true; panel.style.display = "block";
    contenido.innerHTML = "<em>Procesando historial...</em>";
    try {
        const sep = qsCasoAlumno() ? "&" : "?";
        const res = await fetch(`/api/docente/analizar/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}${sep}foco=${encodeURIComponent(foco)}`);
        const data = await res.json();
        if (!res.ok || data.error) throw new Error(data.error || "No se pudo analizar el historial.");
        const lista = (titulo, items, clase = "") => {
            if (!Array.isArray(items) || !items.length) return "";
            return `<div class="diagnostico-bloque ${clase}"><strong>${titulo}</strong><ul>${items.map(item => `<li>${esc(item)}</li>`).join("")}</ul></div>`;
        };
        const botonesIntervencion = (titulo, items) => {
            if (!Array.isArray(items) || !items.length) return "";
            let out = `<div class="diagnostico-bloque"><strong>${titulo}</strong>`;
            items.forEach(sug => {
                const seguro = String(sug || "").replace(/'/g, "&#39;");
                out += `<button type="button" class="ghost diagnostico-accion" data-security-action="sugerencia" data-security-value="${esc(sug).replaceAll(String.fromCharCode(34), '&quot;')}">${esc(sug)}</button>`;
            });
            return out + "</div>";
        };
        let html = `
            <div class="resumen-grid-v3" style="margin-top:0;">
                <div class="resumen-card-v3"><small>Trabajo observable</small><strong>${esc(data.actitud || "")}</strong></div>
            </div>
            <div class="alert info diagnostico-evidencia" style="margin-top:1rem;"><strong>Evidencia:</strong> ${esc(data.evidencia_elaboracion || "")}</div>
            <div class="diagnostico-bloque principal"><strong>Diagnóstico:</strong><p>${esc(data.diagnostico || "")}</p></div>
            ${lista("Evidencias concretas", data.evidencias_concretas)}
            ${lista("Hipótesis docente", data.hipotesis_docente)}
            ${botonesIntervencion("Preguntas para seguir la interacción", data.preguntas_intervencion)}
            ${lista("Siguientes pasos", data.siguientes_pasos)}
            ${lista("Alertas para mirar", data.alertas_docente, "alertas")}
            ${botonesIntervencion("Mensajes sugeridos", data.sugerencias)}
        `;
        contenido.innerHTML = html;
    } catch (e) { contenido.innerHTML = `<span class="text-danger">Error: ${esc(e.message)}</span>`; } 
    finally { btn.textContent = "✨ Analizar Historial"; btn.disabled = false; }
}

function renderJuicio(mensajes) {
    const cont = el("juicio-mensajes");
    if (!cont) return;
    if (!mensajes || !mensajes.length) {
        cont.innerHTML = '<p class="text-muted" style="margin:0; font-size:.85rem;">Todavía no hay diálogo. Preguntá por una evidencia o planteá tu lectura para contrastarla.</p>';
        return;
    }
    cont.innerHTML = mensajes.map(m => {
        const docente = m.rol === "docente";
        return `<div style="align-self:${docente ? "flex-end" : "flex-start"}; max-width:85%; padding:8px 12px; border-radius:12px; background:${docente ? "#e9e6ff" : "#fff"}; border:1px solid ${docente ? "#c9c2f7" : "#e3e0f5"}; white-space:pre-wrap; font-size:.93rem;"><small class="text-muted" style="display:block; font-size:.72rem;">${docente ? esc(m.docente || "Docente") : "IA"} · ${esc(String(m.t || "").replace("T", " ").slice(0, 16))}</small>${esc(m.mensaje)}</div>`;
    }).join("");
    cont.scrollTop = cont.scrollHeight;
}

window.cargarJuicio = async function() {
    const panel = el("panel-juicio");
    if (!panel) return;
    if (!window.alumnoActual) { panel.style.display = "none"; return; }
    panel.style.display = "block";
    try {
        const res = await fetch(`/api/docente/juicio/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {cache: "no-store"});
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "No se pudo cargar el diálogo");
        renderJuicio(data.mensajes);
    } catch (e) { const c = el("juicio-mensajes"); if (c) c.innerHTML = `<span class="text-danger">${esc(e.message)}</span>`; }
};

window.enviarJuicio = async function() {
    const input = el("juicio-input"), btn = el("btn-juicio");
    const mensaje = (input?.value || "").trim();
    if (!window.alumnoActual) return alert("Seleccioná un estudiante");
    if (!mensaje) return;
    btn.disabled = true; btn.textContent = "⏳";
    try {
        const res = await fetch(`/api/docente/juicio/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {
            method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({mensaje})
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "No se pudo consultar a la IA");
        input.value = "";
        renderJuicio(data.mensajes);
    } catch (e) { alert(e.message); }
    finally { btn.disabled = false; btn.textContent = "Preguntar"; }
};

window.reiniciarJuicio = async function() {
    if (!window.alumnoActual) return;
    if (!confirm("¿Borrar este diálogo con la IA? Las evaluaciones y devoluciones no se tocan.")) return;
    const res = await fetch(`/api/docente/juicio/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {method: "DELETE"});
    if (res.ok) renderJuicio([]); else alert("No se pudo reiniciar el diálogo.");
};

window.analizarChatGrupal = async function() {
    const btn = el("btn-analizar-grupal"), divRes = el("resultado-grupal");
    btn.disabled = true; btn.textContent = "⏳ Analizando..."; divRes.style.display = "block"; divRes.innerHTML = "<em>Procesando...</em>";
    try {
        const res = await fetch('/api/docente/analizar_grupal' + qsSesionActiva()); const data = await res.json();
        if (!res.ok || data.error) throw new Error(data.error || "No se pudo analizar el debate.");
        const lista = (xs) => (Array.isArray(xs) ? xs : []).map(x => `<li>${esc(String(x))}</li>`).join('');
        const p = data.participacion || {};
        const conteo = `${Number(p.participantes) || 0} participante(s) · ${Number(p.mensajes) || 0} mensaje(s) analizados`;
        divRes.innerHTML = `<h3 style="margin-top:0; color:var(--warning);">📊 Radiografía del Debate</h3><p><strong>Participación:</strong> ${conteo}${p.descripcion ? `<br>${esc(p.descripcion)}` : ""}</p><div class="comunicacion-2col"><div><strong>📌 Temas:</strong><ul>${lista(data.temas)}</ul></div><div><strong>❓ Dudas:</strong><ul>${lista(data.dudas)}</ul></div></div><div style="background:var(--ia); color:white; padding:12px; border-radius:var(--radius-sm); margin-top:15px;"><strong>💡 Sugerencias:</strong><ul>${lista(data.sugerencias_docente)}</ul></div>`;
    } catch (e) { divRes.textContent = `Error: ${e.message}`; } finally { btn.disabled = false; btn.textContent = "🧠 Sintetizar Debate con IA"; }
}

// ==========================================
// CHAT SENDERS
// ==========================================
window.sendDocente = function() { 
    const i = el("msg-docente"); const msg = i.value.trim(); 
    if (!msg || !window.alumnoActual) return;
    const sessionId = el("caso-alumno-select")?.value || window.casoAlumnoActual?.session_id || "";
    socket.emit("chat_docente", {alumno_id: window.alumnoActual, message: msg, session_id: sessionId});
    i.value = ""; i.focus(); 
}
window.sendModoDios = function() {
    const i = el("msg-dios"); const msg = i.value.trim();
    if (!msg || !window.alumnoActual) return;
    const sessionId = el("caso-alumno-select")?.value || window.casoAlumnoActual?.session_id || "";
    socket.emit("chat_docente_como_ia", {alumno_id: window.alumnoActual, message: msg, session_id: sessionId}, (ack) => {
        if (ack && ack.ok) { i.value = ""; i.focus(); }
        else pintar(el("chat-ia"), "Sistema", (ack && ack.error) || "No se pudo enviar la respuesta como IA.");
    });
}

// Módulo optativo «responder como IA»: estado por actividad, prendido/apagado y blanqueo.
window.comoIASessionId = null;
window.actualizarComoIA = function(cfg, sessionId) {
    window.comoIASessionId = sessionId || window.comoIASessionId;
    cfg = cfg || {activo: false, revelado: false};
    const chk = el("como-ia-activo"); if (chk) chk.checked = !!cfg.activo;
    const inputs = el("como-ia-inputs"); if (inputs) inputs.style.display = cfg.activo ? "" : "none";
    const detalle = el("como-ia-detalle"); if (detalle && cfg.activo) detalle.open = true;  // prendido, se ve
    const btn = el("btn-como-ia-revelar"); if (btn) btn.disabled = !!cfg.revelado;
    const estado = el("como-ia-estado");
    if (estado) estado.textContent = cfg.revelado
        ? "Blanqueado: los estudiantes ven marcadas con 🎭 las respuestas que escribiste como IA."
        : (cfg.activo ? "Prendido: los estudiantes ven el aviso general; tus respuestas les llegan como de la IA y acá aparecen marcadas con 🎭."
                      : "Apagado. Al prenderlo, cada estudiante de la actividad ve un aviso de que podés responder en lugar de la IA, sin saber cuándo.");
}
window.guardarComoIA = async function(cambios) {
    if (!window.comoIASessionId) return alert("Elegí primero un estudiante de la actividad.");
    const res = await fetch(`/api/docente/como_ia/${encodeURIComponent(window.comoIASessionId)}`, {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(cambios)});
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { alert(data.error || "No se pudo guardar."); return; }
    actualizarComoIA(data);
}
window.revelarComoIA = function() {
    if (confirm("¿Mostrar a los estudiantes de esta actividad qué respuestas escribiste como IA? No se puede deshacer.")) guardarComoIA({revelado: true});
}
window.enviarGrupal = function() { 
    const i = el("msg-grupal"); if(!i.value.trim()) return; 
    socket.emit("chat_grupal", {message: i.value.trim()}); i.value = ""; i.focus(); 
}
window.borrarMensajeGrupal = function(id) { if(confirm("¿Eliminar este mensaje?")) socket.emit("borrar_mensaje_grupal", {id: id}); }
window.usarSugerencia = function(txt) { el("msg-docente").value = txt; irASeccionAlumno("panel-chats"); el("msg-docente").focus(); }

// Preguntas para empezar el juicio: llevan a mirar el registro, no a pedir un veredicto.
const PREGUNTAS_JUICIO = [
    "¿Qué pasajes del registro muestran cómo llegó a su decisión?",
    "¿En qué momento cambió de posición y por qué?",
    "¿De qué criterios no aparece nada en el registro?",
    "¿Qué le preguntaría para comprobar que lo comprende?"
];
function pintarPreguntasJuicio(criterios) {
    const caja = el("juicio-sugeridas");
    if(!caja?.querySelector) return;
    caja.style.display = "";
    caja.querySelector(".juicio-botones").innerHTML = PREGUNTAS_JUICIO.map(p => `<button type="button" class="ghost" data-security-action="pregunta" data-security-value="${esc(p)}">${esc(p)}</button>`).join("");
    const lista = el("juicio-criterio");
    lista.innerHTML = '<option value="">Preguntar por un criterio…</option>' + criterios.map(c => `<option>${esc(c)}</option>`).join("");
    lista.onchange = () => { if(lista.value) usarPreguntaJuicio(`¿Qué pasajes del registro hablan de «${lista.value}» y qué convendría comprobar?`); lista.value = ""; };
}
window.usarPreguntaJuicio = function(texto) {
    const campo = el("juicio-input");
    if(!campo) return;
    campo.value = texto; campo.focus();
}

// ---- Criterios y pesos al armar el caso: se escriben en la rúbrica con un formato que la aplicación lee.
function rubricaDesdeCriterios(filas) {
    const limpias = filas.map(f => ({ nombre: String(f.nombre || "").replace(/:/g, " -").replace(/\s+/g, " ").trim(),
        descripcion: String(f.descripcion || "").replace(/\s+/g, " ").trim(), peso: String(f.peso ?? "").trim() }))
        .filter(f => f.nombre || f.descripcion || f.peso);
    if (limpias.length < 3) return { error: "Hacen falta al menos tres criterios." };
    if (limpias.some(f => f.nombre.length < 3)) return { error: "Cada criterio necesita un nombre." };
    if (limpias.some(f => f.nombre.length > 68)) return { error: "El nombre de cada criterio puede tener hasta 68 caracteres." };
    if (new Set(limpias.map(f => f.nombre.toLowerCase())).size !== limpias.length) return { error: "Hay dos criterios con el mismo nombre." };
    if (limpias.some(f => /^(total|puntaje|puntaje total|escala)$/i.test(f.nombre))) return { error: "«Total», «Puntaje» y «Escala» no pueden ser nombres de criterios." };
    const conPeso = limpias.filter(f => f.peso !== "");
    if (conPeso.length && conPeso.length !== limpias.length) return { error: "Poné el peso en todos los criterios, o en ninguno." };
    if (conPeso.length) {
        if (conPeso.some(f => !/^\d{1,3}$/.test(f.peso) || Number(f.peso) < 1)) return { error: "Cada peso es un número entero mayor que cero." };
        const suma = conPeso.reduce((a, f) => a + Number(f.peso), 0);
        if (suma !== 100) return { error: `Los pesos suman ${suma}; tienen que sumar 100.` };
    }
    // Sin «qué evalúa» se repite el nombre: así todos los renglones tienen la misma forma y el cuadro no lo muestra dos veces.
    return { texto: limpias.map(f => `- ${f.nombre}${f.peso !== "" ? ` (peso ${f.peso})` : ""}: ${f.descripcion || f.nombre}`).join("\n") };
}

// Lee lo que ya está en la rúbrica. Los pesos expresados en puntos se muestran como porcentaje.
function criteriosParaEditar(criterios) {
    const conPeso = criterios.length && criterios.every(c => c.peso), total = conPeso ? criterios.reduce((a, c) => a + c.peso, 0) : 0;
    let resto = 100;
    return criterios.map((c, i) => {
        let peso = "";
        if (conPeso) { peso = i === criterios.length - 1 ? resto : Math.round(c.peso * 100 / total); resto -= peso; }
        const descripcion = c.descripcion === c.nombre || /^\d+ de \d+ puntos$/.test(c.descripcion || "") ? "" : (c.descripcion || "");
        return { nombre: c.nombre, descripcion, peso };
    });
}

function criteriosDeTexto(texto) {
    return String(texto || "").split("\n").map(l => l.match(/^\s*[-•*]\s*(.+?)(?:\s*\(\s*peso\s*(\d{1,3})\s*\))?\s*:\s*(\S.*)$/i))
        .filter(Boolean).map(m => ({ nombre: m[1], descripcion: m[3], peso: m[2] ? Number(m[2]) : 0 }));
}

function filaCriterio(c = {}) {
    const fila = document.createElement("div");
    fila.className = "criterio-fila";
    fila.innerHTML = `<input type="text" data-campo="nombre" aria-label="Nombre del criterio" placeholder="Criterio" maxlength="68">`
        + `<input type="text" data-campo="descripcion" aria-label="Qué evalúa" placeholder="Qué evalúa">`
        + `<input type="number" data-campo="peso" aria-label="Peso en porcentaje" placeholder="Peso %" min="1" max="100">`
        + `<button type="button" class="ghost" aria-label="Quitar criterio">✖</button>`;
    fila.querySelectorAll("input").forEach(i => { i.value = c[i.dataset.campo] ?? ""; i.addEventListener("input", sumarPesos); });
    fila.querySelector("button").addEventListener("click", () => { fila.remove(); sumarPesos(); });
    return fila;
}
function leerFilasCriterio() {
    return [...document.querySelectorAll("#editor-criterios-filas .criterio-fila")].map(f => Object.fromEntries([...f.querySelectorAll("input")].map(i => [i.dataset.campo, i.value])));
}
function sumarPesos() {
    const pesos = leerFilasCriterio().map(f => String(f.peso).trim()).filter(Boolean);
    const aviso = el("editor-criterios-aviso");
    if (aviso) aviso.textContent = pesos.length ? `Los pesos suman ${pesos.reduce((a, p) => a + (Number(p) || 0), 0)} de 100.` : "Sin pesos: todos los criterios valen lo mismo.";
}
function iniciarEditorCriterios() {
    const editor = el("editor-criterios"), rubrica = el("caso_rubrica");
    if (!editor?.addEventListener || !rubrica) return;
    const original = rubrica.value;
    editor.addEventListener("toggle", () => {
        if (!editor.open) return;
        let guardados = [];
        try { guardados = JSON.parse(editor.dataset.criterios || "[]"); } catch (e) {}
        const actuales = rubrica.value === original ? guardados : criteriosDeTexto(rubrica.value);
        const filas = actuales.length ? criteriosParaEditar(actuales) : [{}, {}, {}];
        el("editor-criterios-filas").replaceChildren(...filas.map(filaCriterio));
        sumarPesos();
    });
    el("btn-criterio-nuevo").addEventListener("click", () => { el("editor-criterios-filas").append(filaCriterio()); sumarPesos(); });
    el("btn-criterio-aplicar").addEventListener("click", () => {
        const aviso = el("editor-criterios-aviso"), r = rubricaDesdeCriterios(leerFilasCriterio());
        if (r.error) { aviso.textContent = r.error; return; }
        if (rubrica.value.trim() && rubrica.value.trim() !== r.texto && !confirm("Esto reemplaza el texto actual de la rúbrica. ¿Seguir?")) return;
        rubrica.value = r.texto;
        aviso.textContent = "Listo: revisá la rúbrica y tocá «Guardar Caso». Si ya hay evaluaciones con este caso, cambiar los nombres deja sus puntajes sin correspondencia.";
    });
}

// ==========================================
// SESIONES Y CASOS
// ==========================================
window.nuevoCaso = function() {
    ['caso_id','caso_titulo','caso_eje','caso_descripcion','caso_consigna','caso_preguntas','caso_prompt_ia','caso_rubrica'].forEach(id => el(id).value = '');
    const editor = el('editor-criterios');
    if (editor) { editor.open = false; editor.dataset.criterios = '[]'; }
    el('caso_titulo').focus();
}

window.actualizarAyudaMecanismoEDID = function() {
    const select = el("mecanismo-edid"), ayuda = el("mecanismo-ayuda");
    if(!select || !ayuda) return;
    const textos = {
        produccion_previa: "El estudiante deja una línea de base sin IA. Luego conversa con el tutor, entrega, reflexiona y resuelve una comprobación posterior sin asistencia.",
        pregunta_socratica: "La IA inicia automáticamente con una sola pregunta. Tras la entrega, se pausa hasta que el estudiante complete reflexión y transferencia sin asistencia.",
        exploracion_flexible: "No se imponen bloqueos entre etapas. El docente decide cuándo usar las evidencias, la tutoría y la entrega según el propósito de la actividad."
    };
    ayuda.textContent = textos[select.value] || "";
}

window.aplicarMecanismoSesionActiva = function(sesion) {
    if(!sesion || !sesion.id) return;
    if(el("mecanismo-session-id")) el("mecanismo-session-id").value = sesion.id;
    if(el("mecanismo-edid")) el("mecanismo-edid").value = sesion.mecanismo_edid || "pregunta_socratica";
    if(el("requiere-fuentes")) el("requiere-fuentes").checked = !!sesion.requiere_fuentes;
    if(el("requiere-declaracion")) el("requiere-declaracion").checked = !!sesion.requiere_declaracion;
    if(el("analizar-diversidad")) el("analizar-diversidad").checked = !!sesion.analizar_diversidad;
    if(el("retencion-dias")) el("retencion-dias").value = sesion.retencion_dias || "";
    if(el("objetivos-aprendizaje")) el("objetivos-aprendizaje").value = sesion.objetivos_aprendizaje || "";
    if(el("reglas-ia")) el("reglas-ia").value = sesion.reglas_ia || "";
    if(el("criterios-aprendizaje")) el("criterios-aprendizaje").value = sesion.criterios_aprendizaje || "";
    let diseno = sesion.diseno_actividad || {};
    if(typeof diseno === "string") { try { diseno = JSON.parse(diseno); } catch(e) { diseno = {}; } }
    ["contexto","decision","evidencia","alternativas","singularidad","hitos","sugerir_puntaje"].forEach(k => { if(el(`diseno-${k}`)) el(`diseno-${k}`).checked = !!diseno[k]; });
    if(el("diseno-momento_puntaje")) el("diseno-momento_puntaje").value = diseno.momento_puntaje === "durante" ? "durante" : "despues";
    if(el("reglas-estudiante")) el("reglas-estudiante").value = diseno.reglas_estudiante || "";
    if(el("exportar-investigacion")) el("exportar-investigacion").href = `/docente/exportar_investigacion.csv?session_id=${encodeURIComponent(sesion.id)}`;
    actualizarAyudaMecanismoEDID();
}

window.guardarMecanismoEDID = async function() {
    const sessionId = el("mecanismo-session-id")?.value;
    const mecanismo = el("mecanismo-edid")?.value;
    if(!sessionId) return alert("No hay una sesión activa seleccionada.");
    try {
        const res = await fetch("/api/docente/mecanismo_edid", {
            method: "POST", headers: {"Content-Type":"application/json"},
            body: JSON.stringify({
                session_id: sessionId, mecanismo,
                requiere_fuentes: !!el("requiere-fuentes")?.checked,
                requiere_declaracion: !!el("requiere-declaracion")?.checked,
                analizar_diversidad: !!el("analizar-diversidad")?.checked,
                retencion_dias: el("retencion-dias")?.value || "",
                objetivos_aprendizaje: el("objetivos-aprendizaje")?.value || "",
                reglas_ia: el("reglas-ia")?.value || "",
                criterios_aprendizaje: el("criterios-aprendizaje")?.value || "",
                diseno_actividad: Object.assign(
                    Object.fromEntries(["contexto","decision","evidencia","alternativas","singularidad","hitos","sugerir_puntaje"].map(k => [k, !!el(`diseno-${k}`)?.checked])),
                    {reglas_estudiante: (el("reglas-estudiante")?.value || "").trim()},
                    el("diseno-momento_puntaje") ? {momento_puntaje: el("diseno-momento_puntaje").value} : {})
            })
        });
        const data = await res.json().catch(() => ({}));
        if(!res.ok) throw new Error(data.error || "No se pudo guardar la estrategia.");
        alert("Estrategia pedagógica y mecanismos de evidencia guardados para la sesión activa.");
        await cargarDiversidadColectiva();
    } catch(e) { alert(e.message); }
}

window.cargarDiversidadColectiva = async function() {
    const cont = el("resultado-diversidad"), sessionId = el("mecanismo-session-id")?.value;
    if(!cont || !sessionId) return;
    cont.innerHTML = '<em>Calculando indicador...</em>';
    try {
        const res = await fetch(`/api/docente/diversidad?session_id=${encodeURIComponent(sessionId)}`, {cache:"no-store"});
        const data = await res.json();
        if(!res.ok) throw new Error(data.error || "No se pudo analizar la diversidad.");
        if(!data.habilitado || !data.suficiente) {
            cont.innerHTML = `<div class="alert info">${esc(data.mensaje || "Indicador no disponible.")}</div>`;
            return;
        }
        const par = data.par_mas_similar || {};
        cont.innerHTML = `<div class="resumen-grid-v3" style="margin-top:0;">
            <div class="resumen-card-v3"><strong>${esc(data.cantidad)}</strong><small>Entregas comparadas</small></div>
            <div class="resumen-card-v3"><strong>${Math.round((data.diversidad_indice || 0)*100)}%</strong><small>Índice exploratorio de diversidad</small></div>
            <div class="resumen-card-v3"><strong>${esc(data.diversidad_nivel)}</strong><small>Nivel de diversidad</small></div>
        </div><p><strong>Mayor coincidencia:</strong> ${esc(par.alumno_a || "—")} / ${esc(par.alumno_b || "—")} · ${Math.round((par.similitud || 0)*100)}%</p>
        <p class="text-muted">${esc(data.metodo || "")}</p>`;
    } catch(e) { cont.innerHTML = `<div class="alert danger">${esc(e.message)}</div>`; }
}

// ==========================================
// VISTA DEL PANEL (básica / avanzada): solo muestra u oculta secciones
// ==========================================
window.elegirVistaPanel = async function(vista, cerrar = false) {
    document.body.classList.remove("vista-basica", "vista-avanzada");
    document.body.classList.add(`vista-${vista}`);
    document.querySelectorAll(".vista-panel button[data-vista]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.vista === vista)));
    if (cerrar) el("dialogo-vista")?.close();
    mostrarFicha(window.fichaSeccion);
    try { await fetch("/api/docente/vista", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({vista})}); }
    catch (e) { console.error(e); }
};

window.abrirExplicacionVista = function() {
    const d = el("dialogo-vista");
    if (d && typeof d.showModal === "function") d.showModal();
};

document.addEventListener("DOMContentLoaded", () => {
    const d = el("dialogo-vista");
    if (d && d.dataset.abrir === "1") abrirExplicacionVista();
});

// ==========================================
// BIBLIOGRAFÍA DE MARCO (por actividad)
// ==========================================
function pintarBibliografia(documentos, maximo) {
    const cont = el("bibliografia-lista"); if (!cont) return;
    if (!documentos.length) { cont.innerHTML = '<p class="text-muted" style="margin:0;">Todavía no hay textos en esta actividad.</p>'; return; }
    const filas = documentos.map(d => `<li style="margin-bottom:6px;"><strong>${esc(d.titulo)}</strong>${d.autor ? ` — ${esc(d.autor)}` : ""}
        <small class="text-muted">· ${esc(d.nombre_archivo)} · ${Math.round((d.caracteres || 0) / 1000)} mil caracteres · ${d.fragmentos} fragmentos</small>
        <button type="button" class="ghost" style="padding:2px 8px;font-size:12px;color:var(--danger);border-color:var(--danger);" data-security-action="borrar-bibliografia" data-security-value="${Number(d.id)}">Quitar</button></li>`).join("");
    cont.innerHTML = `<ul style="margin:0;padding-left:18px;">${filas}</ul><small class="text-muted">${documentos.length} de ${maximo} textos.</small>`;
}

window.cargarBibliografia = async function() {
    const sid = el("mecanismo-session-id")?.value; if (!sid || !el("bibliografia-lista")) return;
    try {
        const res = await fetch(`/api/docente/bibliografia?session_id=${encodeURIComponent(sid)}`, {cache: "no-store"});
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "No se pudo cargar la bibliografía.");
        pintarBibliografia(data.documentos || [], data.max_documentos || 20);
    } catch (e) { el("bibliografia-lista").textContent = e.message; }
};

window.subirBibliografia = async function(ev) {
    ev.preventDefault();
    const sid = el("mecanismo-session-id")?.value, archivo = el("bibliografia-archivo")?.files?.[0];
    const estado = el("bibliografia-estado"), boton = el("bibliografia-boton");
    if (!sid || !archivo) return;
    const datos = new FormData();
    datos.append("session_id", sid); datos.append("archivo", archivo);
    datos.append("titulo", el("bibliografia-titulo").value); datos.append("autor", el("bibliografia-autor").value);
    boton.disabled = true; estado.textContent = "Subiendo y leyendo el texto…";
    try {
        const res = await fetch("/api/docente/bibliografia", {method: "POST", body: datos});
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || (res.status === 413 ? "El archivo supera los 8 MB." : "No se pudo subir el texto."));
        el("bibliografia-form").reset();
        estado.textContent = "Texto sumado. La IA ya puede usarlo en esta actividad.";
        pintarBibliografia(data.documentos || [], 20);
    } catch (e) { estado.textContent = e.message; }
    finally { boton.disabled = false; }
};

window.borrarBibliografia = async function(id) {
    if (!confirm("¿Quitar este texto de la bibliografía de la actividad? La IA dejará de usarlo.")) return;
    try {
        const res = await fetch(`/api/docente/bibliografia/${encodeURIComponent(id)}`, {method: "DELETE"});
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || "No se pudo quitar el texto.");
        el("bibliografia-estado").textContent = "Texto quitado.";
        pintarBibliografia(data.documentos || [], 20);
    } catch (e) { alert("Error: " + e.message); }
};

window.copiarEnlaceInvitacion = async function() {
    const campo = el("enlace-invitacion-texto"); if (!campo?.value) return;
    try { await navigator.clipboard.writeText(campo.value); el("codigo-estado-docente").textContent = "Enlace copiado."; }
    catch (e) { campo.select(); document.execCommand("copy"); }
};

window.cargarCodigoAcceso = async function() {
    const sid = el("mecanismo-session-id")?.value;
    if(!sid || !el("codigo-acceso-docente")) return;
    try {
        const res = await fetch(`/api/docente/codigo_acceso?session_id=${encodeURIComponent(sid)}`, {cache:"no-store"});
        const data = await res.json();
        if(!res.ok) throw new Error(data.error || "No se pudo cargar el acceso.");
        el("codigo-acceso-docente").value = data.codigo_acceso || "";
        el("codigo-expira-docente").value = (data.codigo_expira_en || "").slice(0,16);
        el("codigo-cupo-docente").value = data.codigo_max_participantes || 0;
        el("codigo-habilitado-docente").checked = !!data.codigo_habilitado;
        el("codigo-estado-docente").textContent = `${data.participantes || 0} participante(s) registrado(s).`;
        // El enlace de invitación solo se muestra con un código guardado y habilitado.
        const caja = el("enlace-invitacion-docente");
        if (caja) {
            const listo = !!(data.codigo_habilitado && data.codigo_acceso);
            caja.style.display = listo ? "block" : "none";
            if (listo) el("enlace-invitacion-texto").value = `${location.origin}/unirse/${encodeURIComponent(data.codigo_acceso)}`;
        }
    } catch(e) { el("codigo-estado-docente").textContent = e.message; }
}

window.guardarCodigoAcceso = async function() {
    const sid = el("mecanismo-session-id")?.value;
    if(!sid) return alert("No hay una sesión seleccionada.");
    try {
        const res = await fetch("/api/docente/codigo_acceso", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({
            session_id:sid, code:el("codigo-acceso-docente")?.value || "",
            enabled:!!el("codigo-habilitado-docente")?.checked,
            expires:el("codigo-expira-docente")?.value || "",
            max_participants:Number(el("codigo-cupo-docente")?.value || 0)
        })});
        const data = await res.json();
        if(!res.ok) throw new Error(data.error || "No se pudo guardar el código.");
        await cargarCodigoAcceso();
        alert("Configuración de acceso guardada.");
    } catch(e) { alert(e.message); }
}

window.regenerarCodigoAcceso = function() {
    if(!confirm("El código anterior dejará de habilitar nuevas altas cuando guardes. ¿Continuar?")) return;
    el("codigo-acceso-docente").value = "";
    guardarCodigoAcceso();
}

window.cargarMetricasEDID = async function() {
    const sid = el("mecanismo-session-id")?.value, cont = el("metricas-edid");
    if(!sid || !cont) return;
    try {
        const res = await fetch(`/api/docente/metricas_edid?session_id=${encodeURIComponent(sid)}`, {cache:"no-store"});
        const data = await res.json();
        if(!res.ok) throw new Error(data.error || "No se pudieron cargar los indicadores.");
        const labels = {produccion_inicial:"Punto de partida",entrega_final:"Entrega",reflexion:"Reflexión",transferencia:"Transferencia",fuentes:"Fuentes",autoria:"Autoría",validacion_docente:"Validación docente",feedback:"Valoración"};
        cont.innerHTML = `<p><strong>${data.total_alumnos}</strong> estudiante(s) en la sesión.</p><div class="resumen-grid-v3">${Object.entries(data.conteos || {}).map(([k,v])=>`<div class="resumen-card-v3"><strong>${v} <small>(${data.tasas[k]}%)</small></strong><small>${esc(labels[k] || k)}</small></div>`).join("")}</div><p class="text-muted">Valoraciones promedio (1–5): claridad ${data.promedios_feedback.claridad}; utilidad ${data.promedios_feedback.utilidad}; autonomía ${data.promedios_feedback.autonomia}.</p>`;
    } catch(e) { cont.innerHTML = `<div class="alert danger">${esc(e.message)}</div>`; }
}

window.cargarDocentesActividad = async function() {
    const lista = el("lista-docentes-actividad"), admin = el("docentes-actividad-admin"), estado = el("docentes-actividad-estado");
    if (!lista) return;
    try {
        const res = await fetch(`/api/docente/actividad_docentes${qsSesionActiva()}`, {cache: "no-store"});
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "No se pudo cargar");
        const etiqueta = {responsable: "Responsable", codocente: "Codocente"};
        lista.innerHTML = (data.docentes || []).map(d => `<li>${esc(d.email)} <span class="badge">${etiqueta[d.permiso] || esc(d.permiso)}</span>` +
            (data.puede_administrar && d.permiso === "codocente" ? ` <button type="button" class="ghost" data-security-action="quitar-codocente" data-security-value="${Number(d.docente_id)}">Quitar</button>` : "") + `</li>`).join("")
            || '<li class="text-muted">Sin docentes asignados. Solo un administrador puede ver esta actividad.</li>';
        if (admin) admin.style.display = data.puede_administrar ? "flex" : "none";
        if (estado) estado.textContent = "";
    } catch (e) { lista.innerHTML = `<li class="text-muted">${esc(e.message)}</li>`; }
};

window.agregarCodocente = async function() {
    const correo = (el("docente-nuevo-correo")?.value || "").trim(), estado = el("docentes-actividad-estado");
    if (!correo) return alert("Escribí el correo de la cuenta docente.");
    const res = await fetch("/api/docente/actividad_docentes", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({accion: "agregar", correo, session_id: window.sesionActivaIdV9})});
    const data = await res.json();
    if (estado) estado.textContent = res.ok ? "Codocente agregado." : (data.error || "No se pudo agregar.");
    if (res.ok) { el("docente-nuevo-correo").value = ""; cargarDocentesActividad(); }
};

window.quitarCodocente = async function(docenteId) {
    if (!confirm("¿Quitar a esta persona de la actividad? Dejará de verla.")) return;
    const res = await fetch("/api/docente/actividad_docentes", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({accion: "quitar", docente_id: docenteId, session_id: window.sesionActivaIdV9})});
    const data = await res.json();
    const estado = el("docentes-actividad-estado");
    if (estado) estado.textContent = res.ok ? "Codocente quitado." : (data.error || "No se pudo quitar.");
    cargarDocentesActividad();
};

// Actividad propia de este panel: elegirla no cambia la actividad activa para los demás docentes ni para los estudiantes.
window.cambiarActividadDocente = async function(sessionId) {
    if (!sessionId) return;
    try {
        const res = await fetch("/api/docente/actividad_actual", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({session_id: Number(sessionId)})});
        if (!res.ok) { const data = await res.json().catch(() => ({})); throw new Error(data.error || "No se pudo cambiar de actividad."); }
        const url = new URL(location.href); url.searchParams.delete("session_id"); url.searchParams.delete("alumno");
        location.href = url.toString();
    } catch (e) { alert("Error: " + e.message); cargarSesionesDocenteV1(); }
};

window.cargarSesionesDocenteV1 = async function() {
    const sel = el("selector-sesiones"), card = el("sesion-activa-nombre"), csvActivo = el("csv-sesion-activa");
    if (!sel || !card) return;
    try {
        const res = await fetch("/api/docente/sesiones"); const data = await res.json();
        const activa = data.activa || {};
        window.sesionActivaIdV9 = activa.id || null;
        cargarDocentesActividad();
        card.textContent = activa.id ? `Caso: ${activa.caso_titulo || ""}` : "Todavía no tenés actividades asignadas.";
        sel.innerHTML = "";
        (data.sesiones || []).forEach(s => {
            const opt = new Option(`#${s.id} · ${s.titulo} (Alumnos: ${s.alumnos})`, s.id);
            if (activa.id === s.id) opt.selected = true; sel.appendChild(opt);
        });
        sel.disabled = !(data.sesiones || []).length;
        if (csvActivo && activa.id) csvActivo.href = `/docente/descargar_csv?sesion_id=${activa.id}`;
    } catch (e) { console.error(e); }
}

window.cargarResumenSesionV3 = async function() {
    const set = (id, val) => { if(el(id)) el(id).textContent = val ?? 0; };
    try {
        const res = await fetch("/api/docente/resumen_sesion" + qsSesionActiva()); const data = await res.json();
        set("resumen-v3-sesion", data.sesion_titulo); set("resumen-v3-caso", "Caso: " + data.caso_titulo);
        set("v3-alumnos", data.alumnos); set("v3-mensajes", data.mensajes); set("v3-ia", data.mensajes_ia);
        set("v3-docente", data.mensajes_docente); set("v3-grupal", data.mensajes_grupales); set("v3-coeval", data.coevaluaciones);
        set("v3-entregas", data.entregas); set("v3-pend-entrega", data.pendientes_entrega);
        set("v3-eval-borrador", data.evaluaciones_borrador); set("v3-eval-cerradas", data.evaluaciones_cerradas);
    } catch (e) { console.error(e); }
}

window.calcularTotalCoevalDocente = function() {
    const t = ["coeval-pertinencia", "coeval-fundamentacion", "coeval-tono", "coeval-mejora"].reduce((sum, id) => sum + n(id), 0);
    if(el("coeval-total")) el("coeval-total").textContent = nota10(t, 20);
    return t;
}

window.cargarEvaluacionCoevalDocente = async function() {
    const panel = el("panel-evaluacion-coeval");
    if(!panel || !window.alumnoActual) return;
    try {
        const res = await fetch(`/api/docente/evaluacion_coevaluacion/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {cache:"no-store"});
        const data = await res.json();
        if(!data.coevaluacion) {
            panel.style.display = "none";
            return;
        }
        panel.style.display = "block";
        const preview = el("coeval-enviada-preview");
        if(preview) {
            preview.innerHTML = `<strong>Coevaluación enviada a:</strong> ${esc(data.coevaluacion.evaluado || "compañero/a")}<div class="markdown-body" style="margin-top:8px;">${DOMPurify.sanitize(marked.parse(data.coevaluacion.mensaje || ""), cleanConfig)}</div>`;
        }
        const ev = data.evaluacion || {};
        el("coeval-pertinencia").value = ev.pertinencia || 0;
        el("coeval-fundamentacion").value = ev.fundamentacion || 0;
        el("coeval-tono").value = ev.tono || 0;
        el("coeval-mejora").value = ev.mejora || 0;
        el("coeval-devolucion").value = ev.devolucion || "";
        el("coeval-observaciones").value = ev.observaciones || "";
        calcularTotalCoevalDocente();
        const estado = el("coeval-estado-docente");
        if(estado) estado.textContent = data.existe ? `Estado: ${ev.estado || "borrador"} · Nota ${ev.nota_10 ?? 0}/10` : "Sin evaluación guardada sobre esta coevaluación.";
    } catch(e) {
        console.error("Error cargando evaluación de coevaluación", e);
    }
}

window.guardarEvaluacionCoevalDocente = async function(estadoEval) {
    if(!window.alumnoActual) return alert("Seleccioná un estudiante primero.");
    calcularTotalCoevalDocente();
    const payload = {
        pertinencia: n("coeval-pertinencia"),
        fundamentacion: n("coeval-fundamentacion"),
        tono: n("coeval-tono"),
        mejora: n("coeval-mejora"),
        devolucion: el("coeval-devolucion").value,
        observaciones: el("coeval-observaciones").value,
        estado: estadoEval || "borrador",
    };
    try {
        const res = await fetch(`/api/docente/evaluacion_coevaluacion/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload),
        });
        const data = await res.json();
        if(!res.ok) throw new Error(data.error || "No se pudo guardar");
        alert("Evaluación de coevaluación guardada.");
        cargarEvaluacionCoevalDocente(); cargarFichaEstadoAlumno();
    } catch(e) {
        alert("Error: " + e.message);
    }
}


// ==========================================
// EVALUACIONES Y RÚBRICAS (V2/V8)
// ==========================================
function escAttr(s) { return esc(s).replace(/"/g, "&quot;"); }

window.pintarRubricaEvaluacionV9 = function(data) {
    const criterios = data.modo_formulario === 'rubrica' ? (data.rubrica_criterios || []) : [];
    window.evaluacionRubricaV9 = criterios.length ? criterios : null;
    const legacy = el('eval-legacy'), cont = el('eval-rubrica'), ayuda = el('eval-rubrica-ayuda');
    if(legacy) legacy.style.display = criterios.length ? 'none' : '';
    if(ayuda) ayuda.style.display = 'none';  // la descripción de cada criterio ya está en el cuadro
    if(!cont) return;
    cont.style.display = criterios.length ? '' : 'none';
    const valores = data.criterios_rubrica_valores || {};
    const tope = nivelMaximoRubricaV11(criterios);
    cont.innerHTML = criterios.map(c => `<tr data-criterio-fila="${escAttr(c.id)}"><th scope="row">${esc(c.nombre)}<small>${esc(c.descripcion === c.nombre ? "" : (c.descripcion || ""))}</small></th>`
        + `<td class="evid-celda" data-etiqueta="Evidencia (IA)" data-fuera-del-boletin></td><td class="eval-peso" data-etiqueta="Peso"></td>`
        + `<td data-etiqueta="Puntaje"><input type="number" min="0" max="${tope}" data-criterio="${escAttr(c.id)}" aria-label="Puntaje: ${escAttr(c.nombre)}" value="${Math.max(0, Math.min(tope, parseInt(valores[c.id], 10) || 0))}"></td>`
        + `<td class="eval-ponderado" data-etiqueta="Ponderado"></td></tr>`).join('');
    pintarCeldasEvidencia();
    cont.querySelectorAll('input').forEach(i => i.addEventListener('input', calcularTotalEvaluacionDocenteV2));
    if(criterios.length && el('eval-modo')) el('eval-modo').textContent = tope === 4
        ? `Criterios con peso, nivel de 0 (sin evidencia) a 4 (destacado): cada uno aporta peso × nivel ÷ 4.`
        : `Criterios de la rúbrica del caso (0 a 5 cada uno), escalados a la escala total.`;
};

// Peso de cada criterio y cuánto aporta a la nota: el mismo cálculo del total, sin redondear.
function ponderadosEvaluacion(filas, maximo) {
    const total = filas.reduce((a, f) => a + f.peso, 0);
    return filas.map(f => {
        const parte = total ? f.peso / total : 0;
        const valor = Math.max(0, Math.min(f.tope, f.valor || 0));
        return { parte: parte * 100, aporte: f.tope ? valor / f.tope * parte * maximo : 0 };
    });
}

function pintarPonderadosV10() {
    const cuerpo = el(window.evaluacionRubricaV9 ? 'eval-rubrica' : 'eval-legacy');
    if(!cuerpo?.querySelectorAll) return;
    const filas = [...cuerpo.querySelectorAll('tr')];
    if(!filas.length) return;
    const pesos = Object.fromEntries((window.evaluacionRubricaV9 || []).map(c => [c.id, c.peso]));
    const numero = x => x.toLocaleString('es-AR', {maximumFractionDigits: 2});
    const calculo = ponderadosEvaluacion(filas.map(f => {
        const campo = f.querySelector('input');
        return { peso: pesos[f.dataset.criterioFila] || 1, tope: parseInt(campo.max, 10) || 5, valor: parseInt(campo.value, 10) || 0 };
    }), parseInt(el('eval-max')?.textContent, 10) || 10);
    filas.forEach((f, i) => {
        f.querySelector('.eval-peso').textContent = `${numero(calculo[i].parte)} %`;
        f.querySelector('.eval-ponderado').textContent = String(f.querySelector('input').value).trim() === "" ? "—" : numero(calculo[i].aporte);
    });
    const exacto = el('eval-exacto');
    const faltan = sinPuntuarV10().length;
    if(exacto) exacto.textContent = faltan
        ? `Total parcial: ${faltan === 1 ? "falta puntuar 1 criterio" : `faltan puntuar ${faltan} criterios`} de ${filas.length}.`
        : `Suma de la columna «Ponderado»: ${numero(calculo.reduce((a, c) => a + c.aporte, 0))}. La nota se redondea.`;
    const columna = document.querySelector?.('.eval-cuadro thead th:nth-last-child(2)');
    if(columna) columna.textContent = `Puntaje (0 a ${filas[0].querySelector('input').max})`;
}

// Criterios del cuadro sin puntaje: no es lo mismo que un cero.
function sinPuntuarV10() {
    const cuerpo = el(window.evaluacionRubricaV9 ? 'eval-rubrica' : 'eval-legacy');
    if(!cuerpo?.querySelectorAll) return [];
    return [...cuerpo.querySelectorAll('tr')].filter(f => String(f.querySelector('input').value).trim() === "").map(f => f.dataset.criterioFila);
}

// Sin mensajes ni entrega del estudiante no hay nada que la IA pueda mirar.
function marcarRegistroV10(hay) {
    const aviso = el("eval-sin-registro");
    if(aviso) aviso.style.display = hay ? "none" : "";
    ["btn-evid-ia", "btn-devol-ia"].forEach(id => { const b = el(id); if(b) b.disabled = !hay; });
}

function mostrarAccionesEvidencia(ver) {
    const acciones = el("evid-acciones");
    if(acciones) acciones.style.display = ver ? "flex" : "none";
    const boton = el("btn-puntajes-ia");
    if(boton) boton.style.display = ver && window.puntajeSugeridoActivo && [...(document.querySelectorAll?.(".eval-cuadro .evid-celda") || [])].some(td => td.innerHTML) ? "" : "none";
}

// Los textos de la ayuda dicen lo que la actividad tiene habilitado.
function marcarPuntajeSugerido(activo, momento) {
    window.puntajeSugeridoActivo = !!activo;
    const nota = el("eval-nota-ia"), ayuda = el("eval-ayuda-ia");
    if(nota) nota.textContent = activo
        ? (momento === "durante"
            ? "La IA señala pasajes y, si lo pedís, da dos lecturas con su puntaje. La nota la decidís vos: revisalas contra el registro."
            : "Primero puntuá y guardá tu valoración; después podés pedir dos lecturas de la IA y compararlas. La nota la decidís vos.")
        : "La IA señala posibles evidencias; no califica. Interpretás los registros, orientás la devolución y fundamentás el juicio evaluativo.";
    if(ayuda) ayuda.textContent = activo
        ? "Busca, criterio por criterio, pasajes del registro y propone qué comprobar. En esta actividad también podés pedirle dos lecturas con puntaje; nada se completa solo."
        : "Busca, criterio por criterio, pasajes del registro y propone qué comprobar. No dice si están bien o mal.";
}

window.sugerirPuntajesV10 = async function() {
    const datos = sugerenciaEvaluacionActualV8, aviso = el("eval-evidencias-estado"), boton = el("btn-puntajes-ia");
    if (!datos || !window.alumnoActual) return;
    const pedido = datos.pedido;
    boton.disabled = true; aviso.textContent = "Pidiendo la propuesta de puntajes...";
    try {
        const res = await fetch(`/api/docente/sugerir_puntajes/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`,
            { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({ sugerencia_id: datos.sugerencia_id }) });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || "No se pudo obtener la propuesta.");
        if (sugerenciaEvaluacionActualV8 !== datos || pedido !== window.alumnoActual + qsCasoAlumno()) return;
        Object.assign(datos, { lecturas: data.lecturas || [], tope: data.tope });
        pintarCeldasEvidencia();
        aviso.textContent = datos.lecturas.some(l => Object.keys(l.propuestas).length)
            ? "Están la lectura optimista y la dura. La IA puede variar de un pedido a otro: usá o cambiá cada puntaje."
            : "La IA no propuso puntajes con este registro.";
    } catch (e) { aviso.textContent = ""; alert("Error: " + e.message); }
    finally { boton.disabled = false; }
}

window.usarPuntajeIA = function(valor) {
    const corte = String(valor).indexOf("|"), cid = String(valor).slice(corte + 1);
    const propuesta = sugerenciaEvaluacionActualV8?.lecturas?.[Number(String(valor).slice(0, corte))]?.propuestas?.[cid];
    const cuerpo = el(window.evaluacionRubricaV9 ? 'eval-rubrica' : 'eval-legacy');
    const fila = [...(cuerpo?.querySelectorAll('tr') || [])].find(f => f.dataset.criterioFila === cid);
    if (!propuesta || !fila) return;
    fila.querySelector('input').value = propuesta.puntaje;
    calcularTotalEvaluacionDocenteV2();
}

// Con evidencias pedidas, cada una va en la fila de su criterio. Devuelve false si los criterios no coinciden con el cuadro.
function pintarCeldasEvidencia() {
    const cuadro = document.querySelector?.('.eval-cuadro');
    if(!cuadro) return false;
    cuadro.querySelectorAll('.evid-celda').forEach(td => td.innerHTML = '');
    const datos = sugerenciaEvaluacionActualV8;
    if(!datos) return false;
    const cuerpo = el(window.evaluacionRubricaV9 ? 'eval-rubrica' : 'eval-legacy');
    const filas = Object.fromEntries([...cuerpo.querySelectorAll('tr')].map(f => [f.dataset.criterioFila, f]));
    const { criterios } = ordenarEvidencias(datos);
    if(!criterios.length || !criterios.every(c => filas[c.id])) return false;
    criterios.forEach(c => filas[c.id].querySelector('.evid-celda').innerHTML = cuerpoEvidencia(c, datos.origenes || {})
        + (datos.lecturas ? htmlPropuesta(c.id, datos.lecturas, datos.tope) : ""));
    return true;
}

// Rúbricas con pesos (todos los criterios con peso): niveles 0 a 4. Sin pesos: 0 a 5, como siempre.
function nivelMaximoRubricaV11(criterios) {
    return criterios && criterios.length && criterios.every(c => c.peso) ? 4 : 5;
}

window.valoresRubricaEvaluacionV9 = function() {
    const out = {}, tope = nivelMaximoRubricaV11(window.evaluacionRubricaV9);
    document.querySelectorAll('#eval-rubrica input[data-criterio]').forEach(i => out[i.dataset.criterio] = Math.max(0, Math.min(tope, parseInt(i.value, 10) || 0)));
    return out;
};

window.calcularTotalEvaluacionDocenteV2 = function() {
    if (window.evaluacionRubricaV9) {
        const valores = valoresRubricaEvaluacionV9(), crit = window.evaluacionRubricaV9;
        const vals = Object.values(valores);
        const max = parseInt(el('eval-max')?.textContent, 10) || 35, cant = vals.length, suma = vals.reduce((a, b) => a + b, 0);
        let total;
        if (nivelMaximoRubricaV11(crit) === 4) {
            const pesos = crit.reduce((a, c) => a + c.peso, 0), pond = crit.reduce((a, c) => a + c.peso * (valores[c.id] || 0), 0);
            total = pesos ? Math.floor((2 * pond * max + 4 * pesos) / (8 * pesos)) : 0;
        } else {
            total = cant ? Math.floor((2 * suma * max + 5 * cant) / (10 * cant)) : 0;
        }
        mostrarTotalEvaluacionV10(total, max); return total;
    }
    const max = parseInt(el('eval-max')?.textContent, 10) || 10;
    const suma = ["eval-comprension", "eval-decision", "eval-datos", "eval-riesgos", "eval-humana", "eval-uso-ia", "eval-claridad"].reduce((sum, id) => sum + n(id), 0);
    const modo = window.evaluacionModoPuntaje;
    const t = modo === 'promedio_10' ? Math.round(suma / 7) : (modo === 'escala' ? Math.floor((2 * suma * max + 35) / 70) : suma);
    mostrarTotalEvaluacionV10(t, max); return t;
};

// Toda nota se muestra sobre 10; las evaluaciones anteriores sobre 35 conservan su puntaje original al lado.
function nota10(total, max) { return Math.floor((2 * (Number(total) || 0) * 10 + max) / (2 * max)); }
function mostrarTotalEvaluacionV10(total, max) {
    pintarPonderadosV10();
    if(el("eval-total")) el("eval-total").textContent = total;
    if(el("eval-nota10")) el("eval-nota10").textContent = max === 10 ? "" : ` · Nota: ${nota10(total, max)}/10`;
}

window.cargarEvaluacionDocenteV2 = async function() {
    const panel = el("panel-evaluacion-docente");
    if (!panel || !window.alumnoActual) { if(panel) panel.style.display = "none"; return; }
    panel.style.display = "block";
    ocultarEvidenciasAjenasV10();
    try {
        const res = await fetch(`/api/docente/evaluacion/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`);
        const data = await res.json();
        if(!res.ok) throw new Error(data.error || 'No se pudo cargar la evaluación');
        window.evaluacionModoPuntaje = data.modo_puntaje || 'escala';
        if(el('eval-max')) el('eval-max').textContent = data.puntaje_max || 10;
        if(el('eval-modo')) el('eval-modo').textContent = window.evaluacionModoPuntaje === 'promedio_10' ? 'Formato histórico: promedio de siete criterios sobre 10.'
            : (window.evaluacionModoPuntaje === 'escala' ? 'Criterios de 0 a 5; la suma se lleva a una nota sobre 10.'
            : `Evaluación anterior sobre ${data.puntaje_max}: conserva su escala; la nota sobre 10 se muestra al lado.`);
        ["comprension_problema", "decision_justificada", "uso_datos", "riesgos_ia", "dimension_humana", "uso_critico_ia", "claridad"].forEach((k, i) => {
            el(["eval-comprension", "eval-decision", "eval-datos", "eval-riesgos", "eval-humana", "eval-uso-ia", "eval-claridad"][i]).max = window.evaluacionModoPuntaje === 'promedio_10' ? 10 : 5;
            el(["eval-comprension", "eval-decision", "eval-datos", "eval-riesgos", "eval-humana", "eval-uso-ia", "eval-claridad"][i]).value = data[k] || 0;
        });
        mostrarDeclaracionIA(data.declaracion_ia); el("eval-devolucion").value = data.devolucion || ""; el("eval-observaciones").value = data.observaciones || ""; el("eval-sugerencia-ia").value = data.sugerencia_ia || "";
        window.evaluacionDocenteEstadoV81 = data.estado || "";
        pintarRubricaEvaluacionV9(data);
        const vacios = new Set(data.sin_puntuar || []);
        const cuerpo = el(window.evaluacionRubricaV9 ? 'eval-rubrica' : 'eval-legacy');
        cuerpo?.querySelectorAll?.('tr').forEach(f => { if(!data.existe || vacios.has(f.dataset.criterioFila)) f.querySelector('input').value = ""; });
        calcularTotalEvaluacionDocenteV2();
        marcarRegistroV10(data.hay_registro !== false);
        marcarPuntajeSugerido(data.sugerir_puntaje, data.momento_puntaje);
        if (sugerenciaEvaluacionActualV8) mostrarAccionesEvidencia(true);
        pintarPreguntasJuicio([...(cuerpo?.querySelectorAll?.('tr th') || [])].map(t => t.firstChild?.textContent.trim()).filter(Boolean));
        if(el("btn-reabrir")) el("btn-reabrir").style.display = data.estado === "cerrada" ? "" : "none";
        if(el("eval-base-devolucion")) el("eval-base-devolucion").style.display = "none";
        const original = data.puntaje_max && data.puntaje_max !== 10 ? ` (${data.puntaje_total}/${data.puntaje_max})` : "";
        if(el("eval-estado-docente")) el("eval-estado-docente").textContent = data.existe ? ((data.sin_puntuar || []).length ? `Estado: ${data.estado} · faltan puntajes` : `Estado: ${data.estado} · Nota ${data.nota_10}/10${original}`) : "Sin evaluación guardada.";
    } catch (e) { console.error(e); }
};

window.guardarEvaluacionDocenteV2 = async function(estadoEval) {
    if (!window.alumnoActual) return alert("Seleccioná un estudiante primero.");
    const faltan = sinPuntuarV10(), yaCerrada = window.evaluacionDocenteEstadoV81 === "cerrada";
    if (estadoEval === "cerrada" && faltan.length) return alert(`Para cerrar falta puntuar ${faltan.length === 1 ? "1 criterio" : `${faltan.length} criterios`}. Un cero se escribe como 0.`);
    const total = calcularTotalEvaluacionDocenteV2();
    if (estadoEval === "cerrada") {
        const maximo = parseInt(el("eval-max")?.textContent, 10) || 10, nota = Math.floor((20 * total + maximo) / (2 * maximo));
        if (!confirm(`Vas a cerrar la evaluación con nota ${nota}/10.\nEl estudiante va a ver la nota y la devolución; si entró desde un aula virtual conectada, también se envían allí.${yaCerrada ? "\nEsta evaluación ya estaba cerrada." : ""}\n¿Cerrar?`)) return;
    } else if (yaCerrada && !confirm("La evaluación ya estaba cerrada. ¿Modificarla?")) return;
    const payload = {
        comprension_problema: n("eval-comprension"), decision_justificada: n("eval-decision"), uso_datos: n("eval-datos"), riesgos_ia: n("eval-riesgos"),
        dimension_humana: n("eval-humana"), uso_critico_ia: n("eval-uso-ia"), claridad: n("eval-claridad"),
        devolucion: el("eval-devolucion").value, observaciones: el("eval-observaciones").value, sugerencia_ia: el("eval-sugerencia-ia").value, estado: estadoEval || "borrador", sin_puntuar: faltan
    };
    if (window.evaluacionRubricaV9) {
        ["comprension_problema", "decision_justificada", "uso_datos", "riesgos_ia", "dimension_humana", "uso_critico_ia", "claridad"].forEach(k => delete payload[k]);
        payload.criterios_rubrica = valoresRubricaEvaluacionV9();
    }
    try {
        const res = await fetch(`/api/docente/evaluacion/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`, { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload) });
        const data = await res.json();
        if(!res.ok || !data.ok) throw new Error(data.error || 'No se pudo guardar la evaluación');
        window.evaluacionDocenteEstadoV81 = data.evaluacion.estado;
        alert("Evaluación guardada."); cargarEvaluacionDocenteV2(); cargarFichaEstadoAlumno(); setTimeout(cargarResumenSesionV3, 500); setTimeout(cargarAlumnos, 500);
    } catch (e) { alert("Error al guardar: " + e.message); }
};

window.sugerirDevolucionDocenteV2 = async function() {
    if (!window.alumnoActual) return alert("Seleccioná un estudiante.");
    el("eval-estado-docente").textContent = "Generando...";
    try {
        const res = await fetch(`/api/docente/sugerir_devolucion/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`);
        const data = await res.json();
        if (!res.ok || data.error) { el("eval-estado-docente").textContent = ""; throw new Error(data.error || "No se pudo generar la sugerencia."); }
        mostrarDeclaracionIA(data.declaracion_ia); el("eval-devolucion").value = data.devolucion || ""; el("eval-sugerencia-ia").value = data.sugerencia_ia || "";
        const nota = el("eval-base-devolucion"), base = data.base;
        if (nota && base) {
            nota.textContent = `Borrador de la IA a partir de ${base.mensajes === 1 ? "1 mensaje" : `${base.mensajes} mensajes`} del estudiante y ${base.entrega ? "la entrega final" : "sin entrega final"}. Revisalo antes de guardar.`;
            nota.style.display = "";
        }
        el("eval-estado-docente").textContent = "Sugerencia lista.";
    } catch (e) { alert("Error: " + e.message); }
};

window.reabrirEvaluacionDocenteV81 = async function() {
    if (!window.alumnoActual) return;
    if (window.evaluacionDocenteEstadoV81 !== "cerrada") return alert("No está cerrada.");
    if (!confirm("¿Reabrir como borrador?")) return;
    try {
        const res = await fetch(`/api/docente/evaluacion/${encodeURIComponent(window.alumnoActual)}/reabrir${qsCasoAlumno()}`, { method: "POST", headers: {"Content-Type": "application/json"}, body: "{}" });
        const data = await res.json().catch(() => ({}));
        if(!res.ok || data.error) throw new Error(data.error || "No se pudo reabrir la evaluación.");
        window.evaluacionDocenteEstadoV81 = "borrador";
        alert("Reabierta como borrador."); cargarEvaluacionDocenteV2(); cargarFichaEstadoAlumno(); setTimeout(cargarResumenSesionV3, 500); setTimeout(cargarAlumnos, 500);
    } catch (e) { alert("Error: " + e.message); }
};

// Evidencias por criterio: la IA señala, no califica. Nada de esto toca puntajes ni estado de la evaluación.
function textoEvidenciasV8(d) {
    const { criterios } = ordenarEvidencias(d), origenes = d.origenes || {};
    const partes = criterios.map(c => {
        const lineas = [`${c.nombre}:`];
        c.pasajes.forEach(p => lineas.push(`  • «${p.cita}»${origenes[p.cita] ? ` (${origenes[p.cita]})` : ""}`));
        c.revisar.forEach(p => lineas.push(`  ⚠ «${p.cita}» ${p.avisos.join(" ")}`));
        if (!c.pasajes.length && !c.revisar.length) lineas.push("  No se encontraron pasajes.");
        if (c.comprobar) lineas.push(`  Comprobar: ${c.comprobar}`);
        return lineas.join("\n");
    });
    if (d.limites) partes.push(`Límites: ${d.limites}`);
    return "Pasajes señalados por la IA (revisar):\n" + partes.join("\n");
}

// Cada punto llega como «cita»: explicación, seguido de los avisos de la verificación de citas.
function leerPuntoEvidencia(valor) {
    const [cuerpo, ...avisos] = String(valor).split("⚠");
    const limpio = cuerpo.trim(), partes = limpio.match(/^«([^»]+)»\s*[:.,;—-]?\s*([\s\S]*)$/);
    return { cita: partes ? partes[1].trim() : "", texto: partes ? partes[2].trim() : limpio, avisos: avisos.map(a => a.trim()).filter(Boolean) };
}

// Los pasajes llegan sin calificar. Uno con aviso (no es del estudiante o no es textual) queda aparte.
// Las evidencias guardadas con el formato anterior se leen igual: solo se toma la cita.
function ordenarEvidencias(data) {
    const criterios = (data.nombres || []).map(c => {
        const item = (data.criterios || {})[c.id] || {};
        const puntos = (item.pasajes || [...(item.a_favor || []), ...(item.en_contra || [])]).map(leerPuntoEvidencia).filter(p => p.cita);
        const unicos = puntos.filter((p, i) => puntos.findIndex(q => q.cita === p.cita) === i);
        return { id: c.id, nombre: c.nombre, comprobar: item.comprobar || "", pasajes: unicos.filter(p => !p.avisos.length),
                 revisar: unicos.filter(p => p.avisos.length) };
    });
    return { criterios };
}

function cuerpoEvidencia(c, origenes = {}) {
    const cita = p => `<span class="evid-cita">«${esc(p.cita)}»</span>`;
    const pasajes = c.pasajes.length ? `<ul>${c.pasajes.map(p => `<li>${cita(p)}${origenes[p.cita] ? `<small class="evid-origen">${esc(origenes[p.cita])}</small>` : ""}</li>`).join("")}</ul>` : "";
    const revisar = c.revisar.length ? `<div class="evid-revisar"><h6>Revisar antes de usar</h6><ul>${c.revisar.map(p =>
        `<li>${cita(p)}${p.avisos.map(a => `<strong>⚠ ${esc(a)}</strong>`).join("")}</li>`).join("")}</ul></div>` : "";
    const vacio = !c.pasajes.length && !c.revisar.length ? `<p class="text-muted">No se encontraron pasajes.</p>` : "";
    return pasajes + revisar + vacio + (c.comprobar ? `<p class="evid-comprobar"><strong>Qué comprobar:</strong> ${esc(c.comprobar)}</p>` : "");
}

function htmlEvidencias(data, descripciones = {}, enCuadro = false) {
    const { criterios } = ordenarEvidencias(data);
    const marca = (texto, clase = "") => `<span class="evid-marca ${clase}">${texto}</span>`;
    const tarjetas = criterios.map(c => {
        const marcas = [marca(c.pasajes.length ? `Pasajes: ${c.pasajes.length}` : "Sin pasajes"),
            c.revisar.length ? marca(`Cita para revisar: ${c.revisar.length}`, "revisar") : ""].join("");
        return `<details class="evid-criterio"><summary><span class="evid-nombre">${esc(c.nombre)}</span><span class="evid-marcas">${marcas}</span></summary><div class="evid-cuerpo">`
            + (descripciones[c.id] ? `<p class="text-muted">Qué evalúa: ${esc(descripciones[c.id])}</p>` : "")
            + cuerpoEvidencia(c, data.origenes || {})
            + `</div></details>`;
    }).join("");
    const total = criterios.reduce((suma, c) => suma + c.revisar.length, 0);
    return (data.limites ? `<p class="evid-limites"><strong>Hasta dónde llega esta lectura:</strong> ${esc(data.limites)}</p>` : "")
        + (total ? `<p class="evid-limites revisar"><strong>⚠ ${total === 1 ? "Hay 1 cita" : `Hay ${total} citas`} para revisar antes de usar.</strong> ${total === 1 ? "Está en el criterio marcado." : "Están en los criterios marcados."}</p>` : "")
        + (enCuadro ? `<p class="evid-nota">Los pasajes están en el cuadro de abajo, junto a cada criterio.</p>` : `<div class="evid-controles"><button type="button" class="ghost" data-security-action="evidencias" data-security-value="abrir">Abrir todos</button><button type="button" class="ghost" data-security-action="evidencias" data-security-value="cerrar">Cerrar todos</button></div>`
        + tarjetas);
}

// Una lectura optimista y una dura: primero las razones y los fragmentos, después el número. Nada se completa solo.
// Cada puntaje es el del medio de tres pedidos. Se marca el criterio donde las dos se separan 2 puntos o más.
function htmlPropuesta(cid, lecturas, tope) {
    const puntos = lecturas.map(l => l.propuestas[cid]?.puntaje);
    const dados = puntos.filter(p => p !== undefined);
    const aviso = dados.length > 1 && Math.max(...dados) - Math.min(...dados) >= 2
        ? `<p class="evid-difieren"><strong>Las dos lecturas se separan mucho:</strong> mirá este criterio.</p>` : "";
    return aviso + lecturas.map((l, i) => {
        const p = l.propuestas[cid];
        if (!p) return `<div class="evid-propuesta"><em>${esc(l.nombre)}</em><small>No propone puntaje para este criterio.</small></div>`;
        const valor = esc(i + "|" + cid).replace(/"/g, "&quot;");
        return `<div class="evid-propuesta"><em>${esc(l.nombre)}</em><small>${esc(p.motivo)}</small>`
            + `<small>Se apoya en: ${(p.pasajes || []).map(t => esc(t)).join(" · ")}</small>`
            + `<span>Puntaje propuesto: <strong>${esc(p.puntaje)}</strong> de ${esc(tope)}</span> `
            + `<button type="button" class="ghost" data-security-action="usar-puntaje" data-security-value="${valor}">Usar ${esc(p.puntaje)}</button></div>`;
    }).join("");
}

window.abrirEvidenciasV10 = function(abrir) {
    document.querySelectorAll("#sug-v8-contenido details").forEach(d => d.open = abrir);
};

// Las evidencias son de un estudiante y una actividad: al cambiar de ficha dejan de mostrarse.
function ocultarEvidenciasAjenasV10() {
    const d = sugerenciaEvaluacionActualV8, aviso = el("eval-evidencias-estado");
    if (d && d.pedido === window.alumnoActual + qsCasoAlumno()) return;
    sugerenciaEvaluacionActualV8 = null;
    pintarCeldasEvidencia();
    mostrarAccionesEvidencia(false);
    const box = el("sugerencia-evaluacion-ia-v8");
    if (box) box.style.display = "none";
    if (aviso) aviso.textContent = "";
}

window.sugerirEvaluacionIntegralV8 = async function() {
    if (!window.alumnoActual) return;
    const pedido = window.alumnoActual + qsCasoAlumno(), aviso = el("eval-evidencias-estado"), box = el("sugerencia-evaluacion-ia-v8");
    const sigueAbierta = () => pedido === window.alumnoActual + qsCasoAlumno();
    aviso.textContent = "Buscando evidencias por criterio..."; box.style.display = "none"; mostrarAccionesEvidencia(false);
    try {
        const res = await fetch(`/api/docente/sugerir_evaluacion_integral/${encodeURIComponent(window.alumnoActual)}${qsCasoAlumno()}`); const data = await res.json();
        if (!res.ok || data.error) throw new Error(data.error || "No se pudieron obtener las evidencias.");
        if (!sigueAbierta()) return;
        sugerenciaEvaluacionActualV8 = { ...data, pedido };
        box.style.display = "block";
        el("sug-v8-id").value = data.sugerencia_id;
        const enCuadro = pintarCeldasEvidencia();
        el("sug-v8-contenido").innerHTML = htmlEvidencias(data, Object.fromEntries((window.evaluacionRubricaV9 || []).map(c => [c.id, c.descripcion])), enCuadro);
        mostrarAccionesEvidencia(true);
        aviso.textContent = "Evidencias listas para revisar.";
    } catch (e) { if (sigueAbierta()) { aviso.textContent = ""; alert("Error: " + e.message); } }
}

window.copiarEvidenciasAObservacionesV8 = function() {
    const d = sugerenciaEvaluacionActualV8; if (!d) return;
    const campo = el("eval-observaciones"); if (!campo) return;
    campo.value = (campo.value.trim() ? campo.value.trim() + "\n\n" : "") + textoEvidenciasV8(d);
}

async function resolverSugerenciaV8(decision) {
    const d = sugerenciaEvaluacionActualV8; if (!d) return;
    try {
        const res = await fetch(`/api/docente/sugerencia_evaluacion/${d.sugerencia_id}/resolver`, { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({ decision }) });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || "No se pudo registrar la decisión.");
        el("sugerencia-evaluacion-ia-v8").style.display = "none"; sugerenciaEvaluacionActualV8 = null; pintarCeldasEvidencia(); mostrarAccionesEvidencia(false);
        el("eval-evidencias-estado").textContent = decision === "revisada" ? "Evidencias marcadas como revisadas." : "Evidencias descartadas.";
    } catch(e) { alert("Error: " + e.message); }
}

window.marcarSugerenciaRevisadaV8 = () => resolverSugerenciaV8("revisada");
window.descartarSugerenciaV8 = () => resolverSugerenciaV8("descartada");

// ==========================================
// LIMPIEZA VISUAL (V5) & BORRADOS
// ==========================================
window.cargarLimpiezaVisualV5 = async function() {
    const cont = el("tabla-limpieza-v5"); if (!cont) return;
    try {
        const res = await fetch("/api/docente/limpieza_alumnos" + qsSesionActiva()); const data = await res.json();
        limpiezaAlumnosV5 = data.alumnos || [];
        ['total','visibles','ocultos','sugeridos'].forEach(k => { if(el(`limpieza-${k}`)) el(`limpieza-${k}`).textContent = data[k]; });
        if(!limpiezaAlumnosV5.length) { cont.innerHTML = "Sin estudiantes."; return; }
        const filas = limpiezaAlumnosV5.sort((a,b)=> (a.oculto?2:a.sugerido_prueba?0:1) - (b.oculto?2:b.sugerido_prueba?0:1)).map(al => {
            return `<div style="display:flex; justify-content:space-between; padding:8px; border-bottom:1px solid var(--border); ${al.oculto ? 'opacity:0.5' : (al.sugerido_prueba ? 'background:var(--warning-light)' : '')}"><span><strong>${al.id}</strong> (${al.oculto?'Oculto':'Visible'}) - ${al.motivo_oculto||al.motivo_sugerido||''}</span><button class="ghost" data-security-action="visibilidad" data-security-value="${encodeURIComponent(al.id)}" data-security-hidden="${!al.oculto}">${al.oculto?'Mostrar':'Ocultar'}</button></div>`;
        }).join("");
        cont.innerHTML = filas; aplicarFiltroVisualAlumnosV5();
    } catch (e) { cont.innerHTML = `Error: ${e.message}`; }
}

window.setVisibilidadAlumnoV5 = async function(idEnc, oculto) {
    await fetch("/api/docente/alumno_visibilidad", { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({alumno_id: decodeURIComponent(idEnc), oculto: oculto, motivo: 'manual', session_id: window.sesionActivaIdV9}) });
    cargarLimpiezaVisualV5(); cargarAlumnos();
}
window.ocultarSugeridosV5 = async function() {
    for (const al of limpiezaAlumnosV5.filter(a => a.sugerido_prueba && !a.oculto)) { await setVisibilidadAlumnoV5(encodeURIComponent(al.id), true); }
}
window.mostrarTodosOcultosV5 = async function() {
    for (const al of limpiezaAlumnosV5.filter(a => a.oculto)) { await setVisibilidadAlumnoV5(encodeURIComponent(al.id), false); }
}

window.aplicarFiltroVisualAlumnosV5 = function() {
    const check = el("ocultar-alumnos-v5"), sel = el("alumno-select");
    if (!sel || !limpiezaAlumnosV5.length) return;
    const ocultos = new Set(limpiezaAlumnosV5.filter(a => a.oculto).map(a => a.id));
    Array.from(sel.options).forEach(opt => { const hide = check?.checked && ocultos.has(opt.value); opt.hidden = hide; opt.disabled = hide; });
    if (sel.selectedOptions.length && sel.selectedOptions[0].hidden) sel.selectedIndex = 0;
}

window.actualizarVisibilidadBotonBorrarAlumno = function() {
    const btn = el("btn-borrar-alumno"), sel = el("alumno-select");
    if(!btn || !sel) return;
    if(sel.value) { btn.style.display="inline-flex"; btn.disabled=false; } else { btn.style.display="none"; }
}

window.borrarAlumnoSeleccionadoDesdeBoton = async function(e) {
    e.preventDefault(); const alumno = el("alumno-select")?.value;
    if(!alumno || prompt(`Escribí BORRAR para eliminar a ${alumno}`) !== "BORRAR") return;
    const sessionId = el("caso-alumno-select")?.value || window.casoAlumnoActual?.session_id || "";
    try {
        const res = await fetch("/docente/borrar_alumno", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({alumno_id: alumno, session_id: sessionId})
        });
        const data = await res.json();
        if(!res.ok) throw new Error(data.error || "No se pudo borrar el estudiante");
        if(el("alumno-select")) el("alumno-select").value = "";
        window.alumnoActual = "";
        window.casoAlumnoActual = null;
        marcarFichaConAlumno();
        ["chat-docente", "chat-ia", "chat-pares", "analisis-contenido", "info-entrega", "lista-eventos"].forEach(id => { if(el(id)) el(id).innerHTML = ""; });
        await cargarLimpiezaVisualV5();
        await cargarAlumnos();
        await cargarResumenSesionV3();
        alert("Estudiante borrado y ocultado del selector.");
    } catch(err) { alert("Error: " + err.message); }
}

window.vaciarSesionSeguro = async function(e) {
    e.preventDefault();
    if(prompt("Escribí exactamente: BORRAR SESION") !== "BORRAR SESION") return;
    try {
        const res = await fetch("/docente/borrar", { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({confirmacion: "BORRAR SESION", session_id: window.sesionActivaIdV9}) });
        const data = await res.json().catch(() => ({}));
        if(!res.ok) throw new Error(data.error || "No se pudo vaciar la sesión.");
        alert("Sesión vaciada."); location.reload();
    } catch(err) { alert("Error: " + err.message); }
}


window.cargarCoevaluacionesAsignadas = async function() {
    const cont = el("tabla-coevaluaciones-asignadas");
    if(!cont) return;
    cont.innerHTML = '<em class="text-muted">Cargando asignaciones...</em>';
    try {
        const res = await fetch('/api/docente/coevaluaciones_asignadas');
        const data = await res.json();
        if(!Array.isArray(data) || !data.length) {
            cont.innerHTML = '<em class="text-muted">Todavía no hay coevaluaciones asignadas.</em>';
            return;
        }
        cont.innerHTML = `
            <div style="overflow-x:auto;">
            <table class="guia-table">
                <thead>
                    <tr>
                        <th>Evaluador</th>
                        <th>Caso propio</th>
                        <th>Revisa</th>
                        <th>Caso asignado</th>
                        <th>Estado</th>
                    </tr>
                </thead>
                <tbody>
                    ${data.map(r => `
                        <tr>
                            <td><span class="badge alumno">${esc(r.evaluador || '')}</span></td>
                            <td>${esc(r.caso_propio || '')}</td>
                            <td><span class="badge ia">${esc(r.evaluando_a || '')}</span></td>
                            <td>${esc(r.caso_destino || r.alias_asignado || '')}</td>
                            <td>${Number(r.enviadas || 0) > 0 ? '<span class="badge ok">Enviada</span>' : '<span class="badge ia">Asignada</span>'}</td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
            </div>
        `;
    } catch(e) {
        console.error("Error cargando coevaluaciones", e);
        cont.innerHTML = '<span class="text-muted">No se pudieron cargar las asignaciones.</span>';
    }
}

// ==========================================
// UTILS EXTRAS (PDF, Timers, Asignación)
// ==========================================
window.toggleCongelar = function() {
    if (!window.alumnoActual) return;
    const sessionId = el("caso-alumno-select")?.value || window.casoAlumnoActual?.session_id || "";
    socket.emit("toggle_congelar", { alumno_id: window.alumnoActual, session_id: sessionId }, (ack) => {
        if (ack && ack.ok) actualizarBotonCongelar(ack.congelado);
        else if (ack && ack.error) alert(ack.error);
    });
}
window.actualizarBotonCongelar = function(estado) {
    const btn = el('btn-congelar'); if(!btn) return;
    if(estado) { btn.innerHTML = "🛑 IA PAUSADA"; btn.style.background = "var(--danger)"; btn.style.color = "white"; } 
    else { btn.innerHTML = "🧊 Pausar IA"; btn.style.background = "transparent"; btn.style.color = "var(--danger)"; }
}
window.asignarPar = function() {
    const evaluador = el('sel-evaluador').value, evaluado = el('sel-evaluado').value, minutos = el("minutos-eval").value;
    if(!evaluador || !evaluado || evaluador===evaluado) return alert("Selección inválida.");
    socket.emit("asignar_par", { evaluador, evaluado, minutos }, (ack) => {
        if (ack && ack.ok) { alert("Asignado."); cargarCoevaluacionesAsignadas(); }
        else alert((ack && ack.error) || "No se pudo asignar.");
    });
}
// Ajustes sobre la copia que dibuja el PDF (la pantalla no cambia).
function prepararBoletin(doc, ancho) {
    const area = doc.getElementById('area-reporte');
    area.style.width = `${ancho}px`;
    area.classList.add('boletin');  // el PDF lleva todas las partes de la ficha, no solo la que está a la vista
    area.querySelectorAll('.dibujando').forEach(nodo => nodo.classList.remove('dibujando'));
    // Botones y cajas para escribir mensajes no son parte del reporte.
    area.querySelectorAll('button, .chat-inputs').forEach(nodo => nodo.remove());
    // Sin análisis pedido, su título quedaría vacío: sale entero y los demás se renumeran.
    const diagnostico = doc.getElementById('panel-analisis');
    if(diagnostico?.style?.display === 'none') diagnostico.closest('.ficha-seccion')?.remove();
    area.querySelectorAll('.flujo-docente-titulo').forEach((titulo, i) => { titulo.textContent = titulo.textContent.replace(/^\s*\d+\./, `${i + 1}.`); });
    // Las notas internas son del equipo docente: el boletín puede llegar a manos del estudiante.
    area.querySelectorAll('[data-fuera-del-boletin]').forEach(nodo => nodo.remove());
    // html2canvas dibuja el contenido de un desplegable cerrado encima de lo que sigue.
    area.querySelectorAll('details:not([open]) > :not(summary)').forEach(nodo => nodo.remove());
    // Chats, registro y demás cajas con desplazamiento: enteros, no solo lo que se ve.
    area.querySelectorAll('*').forEach(nodo => {
        if(nodo.tagName === 'TEXTAREA' || !['auto', 'scroll'].includes(doc.defaultView.getComputedStyle(nodo).overflowY)) return;
        Object.assign(nodo.style, {height: 'auto', maxHeight: 'none', overflow: 'visible'});
    });
    // Los cuadros de texto salen con el texto completo y sus renglones.
    area.querySelectorAll('textarea').forEach(campo => {
        const texto = doc.createElement('div');
        texto.textContent = campo.value;
        texto.style.cssText = 'white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #e2e8f0;border-radius:6px;background:#fff;padding:12px 16px;margin:6px 0 10px;min-height:48px;flex:1;';
        campo.replaceWith(texto);
    });
    // El gráfico entra entero en la hoja (ver generarPDF); con su ancho de pantalla se cortaba la última barra.
    area.querySelectorAll('canvas').forEach(lienzo => Object.assign(lienzo.style, {width: '100%', height: 'auto'}));
    return Math.ceil(area.getBoundingClientRect().height);
}

window.generarPDF = async function() {
    const titulo = el('titulo-reporte');
    titulo.style.display = 'block';
    try {
        // El boletín se dibuja con el ancho de una hoja A4 (210 mm = 794 px) y se reparte en páginas.
        const ANCHO_HOJA = 794;
        const pdf = new window.jspdf.jsPDF({ unit: 'pt', format: 'a4' });
        const ancho = pdf.internal.pageSize.getWidth(), alto = pdf.internal.pageSize.getHeight();
        const altoHoja = Math.floor(ANCHO_HOJA * alto / ancho);
        const altoTramo = altoHoja * 10, escala = Math.min(window.devicePixelRatio || 1, 2);
        // El gráfico solo se dibuja si ocupa lugar: su pestaña se muestra fuera de la pantalla mientras dura el PDF.
        el('actividadChart')?.closest('.ficha-seccion')?.classList.add('dibujando');
        chartActividad?.resize(ANCHO_HOJA, 180);  // se redibuja a la medida de la hoja y después vuelve
        chartActividad?.update('none');
        // De a diez hojas: con los chats enteros, un solo lienzo puede superar el máximo que admite el navegador.
        let total = altoHoja, pagina = 0;
        for (let desde = 0; desde < total; desde += altoTramo) {
            const imagen = await html2canvas(el('area-reporte'), {
                scale: escala, y: desde, height: altoTramo,
                windowWidth: Math.max(window.innerWidth, 980),  // misma disposición desde un celular que desde una computadora
                onclone: (doc) => { total = prepararBoletin(doc, ANCHO_HOJA); }
            });
            for (let y = desde; y < Math.min(total, desde + altoTramo); y += altoHoja, pagina++) {
                const tramo = document.createElement('canvas');
                tramo.width = imagen.width;
                tramo.height = Math.round(Math.min(altoHoja, total - y) * escala);
                const lienzo = tramo.getContext('2d');
                lienzo.fillStyle = '#ffffff';
                lienzo.fillRect(0, 0, tramo.width, tramo.height);
                lienzo.drawImage(imagen, 0, Math.round((y - desde) * escala), tramo.width, tramo.height, 0, 0, tramo.width, tramo.height);
                if (pagina) pdf.addPage();
                pdf.addImage(tramo.toDataURL('image/jpeg', 0.95), 'JPEG', 0, 0, ancho, tramo.height * ancho / tramo.width);
            }
        }
        pdf.save(`Boletin_${window.alumnoActual}.pdf`);
    } catch (error) {
        console.error(error);
        alert('No se pudo generar el PDF. Probá nuevamente.');
    } finally {
        titulo.style.display = 'none';
        document.querySelectorAll('.ficha-seccion.dibujando').forEach(s => s.classList.remove('dibujando'));
        chartActividad?.resize();
    }
}

// Panel colapsable de trabajos cargados.
window.toggleTrabajosCargados = function() {
    const panel = document.getElementById("trabajos-colapsable");
    const btn = document.getElementById("btn-toggle-trabajos");
    if (!panel || !btn) return;
    const cerrado = panel.classList.toggle("cerrado");
    btn.setAttribute("aria-expanded", String(!cerrado));
    btn.textContent = cerrado ? "▾ Mostrar trabajos" : "▴ Ocultar trabajos";
};


// ==========================================
// LA CLASE EN VIVO (tablero de tarjetas)
// ==========================================
function haceCuanto(t) {
    if(!t) return "sin actividad";
    const d = new Date(t);
    if(isNaN(d)) return "";
    const min = Math.round((Date.now() - d.getTime()) / 60000);
    if(min < 1) return "recién";
    if(min < 60) return `hace ${min} min`;
    const h = Math.round(min / 60);
    return h < 24 ? `hace ${h} h` : d.toLocaleDateString("es-AR");
}

window.cargarTableroClase = async function() {
    const div = el("tablero-clase");
    if(!div) return;
    try {
        const res = await fetch("/api/docente/tablero" + qsSesionActiva(), {cache: "no-store"});
        const data = await res.json().catch(() => ({}));
        if(!res.ok) throw new Error(data.error || "");
        const filas = data.alumnos || [];
        if(!filas.length) { div.innerHTML = '<em class="text-muted">Todavía no hay estudiantes en esta actividad.</em>'; return; }
        div.innerHTML = filas.map(f => {
            const senales = [];
            if(f.te_escribio) senales.push('<span class="aviso">📩 Te escribió</span>');
            senales.push(f.punto_partida ? '<span>✍️ Punto de partida</span>' : '<span class="aviso">✍️ Sin punto de partida</span>');
            senales.push(`<span>💬 ${f.mensajes} mensajes</span>`);
            if(f.ia_por_estudiante && f.ia_por_estudiante >= 5 && f.mensajes >= 3) senales.push(`<span class="aviso">⚠️ La IA escribe ${Math.round(f.ia_por_estudiante)}× más</span>`);
            if(f.hitos) senales.push('<span>📍 Marcó hitos</span>');
            if(f.entrego) senales.push('<span>📤 Entregó</span>');
            return `<button type="button" class="tarjeta-alumno${f.te_escribio ? " alerta" : ""}" data-alumno="${esc(f.alumno)}">
                <span class="tarjeta-cabecera"><strong>${esc(f.alumno)}</strong><small class="text-muted">${esc(haceCuanto(f.ultimo_t))}</small></span>
                <span class="tarjeta-ultimo">${esc(f.ultimo_mensaje || "Todavía no escribió.")}</span>
                <span class="tarjeta-senales">${senales.join("")}</span>
            </button>`;
        }).join("");
    } catch(e) {
        div.innerHTML = '<em class="text-muted">No se pudo cargar el tablero de la clase.</em>';
    }
};

document.addEventListener("click", ev => {
    const tarjeta = ev.target.closest && ev.target.closest(".tarjeta-alumno");
    if(!tarjeta) return;
    const select = el("alumno-select");
    if(!select) return;
    select.value = tarjeta.dataset.alumno;
    select.dispatchEvent(new Event("change"));
    abrirPestana(null, "supervision");
});

let _tableroPendiente = null;
function refrescarTableroPronto() {
    if(_tableroPendiente) return;
    _tableroPendiente = setTimeout(() => { _tableroPendiente = null; cargarTableroClase(); }, 3000);
}
socket.on("chat_ia_update", refrescarTableroPronto);
socket.on("chat_docente_update", refrescarTableroPronto);
setInterval(() => { if(document.visibilityState === "visible") cargarTableroClase(); }, 30000);
setTimeout(cargarTableroClase, 1500);

function mostrarDeclaracionIA(texto) {
    const nota = document.getElementById("eval-declaracion-ia");
    if (!nota) return;
    nota.style.display = texto ? "block" : "none";
    nota.textContent = texto ? "Al cerrar la evaluación, el estudiante también va a leer: «" + texto + "»" : "";
}
