// Propuesta de la IA para consigna y criterios. No guarda nada: el docente la pasa al formulario y decide.
(function () {
    const $ = id => document.getElementById(id);
    const boton = $("btn-disenar");
    if (!boton) return;
    const estado = $("diseno-estado"), vista = $("diseno-propuesta"), usar = $("btn-usar-diseno");
    let propuesta = null;

    boton.addEventListener("click", async () => {
        const pedido = {};
        ["tema", "proposito", "objetivos", "destinatarios"].forEach(k => pedido[k] = $("diseno-" + k).value.trim());
        if (!pedido.tema || !pedido.proposito || !pedido.objetivos) {
            estado.textContent = "Completá tema, propósito y objetivos.";
            return;
        }
        boton.disabled = true;
        estado.textContent = "Armando la propuesta…";
        try {
            const res = await fetch("/api/docente/disenar_actividad", {
                method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(pedido)
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(data.error || "No se pudo armar la propuesta.");
            propuesta = data;
            const otros = (data.otros_instrumentos || []).map(x => "• " + x).join("\n");
            vista.textContent = [
                "CONSIGNA\n" + data.consigna,
                data.preguntas_guia && "PREGUNTAS GUÍA\n" + data.preguntas_guia,
                "CRITERIOS Y NIVELES\n" + data.rubrica,
                otros && "OTROS INSTRUMENTOS POSIBLES\n" + otros
            ].filter(Boolean).join("\n\n");
            vista.hidden = usar.hidden = false;
            estado.textContent = "Es un borrador: revisalo, cambiá lo que quieras y decidí vos.";
        } catch (e) {
            estado.textContent = e.message;
        } finally {
            boton.disabled = false;
        }
    });

    usar.addEventListener("click", () => {
        if (!propuesta) return;
        const campos = [["caso_consigna", propuesta.consigna], ["caso_preguntas", propuesta.preguntas_guia],
                        ["caso_rubrica", propuesta.rubrica]].filter(([, texto]) => texto);
        if (campos.some(([id]) => $(id).value.trim()) &&
            !confirm("Esto reemplaza la consigna, las preguntas guía y la rúbrica del formulario. ¿Seguir?")) return;
        campos.forEach(([id, texto]) => $(id).value = texto);
        const editor = $("editor-criterios");
        if (editor) editor.open = false;
        estado.textContent = "Pasado al formulario. Revisalo y tocá «Guardar Caso» cuando esté como querés.";
    });
})();
