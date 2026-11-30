/* Módulos de la instalación (pestaña Administración). Solo la administración puede cambiarlos. */
(function () {
    "use strict";
    const caja = document.getElementById("modulos-lista");
    if (!caja) return;
    const RIESGO = {alto: "Posible alto riesgo", medio: "Riesgo medio", bajo: "Riesgo bajo", audio: "Usa audio"};
    const aviso = document.getElementById("modulos-aviso");
    let estado = null;

    function nodo(etiqueta, texto, clase) {
        const n = document.createElement(etiqueta);
        if (texto) n.textContent = texto;
        if (clase) n.className = clase;
        return n;
    }

    function fecha(t) {
        const m = String(t || "").match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}:\d{2})/);
        return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}` : String(t || "");
    }

    async function pedir(url, opciones) {
        const r = await fetch(url, Object.assign({cache: "no-store"}, opciones));
        const data = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(data.error || "No se pudo completar.");
        return data;
    }

    async function cambiar(m, encender, confirmo) {
        try {
            estado = await pedir(`/api/admin/modulos/${encodeURIComponent(m.clave)}`, {
                method: "POST", headers: {"Content-Type": "application/json"},
                body: JSON.stringify({activo: encender, confirmo: confirmo})});
            pintar();
            aviso.hidden = false;
        } catch (e) {
            alert(e.message);
            pintar();
        }
    }

    function confirmacion(m, fila) {
        const panel = nodo("div", "", "alert info modulo-confirmar");
        const etiqueta = nodo("label");
        etiqueta.style.cssText = "display:flex;gap:8px;align-items:flex-start;font-weight:600;";
        const casilla = nodo("input"); casilla.type = "checkbox"; casilla.style.cssText = "width:auto;margin-top:4px;";
        etiqueta.append(casilla, nodo("span", estado.confirmacion));
        const botones = nodo("div"); botones.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;";
        const si = nodo("button", "Encender el módulo"); si.type = "button"; si.disabled = true;
        const no = nodo("button", "Cancelar", "ghost"); no.type = "button";
        casilla.addEventListener("change", () => { si.disabled = !casilla.checked; });
        si.addEventListener("click", () => { si.disabled = true; cambiar(m, true, casilla.checked); });
        no.addEventListener("click", pintar);
        botones.append(si, no);
        panel.append(etiqueta, botones);
        fila.append(panel);
        casilla.focus();
    }

    function pintar() {
        caja.replaceChildren();
        estado.modulos.forEach(m => {
            const fila = nodo("div"); fila.dataset.modulo = m.clave;
            fila.style.cssText = "border-top:1px solid var(--border);padding:14px 0;";
            const cabeza = nodo("div"); cabeza.style.cssText = "display:flex;gap:10px;flex-wrap:wrap;align-items:center;justify-content:space-between;";
            const titulo = nodo("div"); titulo.style.cssText = "display:flex;gap:10px;flex-wrap:wrap;align-items:center;";
            const riesgo = nodo("span", RIESGO[m.riesgo] || m.riesgo);
            riesgo.style.cssText = "font-size:.75rem;font-weight:700;padding:2px 8px;border-radius:999px;border:1px solid currentColor;" +
                (m.riesgo === "alto" ? "color:#b01c2e;" : "color:var(--text-muted, #555);");
            titulo.append(nodo("strong", m.nombre), riesgo,
                nodo("span", m.bloqueo ? "No disponible" : (m.activo ? "● Encendido" : "○ Apagado")));
            cabeza.append(titulo);
            if (estado.puede_editar && !m.bloqueo) {
                const boton = nodo("button", m.activo ? "Apagar" : "Encender", m.activo ? "ghost" : "");
                boton.type = "button";
                boton.setAttribute("aria-label", `${m.activo ? "Apagar" : "Encender"} ${m.nombre}`);
                boton.addEventListener("click", () => {
                    if (!m.activo && m.riesgo === "alto") { boton.disabled = true; confirmacion(m, fila); return; }
                    if (m.activo && !confirm(`¿Apagar «${m.nombre}» para toda la instalación? Lo ya guardado no se borra.`)) return;
                    boton.disabled = true;
                    cambiar(m, !m.activo, false);
                });
                cabeza.append(boton);
            }
            fila.append(cabeza, nodo("p", m.que_hace), nodo("p", m.datos, "text-muted"));
            const pie = m.bloqueo || (m.ultimo_cambio
                ? `Último cambio: ${m.ultimo_cambio.usuario}, ${fecha(m.ultimo_cambio.t)}.`
                : `Sin cambios: ${m.de_fabrica ? "viene encendido" : "viene apagado"} en esta instalación.`);
            fila.append(nodo("small", pie, "text-muted"));
            caja.append(fila);
        });
        document.getElementById("modulos-permiso").hidden = estado.puede_editar;
    }

    document.getElementById("modulos-recargar").addEventListener("click", () => location.reload());
    pedir("/api/docente/modulos").then(d => { estado = d; pintar(); })
        .catch(() => { caja.textContent = "No se pudo cargar el estado de los módulos. Recargá la página."; });
})();
