// Propuestas de la IA, por separado, para la actividad y para los criterios. No guardan nada: el docente decide.
(function () {
    const $ = id => document.getElementById(id);

    function ayuda({ boton, ruta, pedido, falta, texto, campos, aviso, estado, vista, usar }) {
        if (!$(boton)) return;
        let propuesta = null;
        $(boton).addEventListener("click", async () => {
            const datos = pedido();
            const error = falta(datos);
            if (error) { $(estado).textContent = error; return; }
            $(boton).disabled = true;
            $(estado).textContent = "Armando la propuesta…";
            try {
                const res = await fetch(ruta, {
                    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(datos)
                });
                const data = await res.json().catch(() => ({}));
                if (!res.ok) throw new Error(data.error || "No se pudo armar la propuesta.");
                propuesta = data;
                $(vista).textContent = texto(data);
                $(vista).hidden = $(usar).hidden = false;
                $(estado).textContent = "Es un borrador: revisalo, cambiá lo que quieras y decidí vos.";
            } catch (e) {
                $(estado).textContent = e.message;
            } finally {
                $(boton).disabled = false;
            }
        });
        $(usar).addEventListener("click", () => {
            if (!propuesta) return;
            const nuevos = campos.map(([id, clave]) => [id, propuesta[clave]]).filter(([, valor]) => valor);
            if (nuevos.some(([id]) => $(id).value.trim()) && !confirm(aviso)) return;
            nuevos.forEach(([id, valor]) => $(id).value = valor);
            const editor = $("editor-criterios");
            if (editor) editor.open = false;
            $(estado).textContent = "Pasado al formulario. Revisalo y tocá «Guardar Caso» cuando esté como querés.";
        });
    }

    ayuda({
        boton: "btn-disenar", ruta: "/api/docente/disenar_actividad",
        estado: "diseno-estado", vista: "diseno-propuesta", usar: "btn-usar-diseno",
        pedido: () => Object.fromEntries(["tema", "proposito", "objetivos", "destinatarios"]
            .map(k => [k, $("diseno-" + k).value.trim()])),
        falta: d => (d.tema && d.proposito && d.objetivos) ? "" : "Completá tema, propósito y objetivos.",
        texto: d => {
            const otros = (d.otros_instrumentos || []).map(x => "• " + x).join("\n");
            return ["CONSIGNA\n" + d.consigna,
                    d.preguntas_guia && "PREGUNTAS GUÍA\n" + d.preguntas_guia,
                    otros && "OTROS INSTRUMENTOS POSIBLES\n" + otros].filter(Boolean).join("\n\n");
        },
        campos: [["caso_consigna", "consigna"], ["caso_preguntas", "preguntas_guia"]],
        aviso: "Esto reemplaza la consigna y las preguntas guía del formulario. ¿Seguir?"
    });

    ayuda({
        boton: "btn-criterios-ia", ruta: "/api/docente/disenar_criterios",
        estado: "criterios-ia-estado", vista: "criterios-ia-propuesta", usar: "btn-usar-criterios",
        pedido: () => ({ consigna: $("caso_consigna").value.trim(), objetivos: $("criterios-ia-objetivos").value.trim() }),
        falta: d => d.consigna ? "" : "Primero escribí la consigna.",
        texto: d => "CRITERIOS Y NIVELES\n" + d.rubrica,
        campos: [["caso_rubrica", "rubrica"]],
        aviso: "Esto reemplaza el texto actual de la rúbrica. ¿Seguir?"
    });
})();
