/* Hitos del diálogo: el estudiante elige tres momentos; el servidor sortea uno más. */
(function () {
    const etapa = document.getElementById('hitos-etapa');
    const caja = document.getElementById('hitos-contenido');
    if (!etapa || !caja) return;

    const elegidos = new Map(); // mensaje_id -> explicación escrita
    const respuestas = new Map(); // clave de la pregunta -> respuesta escrita
    let datos = null;
    let cargando = false;

    function nodo(tag, clase, texto) {
        const n = document.createElement(tag);
        if (clase) n.className = clase;
        if (texto !== undefined) n.textContent = texto;
        return n;
    }

    function recortar(texto, largo) {
        const limpio = String(texto || '').replace(/\s+/g, ' ').trim();
        return limpio.length > largo ? limpio.slice(0, largo) + '…' : limpio;
    }

    function textoCompleto(item) {
        const cont = nodo('div', 'hito-texto');
        cont.append(nodo('strong', '', 'Vos: '), document.createTextNode(item.estudiante));
        const resp = nodo('div', 'hito-respuesta');
        resp.append(nodo('strong', '', item.respondio_docente ? 'Respuesta (con intervención docente):' : 'La IA:'));
        // Mismo formato y misma limpieza que el chat.
        const formato = nodo('div', 'markdown-body');
        formato.innerHTML = DOMPurify.sanitize(marked.parse(item.respuesta), cleanConfig);
        resp.append(formato);
        cont.append(resp);
        return cont;
    }

    function pintarConfirmados(h) {
        caja.replaceChildren();
        etapa.classList.add('completa');
        caja.append(nodo('p', 'alert info', 'Hitos confirmados. Tu docente empieza a leer por estos momentos y puede ver el diálogo completo.'));
        h.lista.forEach(item => {
            const tarjeta = nodo('div', 'hito-item');
            tarjeta.append(nodo('span', 'badge ' + (item.origen === 'azar' ? 'hito-azar' : 'alumno'),
                item.origen === 'azar' ? 'Sumado al azar' : 'Elegido por vos'),
                nodo('strong', '', ' Intercambio ' + item.numero), textoCompleto(item));
            if (item.motivo) {
                const motivo = nodo('div', 'hito-motivo');
                motivo.append(nodo('strong', '', 'Por qué es un hito: '), document.createTextNode(item.motivo));
                tarjeta.append(motivo);
            }
            caja.append(tarjeta);
        });
        if (h.aprendizaje.length) {
            const bloque = nodo('div', 'hito-item hitos-aprendizaje');
            bloque.append(nodo('h4', '', 'Cómo aprendiste'));
            h.aprendizaje.forEach(a => bloque.append(nodo('strong', '', a.pregunta), nodo('p', 'hito-motivo', a.respuesta)));
            caja.append(bloque);
        }
    }

    function actualizarEstado() {
        const casillas = caja.querySelectorAll('input[type="checkbox"]');
        casillas.forEach(c => { c.disabled = !c.checked && elegidos.size >= datos.elegir; });
        const listos = [...elegidos.values()].filter(m => m.trim().length >= datos.motivo_minimo).length;
        const estado = caja.querySelector('.hitos-estado');
        const boton = caja.querySelector('.hitos-confirmar');
        const contestadas = datos.preguntas.filter(p => (respuestas.get(p.clave) || '').trim().length >= datos.motivo_minimo).length;
        if (estado) estado.textContent = `Elegidos: ${elegidos.size} de ${datos.elegir}. Con explicación suficiente: ${listos}. ` +
            `Preguntas respondidas: ${contestadas} de ${datos.preguntas.length}.`;
        if (boton) boton.disabled = !(elegidos.size === datos.elegir && listos === datos.elegir && contestadas === datos.preguntas.length);
    }

    function pintarSeleccion() {
        caja.replaceChildren();
        const total = datos.intercambios.length;
        if (total < datos.elegir) {
            caja.append(nodo('p', 'alert info',
                `Vas a poder elegir cuando tengas al menos ${datos.elegir} intercambios con la IA. Llevás ${total}.`));
            return;
        }
        const lista = nodo('div', 'hitos-lista');
        datos.intercambios.forEach(item => {
            const tarjeta = nodo('div', 'hito-item');
            const etiqueta = nodo('label', 'hito-titulo');
            const casilla = document.createElement('input');
            casilla.type = 'checkbox';
            casilla.checked = elegidos.has(item.mensaje_id);
            etiqueta.append(casilla, nodo('span', '', `Intercambio ${item.numero}: ${recortar(item.estudiante, 140)}`));
            const detalle = document.createElement('details');
            detalle.append(nodo('summary', '', 'Ver el intercambio completo'), textoCompleto(item));
            const motivo = nodo('div', 'hito-motivo');
            const id = 'hito-motivo-' + item.mensaje_id;
            const rotulo = nodo('label', '', '¿Por qué es un hito? Qué buscabas, qué descartaste o qué reformulaste.');
            rotulo.htmlFor = id;
            const area = document.createElement('textarea');
            area.id = id;
            area.rows = 3;
            area.maxLength = datos.motivo_maximo;
            area.value = elegidos.get(item.mensaje_id) || '';
            area.placeholder = `Mínimo ${datos.motivo_minimo} caracteres.`;
            motivo.append(rotulo, area);
            motivo.hidden = !casilla.checked;
            casilla.addEventListener('change', () => {
                if (casilla.checked) elegidos.set(item.mensaje_id, area.value);
                else elegidos.delete(item.mensaje_id);
                motivo.hidden = !casilla.checked;
                actualizarEstado();
            });
            area.addEventListener('input', () => {
                elegidos.set(item.mensaje_id, area.value);
                actualizarEstado();
            });
            tarjeta.append(etiqueta, detalle, motivo);
            lista.append(tarjeta);
        });
        const aprendizaje = nodo('div', 'hitos-aprendizaje');
        aprendizaje.append(nodo('h4', '', 'Cómo aprendiste'),
            nodo('p', 'text-muted', 'No hay respuestas correctas: sirven para que reconozcas qué te funciona al aprender.'));
        datos.preguntas.forEach(p => {
            const id = 'hito-pregunta-' + p.clave;
            const rotulo = nodo('label', '', p.texto);
            rotulo.htmlFor = id;
            const area = document.createElement('textarea');
            area.id = id;
            area.rows = 3;
            area.maxLength = datos.motivo_maximo;
            area.value = respuestas.get(p.clave) || '';
            area.placeholder = `Mínimo ${datos.motivo_minimo} caracteres.`;
            area.addEventListener('input', () => {
                respuestas.set(p.clave, area.value);
                actualizarEstado();
            });
            aprendizaje.append(rotulo, area);
        });
        const estado = nodo('p', 'text-muted hitos-estado');
        estado.setAttribute('role', 'status');
        const boton = nodo('button', 'ghost hitos-confirmar', 'Confirmar mis hitos y respuestas');
        boton.type = 'button';
        boton.addEventListener('click', () => confirmar(boton));
        caja.append(lista, aprendizaje, estado, boton);
        actualizarEstado();
    }

    async function confirmar(boton) {
        const aviso = 'Una vez confirmados no se pueden cambiar. El sistema va a sumar un momento al azar. ¿Confirmás?';
        if (!window.confirm(aviso)) return;
        boton.disabled = true;
        try {
            const res = await fetch('/api/alumno/hitos', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    elegidos: [...elegidos].map(([mensaje_id, motivo]) => ({ mensaje_id, motivo })),
                    aprendizaje: Object.fromEntries(respuestas)
                })
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(data.error || 'No se pudieron guardar los hitos.');
            // Sin recargar la página: la entrega que se esté escribiendo no se pierde.
            datos = data;
            pintarConfirmados(data.confirmados);
        } catch (e) {
            boton.disabled = false;
            window.alert(e.message);
        }
    }

    async function cargar() {
        if (cargando || (datos && datos.confirmados)) return;
        cargando = true;
        try {
            const res = await fetch('/api/alumno/hitos', { cache: 'no-store' });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(data.error || 'No se pudo cargar tu diálogo.');
            const cambio = !datos || data.confirmados || data.intercambios.length !== datos.intercambios.length;
            datos = data;
            if (data.confirmados) pintarConfirmados(data.confirmados);
            else if (cambio) pintarSeleccion();
        } catch (e) {
            caja.replaceChildren(nodo('p', 'alert danger', e.message));
            datos = null;
        } finally {
            cargando = false;
        }
    }

    document.querySelectorAll('[data-ir-a-hitos]').forEach(enlace => enlace.addEventListener('click', ev => {
        ev.preventDefault();
        window.abrirPestanaDesdeRecorrido('entrega');
        etapa.scrollIntoView({ block: 'start' });
    }));

    // La lista se actualiza cada vez que la etapa vuelve a verse.
    if ('IntersectionObserver' in window) {
        new IntersectionObserver(entradas => { if (entradas.some(e => e.isIntersecting)) cargar(); }).observe(etapa);
    }
    cargar();
})();
