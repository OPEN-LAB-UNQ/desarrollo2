/* Lista del curso por criterios. La IA señala citas y qué comprobar; la nota es la que puso el docente. */
(function () {
    const panel = document.getElementById('pestana-lista');
    const caja = document.getElementById('lista-curso');
    if (!panel || !caja) return;

    const SIMULTANEAS = 2;
    const ESTADOS = { lista: 'Preparadas', desactualizada: 'Hay cambios', pendiente: 'Sin preparar', sin_registro: 'Sin registro' };
    let datos = null;
    let orden = 'nombre';
    let criterio = '';
    let abiertos = new Set();
    let preparando = false;
    let detener = false;
    let avance = '';

    function nodo(tag, clase, texto) {
        const n = document.createElement(tag);
        if (clase) n.className = clase;
        if (texto !== undefined) n.textContent = texto;
        return n;
    }

    function boton(texto, clase, accion) {
        const b = nodo('button', clase, texto);
        b.type = 'button';
        b.addEventListener('click', accion);
        return b;
    }

    async function pedir(url, opciones) {
        const res = await fetch(url, Object.assign({ cache: 'no-store' }, opciones));
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            const error = new Error(data.error || (res.status === 429 ? 'Se alcanzó el límite de consultas por hora o por día.' : 'No se pudo completar el pedido.'));
            error.status = res.status;
            throw error;
        }
        return data;
    }

    const enviar = (url, cuerpo) => pedir(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo) });

    async function cargar() {
        if (preparando) return;
        try {
            datos = await pedir('/api/docente/lista_curso');
            pintar();
        } catch (e) {
            caja.replaceChildren(nodo('p', 'alert danger', e.message));
        }
    }

    function porPreparar() {
        return datos.estudiantes.filter(f => f.estado_evidencias === 'pendiente' || f.estado_evidencias === 'desactualizada');
    }

    function notaTexto(f) {
        if (!f.evaluacion || f.evaluacion.nota_10 === null) return 'Sin evaluar';
        return `${f.evaluacion.nota_10}/10${f.evaluacion.estado === 'cerrada' ? '' : ' (borrador)'}`;
    }

    function ordenados() {
        const filas = datos.estudiantes.slice();
        const nombre = (a, b) => a.alumno.localeCompare(b.alumno, 'es');
        const cerrada = f => (f.evaluacion && f.evaluacion.estado === 'cerrada' ? 1 : 0);
        const nota = f => (f.evaluacion && f.evaluacion.nota_10 !== null ? f.evaluacion.nota_10 : -1);
        if (orden === 'pendientes') return filas.sort((a, b) => cerrada(a) - cerrada(b) || nombre(a, b));
        if (orden === 'nota') return filas.sort((a, b) => nota(b) - nota(a) || nombre(a, b));
        return filas.sort(nombre);
    }

    function pintarCriterios() {
        const bloque = nodo('div', 'lista-criterios');
        const origen = { propios: 'Tus criterios para esta actividad', rubrica: 'Criterios tomados de la rúbrica del caso',
            generales: 'Criterios generales (el caso no tiene una rúbrica por criterios)' }[datos.criterios_origen];
        bloque.append(nodo('strong', '', origen + ':'));
        const lista = nodo('ul');
        datos.criterios.forEach(c => lista.append(nodo('li', '', c.descripcion && c.descripcion !== c.nombre ? `${c.nombre}: ${c.descripcion}` : c.nombre)));
        bloque.append(lista);
        if (!datos.puede_editar) return bloque;
        const editor = nodo('details');
        editor.id = 'lista-editor';
        editor.append(nodo('summary', '', datos.criterios_origen === 'propios' ? 'Cambiar mis criterios' : 'Usar mis propios criterios'));
        const rotulo = nodo('label', '', 'Un criterio por línea, así: Nombre: qué querés mirar');
        rotulo.htmlFor = 'lista-criterios-texto';
        const area = document.createElement('textarea');
        area.id = 'lista-criterios-texto';
        area.rows = 5;
        area.maxLength = 1500;
        area.value = datos.criterios_texto;
        area.placeholder = 'Uso de los datos: si apoya sus decisiones en datos del caso\nAlternativas: qué descartó y por qué';
        const acciones = nodo('div', 'lista-acciones');
        const guardar = async texto => {
            try {
                await enviar('/api/docente/lista_curso/criterios', { session_id: datos.session_id, texto });
                criterio = '';
                // Cerrado, al volver a dibujar no recupera el texto anterior.
                editor.open = false;
                await cargar();
            } catch (e) { window.alert(e.message); }
        };
        acciones.append(boton('Guardar criterios', 'ghost', () => guardar(area.value)));
        if (datos.criterios_origen === 'propios') acciones.append(boton('Volver a la rúbrica del caso', 'ghost', () => guardar('')));
        editor.append(rotulo, area, nodo('p', 'text-muted', 'Se usan solo en esta lista: no cambian la rúbrica ni el formulario con el que ponés la nota.'), acciones);
        bloque.append(editor);
        return bloque;
    }

    function selector(id, texto, opciones, valor, alCambiar) {
        const cont = nodo('label', 'lista-selector', texto + ' ');
        const sel = document.createElement('select');
        sel.id = id;
        opciones.forEach(([v, t]) => sel.append(new Option(t, v)));
        sel.value = valor;
        sel.addEventListener('change', () => alCambiar(sel.value));
        cont.append(sel);
        return cont;
    }

    function pintarControles() {
        const cont = nodo('div', 'lista-acciones');
        const faltan = porPreparar().length;
        if (datos.analisis_activo && datos.puede_editar) {
            if (preparando) {
                cont.append(boton('Detener', 'ghost lista-detener', () => { detener = true; }));
            } else {
                const b = boton(`Preparar evidencias de quienes faltan (${faltan})`, 'lista-preparar', prepararTodos);
                b.disabled = !faltan;
                cont.append(b);
            }
        }
        const nombres = [...new Set(datos.criterios.map(c => c.nombre))];
        cont.append(
            selector('lista-orden', 'Ordenar por', [['nombre', 'Nombre'], ['pendientes', 'Falta evaluar primero'], ['nota', 'Tu nota']], orden, v => { orden = v; pintar(); }),
            selector('lista-criterio', 'Mirar', [['', 'Todos los criterios'], ...nombres.map(n => [n, n])], criterio, v => { criterio = v; pintar(); }),
            boton('Actualizar', 'ghost', cargar));
        const estado = nodo('p', 'text-muted lista-avance', avance);
        estado.setAttribute('role', 'status');
        const todo = nodo('div');
        todo.append(cont, estado);
        return todo;
    }

    function puntos(titulo, valores) {
        const cont = nodo('div', 'lista-puntos');
        cont.append(nodo('strong', '', titulo));
        if (!valores || !valores.length) {
            cont.append(nodo('div', 'text-muted', 'No se encontraron pasajes en la parte revisada.'));
            return cont;
        }
        const ul = nodo('ul');
        valores.forEach(v => ul.append(nodo('li', '', String(v))));
        cont.append(ul);
        return cont;
    }

    function detalle(f) {
        const cont = nodo('div', 'lista-detalle');
        const e = f.evidencias;
        if (f.estado_evidencias === 'desactualizada') {
            cont.append(nodo('p', 'alert info', 'Desde que se prepararon hubo mensajes nuevos, cambió la entrega o cambiaron los criterios.'));
        }
        if (e) {
            const elegidos = (e.nombres || []).filter(c => !criterio || c.nombre === criterio);
            if (!elegidos.length) cont.append(nodo('p', 'text-muted', 'Estas evidencias se prepararon con otros criterios.'));
            elegidos.forEach(c => {
                const item = (e.criterios || {})[c.id] || {};
                const bloque = nodo('div', 'lista-criterio-bloque');
                const origenes = e.origenes || {};
                // Solo el pasaje (y su aviso, si lo tiene), también para lo guardado con el formato anterior.
                const pasajes = (item.pasajes || [...(item.a_favor || []), ...(item.en_contra || [])]).map(String).flatMap(texto => {
                    const cita = (texto.match(/«([^»]+)»/) || [])[1];
                    if (!cita) return [];
                    const avisos = texto.split('⚠').slice(1).map(a => ` ⚠ ${a.trim()}`).join('');
                    return [`«${cita}»${origenes[cita] ? ` — ${origenes[cita]}` : ''}${avisos}`];
                });
                bloque.append(nodo('h4', '', c.nombre), puntos('Pasajes del registro', [...new Set(pasajes)]));
                if (item.comprobar) {
                    const p = nodo('p');
                    p.append(nodo('strong', '', 'Para comprobar: '), document.createTextNode(item.comprobar));
                    bloque.append(p);
                }
                cont.append(bloque);
            });
            if (e.limites && !criterio) cont.append(nodo('p', 'text-muted', 'Límites: ' + e.limites));
        } else {
            cont.append(nodo('p', 'text-muted', f.estado_evidencias === 'sin_registro'
                ? 'Todavía no hay diálogo ni entrega para mirar.' : 'Todavía no se prepararon las evidencias.'));
        }
        const acciones = nodo('div', 'lista-acciones');
        if (datos.analisis_activo && datos.puede_editar && f.estado_evidencias !== 'sin_registro') {
            const b = boton(e ? 'Volver a preparar' : 'Preparar evidencias', 'ghost', async () => {
                b.disabled = true;
                b.textContent = 'Preparando…';
                try { await prepararUno(f.alumno); pintar(); } catch (error) { window.alert(error.message); pintar(); }
            });
            b.disabled = preparando;
            acciones.append(b);
        }
        acciones.append(boton('Abrir su recorrido y evaluar', 'ghost', () => {
            const select = document.getElementById('alumno-select');
            if (!select) return;
            select.value = f.alumno;
            select.dispatchEvent(new Event('change'));
            window.irASeccionAlumno('panel-evaluacion-docente');
        }));
        cont.append(acciones);
        return cont;
    }

    function pintarTabla() {
        const envoltura = nodo('div', 'lista-tabla');
        const tabla = nodo('table', 'guia-table');
        const cabeza = nodo('tr');
        ['Estudiante', 'Diálogo', 'Hitos', 'Entrega', 'Evidencias', 'Tu nota', ''].forEach(t => {
            const th = nodo('th', '', t);
            th.scope = 'col';
            if (!t) th.setAttribute('aria-label', 'Ver el detalle');
            cabeza.append(th);
        });
        const thead = nodo('thead');
        thead.append(cabeza);
        const cuerpo = nodo('tbody');
        ordenados().forEach(f => {
            const fila = nodo('tr', 'lista-fila');
            fila.dataset.alumno = f.alumno;
            // Con un criterio elegido se abren todas las filas que tienen evidencias, para compararlas de corrido.
            const abierta = abiertos.has(f.alumno) || Boolean(criterio && f.evidencias);
            const ver = boton(abierta ? 'Cerrar' : 'Ver', 'ghost lista-ver', () => {
                if (abiertos.has(f.alumno)) abiertos.delete(f.alumno); else abiertos.add(f.alumno);
                pintar();
            });
            ver.setAttribute('aria-expanded', String(abierta));
            ver.setAttribute('aria-label', `${abierta ? 'Cerrar' : 'Ver'} el detalle de ${f.alumno}`);
            ver.hidden = Boolean(criterio && f.evidencias);
            [['Estudiante', f.alumno], ['Diálogo', String(f.intercambios)], ['Hitos', f.hitos ? 'Sí' : 'No'],
                ['Entrega', f.entrego ? 'Sí' : 'No'], ['Evidencias', ESTADOS[f.estado_evidencias]], ['Tu nota', notaTexto(f)]]
                .forEach(([rotulo, t]) => {
                    const td = nodo('td', '', t);
                    td.dataset.rotulo = rotulo;
                    fila.append(td);
                });
            const celda = nodo('td');
            celda.append(ver);
            fila.append(celda);
            cuerpo.append(fila);
            if (abierta) {
                const extra = nodo('tr');
                const td = nodo('td');
                td.colSpan = 7;
                td.append(detalle(f));
                extra.append(td);
                cuerpo.append(extra);
            }
        });
        tabla.append(thead, cuerpo);
        envoltura.append(tabla);
        return envoltura;
    }

    function pintar() {
        const editorAbierto = caja.querySelector('#lista-editor')?.open;
        const borrador = caja.querySelector('#lista-criterios-texto')?.value;
        const partes = [pintarCriterios()];
        if (!datos.analisis_activo) {
            partes.push(nodo('p', 'alert info', 'Esta instalación tiene desactivado el análisis con IA de cada estudiante: la lista muestra solo el avance y tus notas.'));
        }
        partes.push(pintarControles());
        if (!datos.estudiantes.length) partes.push(nodo('p', 'text-muted', 'Todavía no hay estudiantes en esta actividad.'));
        else partes.push(pintarTabla());
        if (datos.ocultos) partes.push(nodo('p', 'text-muted', `Estudiantes ocultos que no se muestran: ${datos.ocultos}.`));
        caja.replaceChildren(...partes);
        if (editorAbierto) {
            caja.querySelector('#lista-editor').open = true;
            caja.querySelector('#lista-criterios-texto').value = borrador;
        }
    }

    async function prepararUno(alumno) {
        const data = await enviar('/api/docente/lista_curso/preparar', { session_id: datos.session_id, alumno_id: alumno });
        const i = datos.estudiantes.findIndex(f => f.alumno === alumno);
        if (i >= 0) datos.estudiantes[i] = data.estudiante;
    }

    async function prepararTodos() {
        const cola = porPreparar().map(f => f.alumno);
        if (!cola.length) return;
        const cuantas = cola.length === 1 ? 'Se va a hacer 1 consulta a la IA. ' : `Se van a hacer ${cola.length} consultas a la IA, una por estudiante. `;
        const aviso = cuantas +
            'Podés detenerlo; si cerrás esta pantalla, lo ya preparado queda guardado. ¿Continuar?';
        if (!window.confirm(aviso)) return;
        preparando = true;
        detener = false;
        const total = cola.length;
        let hechas = 0, fallas = 0, seguidas = 0, motivo = '';
        const progreso = () => { avance = `Preparadas ${hechas} de ${total}${fallas ? `; ${fallas} con error` : ''}…`; };
        progreso();
        pintar();
        async function trabajar() {
            while (cola.length && !detener) {
                const alumno = cola.shift();
                try {
                    await prepararUno(alumno);
                    hechas += 1;
                    seguidas = 0;
                } catch (e) {
                    fallas += 1;
                    seguidas += 1;
                    motivo = e.message;
                    // Sin permiso, con el límite alcanzado o con la IA caída no tiene sentido seguir pidiendo.
                    if (e.status === 403 || e.status === 429 || seguidas >= 3) detener = true;
                }
                progreso();
                pintar();
            }
        }
        await Promise.all(Array.from({ length: SIMULTANEAS }, trabajar));
        preparando = false;
        avance = `${detener ? 'Se detuvo' : 'Terminó'}: ${hechas} de ${total} preparadas${fallas ? `, ${fallas} con error (${motivo})` : ''}.`;
        await cargar();
    }

    // La lista se carga cuando se abre la pestaña.
    document.querySelector('.tab-btn[data-tab="lista"]')?.addEventListener('click', cargar);
    if (new URLSearchParams(window.location.search).get('tab') === 'lista') {
        window.addEventListener('load', () => { window.abrirPestana(null, 'lista', { silent: true }); cargar(); });
    }
})();
