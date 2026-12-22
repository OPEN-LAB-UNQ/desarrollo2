(function () {
  'use strict';
  var CLAVE = 'd2demo_intentos_v3';
  var $ = function (id) { return document.getElementById(id); };
  var caso = null;
  var iaDisponible = document.body.getAttribute('data-ia-real') === '1';
  var est = null;

  // ---------- utilidades ----------
  function el(tag, clase, texto) {
    var n = document.createElement(tag);
    if (clase) n.className = clase;
    if (texto !== undefined) n.textContent = texto;
    return n;
  }
  function vaciar(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function leerHistorial() {
    try { var v = JSON.parse(localStorage.getItem(CLAVE) || '[]'); return Array.isArray(v) ? v : []; } catch (e) { return []; }
  }
  function guardarHistorial(lista) {
    try { localStorage.setItem(CLAVE, JSON.stringify(lista.slice(-10))); } catch (e) { /* sin almacenamiento: sigue funcionando */ }
  }
  function mensaje(chat, rol, de, texto) {
    var m = el('div', 'msg' + (rol ? ' ' + rol : ''));
    var cab = el('div'); cab.style.marginBottom = '6px';
    cab.appendChild(el('strong', rol ? 'rol-' + rol : '', de + ':'));
    var cuerpo = el('div', 'markdown-body'); cuerpo.appendChild(el('p', '', texto));
    m.appendChild(cab); m.appendChild(cuerpo);
    chat.appendChild(m); chat.scrollTop = chat.scrollHeight;
    return m;
  }
  function nota(chat, texto) {
    var m = el('div', 'msg nota', texto); chat.appendChild(m); chat.scrollTop = chat.scrollHeight; return m;
  }
  // Donde la aplicación real tiene un campo de texto, la demostración muestra frases para elegir.
  function opciones(cont, lista, alElegir, deshabilitar) {
    vaciar(cont);
    lista.forEach(function (op, i) {
      var b = el('button', 'ghost opcion-demo', op.texto); b.type = 'button';
      b.disabled = !!deshabilitar;
      b.addEventListener('click', function () { alElegir(i); });
      cont.appendChild(b);
    });
  }
  function modoElegido() { return document.querySelector('input[name="modo"]:checked').value; }
  function turnos() { return caso.dialogo.turnos; }
  function puedeEntregar() { return est.partida !== null && est.ruta.length >= caso.minimo_turnos; }
  // Pausa breve antes de cada mensaje de la IA, un poco más larga cuanto más largo es: que se llegue a leer.
  function demora(texto) { return Math.min(1800, 700 + String(texto).length * 4); }
  var PAUSA_PREGUNTA = 900;

  // ---------- que no se olvide guardar ----------
  // Elegida una frase, el botón de guardar se destaca y un aviso dice qué falta.
  function marcarElegida(id, elegida) {
    Array.prototype.forEach.call($(id).querySelectorAll('button'), function (b, j) {
      b.classList.toggle('elegida', j === elegida); b.setAttribute('aria-pressed', j === elegida ? 'true' : 'false');
    });
  }
  function pendiente(etapa, texto) {
    var b = $(etapa + '-guardar'), aviso = $(etapa + '-aviso');
    b.disabled = false; b.classList.remove('ghost'); b.classList.remove('guardar-pendiente');
    void b.offsetWidth; // reinicia la animación si ya estaba destacado
    b.classList.add('guardar-pendiente');
    if (!aviso) {
      aviso = el('p', 'falta-guardar'); aviso.id = etapa + '-aviso'; aviso.setAttribute('role', 'status');
      b.parentNode.insertBefore(aviso, b);
    }
    aviso.textContent = texto;
    b.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  function sinPendiente(etapa) {
    var b = $(etapa + '-guardar'), aviso = $(etapa + '-aviso');
    b.classList.remove('guardar-pendiente'); b.classList.add('ghost');
    if (aviso) aviso.parentNode.removeChild(aviso);
  }

  // ---------- navegación entre etapas ----------
  function abrir(tab) {
    Array.prototype.forEach.call(document.querySelectorAll('.pestana'), function (p) { p.classList.remove('activa'); });
    Array.prototype.forEach.call(document.querySelectorAll('.tab-btn'), function (b) { b.classList.toggle('activo', b.getAttribute('data-tab') === tab); });
    $('pestana-' + tab).classList.add('activa');
    window.scrollTo({ top: 0 });
  }
  // Con un punto de partida elegido y sin guardar no se avanza: se vuelve ahí y se recuerda.
  function irA(tab) {
    if (est && est.partida === null && est.partidaSel !== null && tab !== 'resumen' && tab !== 'partida') {
      abrir('partida'); pendiente('partida', 'Antes de seguir, guardá tu punto de partida.');
      $('partida-guardar').focus({ preventScroll: true });
      $('partida-guardar').scrollIntoView({ behavior: 'smooth', block: 'center' });
      return;
    }
    abrir(tab);
  }
  function marcarHechas() {
    var hechas = { partida: est.partida !== null, individual: est.ruta.length >= caso.minimo_turnos, debate: est.debate !== null, entrega: est.entrega !== null };
    Array.prototype.forEach.call(document.querySelectorAll('.tab-btn'), function (b) {
      b.classList.toggle('hecha', !!hechas[b.getAttribute('data-tab')]);
    });
  }

  // ---------- evidencias que ve el docente ----------
  function evidenciaCount() {
    var n = 0;
    est.ruta.forEach(function (eleccion, i) { if (turnos()[i].opciones[eleccion].evidencia) n += 1; });
    return n;
  }
  function umbralAlto() { return turnos().length - 1; }
  function posturaFinal() { return est.entrega === null ? null : caso.entrega.opciones[est.entrega].postura; }
  function actualizarResumen() {
    $('r-ia').textContent = est.ruta.length;
    $('r-docente').textContent = est.docPreg.length;
    $('r-recibidas').textContent = est.entrega !== null ? 1 : 0;
    $('r-enviadas').textContent = est.paresEnviado ? 1 : 0;
    $('r-entrega').textContent = est.entrega !== null ? 'Guardada' : '—';
    $('r-evaluacion').textContent = est.entrega !== null ? 'Devuelta' : '—';
    var dev = $('r-devolucion');
    if (est.entrega !== null) {
      var n = evidenciaCount(), alto = umbralAlto();
      var lectura = n >= alto ? caso.lectura_evidencia.alta : (n === alto - 1 ? caso.lectura_evidencia.media : caso.lectura_evidencia.baja);
      $('r-devolucion-texto').textContent = caso.devolucion[posturaFinal()] + '\n\n' + lectura;
      dev.style.display = 'block';
    } else { dev.style.display = 'none'; }
  }
  function actualizarVistaDocente() {
    var items = [];
    if (est.partida !== null) items.push('Punto de partida: ' + caso.partida.opciones[est.partida].senal + '.');
    est.ruta.forEach(function (eleccion, i) { items.push('Conversación con la IA, intercambio ' + (i + 1) + ': ' + turnos()[i].opciones[eleccion].senal + '.'); });
    if (est.docPreg.length) items.push('Consultas al docente: ' + est.docPreg.length + '.');
    if (est.debate !== null) items.push('Debate grupal: ' + caso.debate.opciones[est.debate].senal + '.');
    if (est.entrega !== null) items.push('Entrega: ' + caso.entrega.opciones[est.entrega].senal + '.');
    if (est.reflexion !== null) items.push('Reflexión: ' + caso.reflexion.opciones[est.reflexion].senal + '.');
    if (est.comprobacion !== null) items.push('Comprobación sin IA: ' + caso.comprobacion.opciones[est.comprobacion].senal + '.');
    if (est.paresEnviado) items.push('Revisión de pares: ' + caso.pares.comentarios[est.paresCom].senal + '.');
    var lista = $('vista-lista'); vaciar(lista);
    items.forEach(function (t) { lista.appendChild(el('li', '', t)); });
    $('vista-docente').hidden = items.length === 0;
    $('vista-lectura').textContent = est.entrega !== null ? caso.nota_docente : '';
  }
  function actualizarTodo() { actualizarResumen(); actualizarVistaDocente(); marcarHechas(); }

  // ---------- historial de intentos ----------
  function registrarIntento() {
    var h = leerHistorial(), reg = { id: est.id, f: new Date().toISOString().slice(0, 16).replace('T', ' '), m: est.modo, p: posturaFinal(), e: evidenciaCount(), n: turnos().length, c: est.comprobacion !== null };
    var i = h.findIndex(function (x) { return x.id === est.id; });
    if (i >= 0) h[i] = reg; else h.push(reg);
    guardarHistorial(h);
  }
  function mostrarHistorial() {
    var h = leerHistorial(), ol = $('lista-intentos'); vaciar(ol);
    h.forEach(function (it) {
      ol.appendChild(el('li', '', it.f + ' · ' + (it.m === 'ia' ? 'IA real' : 'predefinida') + ' · recomendaste ' + ((caso && caso.posturas[it.p]) || '—') + ' · evidencia ' + it.e + '/' + it.n + (it.c ? ' · recorrido completo' : '')));
    });
    $('historial').hidden = h.length === 0;
  }

  // ---------- 2. punto de partida ----------
  function renderPartida() {
    var p = caso.partida;
    $('partida-titulo').textContent = p.titulo; $('partida-ayuda').textContent = p.ayuda;
    opciones($('partida-opciones'), p.opciones, function (i) {
      est.partidaSel = i; $('partida-texto').value = p.opciones[i].texto;
      marcarElegida('partida-opciones', i); pendiente('partida', 'Falta un paso: guardá tu punto de partida.');
    });
  }
  function guardarPartida() {
    if (est.partidaSel === null) return;
    est.partida = est.partidaSel; sinPendiente('partida');
    vaciar($('partida-opciones')); $('partida-guardar').hidden = true; $('partida-ok').hidden = false;
    $('partida-bloque').classList.add('completa');
    renderDialogo(); renderEntrega(); actualizarTodo();
  }

  // ---------- 3. diálogo con la IA (varios intercambios) y chat con el docente ----------
  function renderDialogo() {
    var T = turnos(), pausada = est.partida === null, cont = $('ia-opciones');
    $('ia-pausada').style.display = pausada ? 'block' : 'none';
    vaciar(cont);
    if (!pausada) {
      if (!est.abierto) { est.abierto = true; mensaje($('chat-ia'), 'ia', 'IA', T[0].intro); }
      if (est.ruta.length < T.length) {
        if (!est.esperando) {
          cont.appendChild(el('p', 'elegir-titulo', 'Elegí qué le respondés (en la aplicación real lo escribirías vos):'));
          var sub = el('div', 'elegir'); cont.appendChild(sub);
          opciones(sub, T[est.ruta.length].opciones, elegirIA);
          var pedido = caso.dialogo.pedido_resolver;
          if (pedido && !est.pidioResolver) {
            var boton = el('button', 'ghost opcion-demo pedido-resolver', pedido.texto); boton.type = 'button';
            boton.addEventListener('click', pedirResolver);
            sub.appendChild(boton);
          }
        }
      } else {
        cont.appendChild(el('p', 'elegir-titulo', 'Terminaste la conversación con el asistente. Pasá a la Entrega.'));
      }
    }
    $('ia-contador').textContent = pausada ? '' : 'Intercambios con el asistente: ' + est.ruta.length + ' de ' + T.length + ' (conversá al menos ' + caso.minimo_turnos + ').';
    renderDocente();
  }
  function elegirIA(i) {
    var T = turnos(), t = est.ruta.length, op = T[t].opciones[i], chat = $('chat-ia'), ruta = est.ruta.concat([i]);
    var sesion = est, desde = Date.now(), pensando = $('typing-ia');
    est.esperando = true;
    Array.prototype.forEach.call($('ia-opciones').querySelectorAll('button'), function (b) { b.disabled = true; });
    mensaje(chat, 'alumno', 'Estudiante', op.texto);
    // Si mientras tanto se volvió a empezar, la respuesta pendiente se descarta.
    function despues(ms, accion) {
      pensando.style.display = 'flex';
      setTimeout(function () { if (est !== sesion) return; pensando.style.display = 'none'; accion(); }, ms);
    }
    function poner(texto) {
      if (est !== sesion) return;
      despues(Math.max(0, demora(texto) - (Date.now() - desde)), function () {
        mensaje(chat, 'ia', 'IA', texto);
        despues(PAUSA_PREGUNTA, function () {
          est.ruta = ruta; est.esperando = false;
          mensaje(chat, 'ia', 'IA', t + 1 < T.length ? T[t + 1].intro : caso.dialogo.cierre);
          renderDialogo(); renderEntrega(); actualizarTodo();
        });
      });
    }
    pensando.style.display = 'flex';
    if (est.modo !== 'ia') { poner(op.ia); return; }
    fetch('/demo/ia', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ codigo: est.codigo, partida: est.partida, ruta: ruta }) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (est !== sesion) return;
        if (res.ok && res.d && res.d.texto) { poner(res.d.texto); }
        else { nota(chat, (res.d && res.d.error ? res.d.error : 'No se pudo usar la IA real.') + ' Se muestra la respuesta predefinida.'); poner(op.ia); }
      }).catch(function () {
        if (est !== sesion) return;
        nota(chat, 'No se pudo conectar con la IA real. Se muestra la respuesta predefinida.'); poner(op.ia);
      });
  }
  // Pedirle a la IA que resuelva: se niega y vuelve a la pregunta en curso. La respuesta está escrita de antemano.
  function pedirResolver() {
    var pedido = caso.dialogo.pedido_resolver, chat = $('chat-ia'), pensando = $('typing-ia'), sesion = est;
    est.esperando = true;
    Array.prototype.forEach.call($('ia-opciones').querySelectorAll('button'), function (b) { b.disabled = true; });
    mensaje(chat, 'alumno', 'Estudiante', pedido.texto);
    pensando.style.display = 'flex';
    setTimeout(function () {
      if (est !== sesion) return;
      pensando.style.display = 'none';
      mensaje(chat, 'ia', 'IA', pedido.ia);
      if (est.modo === 'ia') nota(chat, 'Esta respuesta es predefinida.');
      est.pidioResolver = true; est.esperando = false; renderDialogo();
    }, demora(pedido.ia));
  }
  function renderDocente() {
    if (est.esperandoDocente) return; // se muestra que está escribiendo
    var cont = $('doc-opciones'); vaciar(cont);
    var restantes = caso.docente_chat.map(function (q, i) { return { q: q, i: i }; }).filter(function (x) { return est.docPreg.indexOf(x.i) < 0; });
    if (!restantes.length) { cont.appendChild(el('p', 'elegir-titulo', 'Ya hiciste las tres consultas de la demostración.')); return; }
    cont.appendChild(el('p', 'elegir-titulo', 'Elegí qué consultarle al docente:'));
    var sub = el('div', 'elegir'); cont.appendChild(sub);
    opciones(sub, restantes.map(function (x) { return x.q; }), function (j) {
      var x = restantes[j];
      mensaje($('chat-docente'), 'alumno', 'Estudiante', x.q.texto);
      var sesion = est;
      est.esperandoDocente = true;
      vaciar(cont);
      var escribiendo = el('div', 'typing typing-docente'); escribiendo.setAttribute('role', 'status');
      escribiendo.appendChild(el('span', '', 'El docente está escribiendo'));
      for (var k = 0; k < 3; k += 1) escribiendo.appendChild(el('div', 'dot'));
      cont.appendChild(escribiendo);
      setTimeout(function () {
        if (est !== sesion) return;
        mensaje($('chat-docente'), 'docente', 'Docente', x.q.respuesta);
        est.docPreg.push(x.i); est.esperandoDocente = false; renderDocente(); actualizarTodo();
      }, demora(x.q.respuesta) + 400);
    });
  }

  // ---------- 4. debate grupal ----------
  function renderDebate() {
    var chat = $('chat-grupal'); vaciar(chat);
    caso.debate.previos.forEach(function (m) { mensaje(chat, '', m.de, m.texto); });
    var cont = $('debate-opciones'); vaciar(cont);
    cont.appendChild(el('p', 'elegir-titulo', 'Elegí qué enviar a la clase:'));
    var sub = el('div', 'elegir'); cont.appendChild(sub);
    opciones(sub, caso.debate.opciones, function (i) {
      mensaje(chat, 'alumno', 'Estudiante', caso.debate.opciones[i].texto);
      mensaje(chat, '', caso.debate.opciones[i].respuesta.de, caso.debate.opciones[i].respuesta.texto);
      est.debate = i; vaciar(cont); cont.appendChild(el('p', 'elegir-titulo', 'Mensaje enviado a la clase.')); actualizarTodo();
    });
  }

  // ---------- 5. entrega, reflexión y comprobación ----------
  function renderEntrega() {
    $('entrega-bloqueada').style.display = puedeEntregar() ? 'none' : 'block';
    if (est.entrega !== null) return;
    opciones($('entrega-opciones'), caso.entrega.opciones, function (i) {
      est.entregaSel = i; $('texto-entrega').value = caso.entrega.opciones[i].texto; $('btn-entregar').disabled = false;
    }, !puedeEntregar());
  }
  function enviarEntrega() {
    if (est.entregaSel === null || !puedeEntregar()) return;
    est.entrega = est.entregaSel;
    vaciar($('entrega-opciones')); $('btn-entregar').disabled = true; $('entrega-ok').style.display = 'block';
    $('entrega-bloque').classList.add('completa');
    $('reflexion-bloque').style.display = 'block';
    opciones($('reflexion-opciones'), caso.reflexion.opciones, function (i) {
      est.reflexionSel = i; $('texto-reflexion').value = caso.reflexion.opciones[i].texto;
      marcarElegida('reflexion-opciones', i); pendiente('reflexion', 'Falta un paso: guardá tu reflexión.');
    });
    renderRecibida(); registrarIntento(); actualizarTodo(); mostrarHistorial();
    $('reflexion-bloque').scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
  function guardarReflexion() {
    if (est.reflexionSel === null) return;
    est.reflexion = est.reflexionSel; sinPendiente('reflexion');
    vaciar($('reflexion-opciones')); $('reflexion-guardar').hidden = true; $('reflexion-ok').hidden = false;
    $('reflexion-bloque').classList.add('completa');
    $('comprobacion-bloque').style.display = 'block';
    $('comprobacion-situacion').textContent = caso.comprobacion.situacion;
    opciones($('comprobacion-opciones'), caso.comprobacion.opciones, function (i) {
      est.comprobacionSel = i; $('texto-comprobacion').value = caso.comprobacion.opciones[i].texto;
      marcarElegida('comprobacion-opciones', i); pendiente('comprobacion', 'Falta un paso: guardá tu comprobación.');
    });
    actualizarTodo();
    $('comprobacion-bloque').scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
  function guardarComprobacion() {
    if (est.comprobacionSel === null) return;
    est.comprobacion = est.comprobacionSel; sinPendiente('comprobacion');
    vaciar($('comprobacion-opciones')); $('comprobacion-guardar').hidden = true; $('comprobacion-ok').hidden = false;
    $('comprobacion-bloque').classList.add('completa');
    $('otra-vez').hidden = false;
    registrarIntento(); actualizarTodo(); mostrarHistorial();
    $('vista-docente').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // ---------- + revisión de pares ----------
  function renderRecibida() {
    var cont = $('coevaluaciones-recibidas'); vaciar(cont);
    if (est.entrega === null) { cont.appendChild(el('em', 'text-muted', 'Todavía no hay devoluciones. Aparecen después de tu entrega.')); return; }
    var chat = el('div', 'chat-box'); chat.style.minHeight = '0';
    mensaje(chat, 'docente', caso.pares.recibida.de, caso.pares.recibida.texto);
    cont.appendChild(chat);
  }
  function renderPares() {
    $('nombre-asignado').textContent = caso.pares.alias + ' (asignado por el docente)';
    renderRecibida();
  }
  function cargarPar() {
    var chat = $('charla-companero'); vaciar(chat);
    caso.pares.charla.forEach(function (m) { mensaje(chat, m.de === 'IA' ? 'ia' : 'alumno', m.de, m.texto); });
    $('btn-cargar-par').hidden = true;
    $('rubrica-tono').disabled = false; $('rubrica-utilidad').disabled = false;
    opciones($('pares-opciones'), caso.pares.comentarios, function (i) {
      est.paresSel = i; $('msg-evaluacion').value = caso.pares.comentarios[i].texto; $('btn-enviar-eval').disabled = false;
    });
  }
  function enviarEvaluacion() {
    if (est.paresSel === null) return;
    est.paresCom = est.paresSel; est.paresEnviado = true;
    vaciar($('pares-opciones')); $('btn-enviar-eval').disabled = true;
    $('rubrica-tono').disabled = true; $('rubrica-utilidad').disabled = true;
    var ok = $('coevaluaciones-enviadas'); vaciar(ok);
    ok.appendChild(el('span', 'badge', 'Evaluación enviada'));
    ok.firstChild.style.cssText = 'background:var(--success);color:white;';
    if (est.entrega !== null) registrarIntento();
    actualizarTodo();
  }

  // ---------- inicio y reinicio ----------
  function reiniciarPantallas() {
    ['chat-ia', 'chat-docente', 'charla-companero', 'coevaluaciones-enviadas'].forEach(function (id) { vaciar($(id)); });
    $('charla-companero').appendChild(el('em', 'text-muted', 'Acá verás la actividad de tu compañero cuando el profesor te lo asigne.'));
    $('partida-texto').value = ''; $('partida-guardar').hidden = false; $('partida-guardar').disabled = true; $('partida-ok').hidden = true;
    $('partida-bloque').classList.remove('completa');
    ['texto-entrega', 'texto-reflexion', 'texto-comprobacion', 'msg-evaluacion'].forEach(function (id) { $(id).value = ''; });
    $('btn-entregar').disabled = true; $('entrega-ok').style.display = 'none'; $('entrega-bloque').classList.remove('completa');
    $('reflexion-bloque').style.display = 'none'; $('reflexion-bloque').classList.remove('completa');
    $('reflexion-guardar').hidden = false; $('reflexion-guardar').disabled = true; $('reflexion-ok').hidden = true;
    $('comprobacion-bloque').style.display = 'none'; $('comprobacion-bloque').classList.remove('completa');
    $('comprobacion-guardar').hidden = false; $('comprobacion-guardar').disabled = true; $('comprobacion-ok').hidden = true;
    $('btn-cargar-par').hidden = false; $('btn-enviar-eval').disabled = true; vaciar($('pares-opciones'));
    $('rubrica-tono').disabled = true; $('rubrica-utilidad').disabled = true;
    $('otra-vez').hidden = true; $('vista-docente').hidden = true;
    $('typing-ia').style.display = 'none';
    ['partida', 'reflexion', 'comprobacion'].forEach(sinPendiente);
  }
  function iniciar() {
    est = {
      id: String(Date.now()), modo: modoElegido(), codigo: $('codigo').value.trim(),
      partida: null, partidaSel: null, ruta: [], abierto: false, esperando: false, esperandoDocente: false, pidioResolver: false, docPreg: [],
      debate: null, entrega: null, entregaSel: null, reflexion: null, reflexionSel: null,
      comprobacion: null, comprobacionSel: null, paresSel: null, paresCom: null, paresEnviado: false
    };
    reiniciarPantallas();
    $('inicio').hidden = true; $('app').hidden = false;
    $('modo-etiqueta').textContent = est.modo === 'ia' ? 'IA real' : 'Respuestas predefinidas';
    renderPartida(); renderDialogo(); renderDebate(); renderEntrega(); renderPares();
    actualizarTodo(); abrir('resumen');
  }
  function volverAlInicio() {
    $('app').hidden = true; $('inicio').hidden = false; mostrarHistorial(); window.scrollTo({ top: 0 });
  }
  function actualizarInicio() {
    var ia = modoElegido() === 'ia';
    $('bloque-codigo').hidden = !ia;
    $('comenzar').disabled = !caso || (ia && !$('codigo').value.trim());
  }
  function llenarCaso() {
    $('inicio-titulo').textContent = caso.titulo; $('inicio-texto').textContent = caso.descripcion[0];
    $('caso-titulo').textContent = caso.titulo; $('caso-eje').textContent = caso.eje;
    var d = $('caso-descripcion'); vaciar(d);
    caso.descripcion.forEach(function (t) { d.appendChild(el('p', '', t)); });
    var ul = el('ul', 'caso-lista'); caso.notas_campo.forEach(function (t) { ul.appendChild(el('li', '', t)); }); d.appendChild(ul);
    var c = $('caso-consigna'); vaciar(c); c.appendChild(el('p', '', caso.consigna));
    $('ac-aprender').textContent = caso.acuerdo.aprender; $('ac-ia').textContent = caso.acuerdo.ia; $('ac-evidencias').textContent = caso.acuerdo.evidencias;
    var l = $('guia-lista'); vaciar(l); caso.entrega.guia.forEach(function (t) { l.appendChild(el('li', '', t)); });
  }

  // ---------- conexiones ----------
  document.querySelectorAll('input[name="modo"]').forEach(function (r) { r.addEventListener('change', actualizarInicio); });
  $('codigo').addEventListener('input', actualizarInicio);
  $('comenzar').addEventListener('click', iniciar);
  $('salir').addEventListener('click', volverAlInicio);
  $('otra-vez').addEventListener('click', volverAlInicio);
  $('nav-etapas').addEventListener('click', function (e) { var b = e.target.closest('.tab-btn'); if (b) irA(b.getAttribute('data-tab')); });
  document.addEventListener('click', function (e) {
    var a = e.target.closest('[data-ir]'); if (a) { e.preventDefault(); irA(a.getAttribute('data-ir')); }
  });
  $('partida-guardar').addEventListener('click', guardarPartida);
  $('btn-entregar').addEventListener('click', enviarEntrega);
  $('reflexion-guardar').addEventListener('click', guardarReflexion);
  $('comprobacion-guardar').addEventListener('click', guardarComprobacion);
  $('btn-cargar-par').addEventListener('click', cargarPar);
  $('btn-enviar-eval').addEventListener('click', enviarEvaluacion);
  $('borrar-historial').addEventListener('click', function () { guardarHistorial([]); mostrarHistorial(); });
  if (!iaDisponible) { var r = $('modo-ia'); r.disabled = true; r.parentNode.querySelector('small').textContent = 'No disponible por ahora.'; }
  fetch('/demo/caso.json', { cache: 'no-cache' }).then(function (r) { return r.json(); })
    .then(function (c) { caso = c; llenarCaso(); actualizarInicio(); mostrarHistorial(); })
    .catch(function () { $('inicio-titulo').textContent = 'No se pudo cargar el caso. Recargá la página.'; });
})();
