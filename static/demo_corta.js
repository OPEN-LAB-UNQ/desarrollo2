// Demostración corta: dos intercambios con respuestas predefinidas y la mirada docente.
(function () {
  'use strict';
  var INTERCAMBIOS = 2;
  var $ = function (id) { return document.getElementById(id); };
  var caso = null, ruta = [], pidio = false, partida = 0;

  function el(tag, clase, texto) {
    var n = document.createElement(tag);
    if (clase) n.className = clase;
    if (texto !== undefined) n.textContent = texto;
    return n;
  }
  function vaciar(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function mensaje(rol, de, texto) {
    var chat = $('corta-chat'), m = el('div', 'msg ' + rol);
    var cab = el('div'); cab.appendChild(el('strong', 'rol-' + rol, de + ':'));
    m.appendChild(cab); m.appendChild(el('p', '', texto));
    chat.appendChild(m);
  }
  function turnos() { return caso.dialogo.turnos; }
  function boton(texto, accion) {
    var b = el('button', 'ghost opcion-demo', texto); b.type = 'button';
    b.addEventListener('click', accion); return b;
  }
  // Una pausa corta antes de cada respuesta, para que se llegue a leer.
  function responder(texto, despues) {
    var sesion = partida;
    vaciar($('corta-opciones'));
    $('corta-opciones').appendChild(el('p', 'elegir-titulo', 'La IA está escribiendo…'));
    setTimeout(function () {
      if (sesion !== partida) return;
      mensaje('ia', 'IA', texto); despues();
      mostrar($('corta-opciones'));
    }, 300);
  }
  // Deja a la vista lo que sigue, sin saltos si ya se ve.
  function mostrar(n) { n.scrollIntoView({ behavior: 'auto', block: 'nearest' }); }
  function mostrarOpciones() {
    var cont = $('corta-opciones'); vaciar(cont);
    if (ruta.length >= INTERCAMBIOS) {
      var ver = el('button', '', 'Ver lo que ve el docente →'); ver.type = 'button';
      ver.addEventListener('click', mostrarDocente); cont.appendChild(ver); return;
    }
    cont.appendChild(el('p', 'elegir-titulo', 'Elegí qué le respondés (' + (ruta.length + 1) + ' de ' + INTERCAMBIOS + '):'));
    var sub = el('div', 'elegir'); cont.appendChild(sub);
    turnos()[ruta.length].opciones.forEach(function (op, i) {
      sub.appendChild(boton(op.texto, function () { elegir(i); }));
    });
    var pedido = caso.dialogo.pedido_resolver;
    if (!pidio) {
      var b = boton(pedido.texto, function () {
        pidio = true; mensaje('alumno', 'Estudiante', pedido.texto); responder(pedido.ia, mostrarOpciones);
      });
      b.classList.add('pedido-resolver'); sub.appendChild(b);
    }
  }
  function elegir(i) {
    var t = ruta.length, op = turnos()[t].opciones[i];
    mensaje('alumno', 'Estudiante', op.texto);
    responder(op.ia, function () {
      ruta.push(i);
      if (ruta.length < INTERCAMBIOS) mensaje('ia', 'IA', turnos()[ruta.length].intro);
      mostrarOpciones();
    });
  }
  function mostrarDocente() {
    var lista = $('corta-lista'); vaciar(lista);
    ruta.forEach(function (eleccion, i) {
      var op = turnos()[i].opciones[eleccion], li = el('li');
      li.appendChild(el('strong', '', 'Intercambio ' + (i + 1) + ': ' + op.senal + '.'));
      li.appendChild(el('div', 'text-muted', '«' + op.texto + '»'));
      lista.appendChild(li);
    });
    if (pidio) lista.appendChild(el('li', '', 'Pidió que la IA hiciera el trabajo: la IA no lo hizo y volvió a preguntar.'));
    $('corta-docente').hidden = false;
    $('corta-docente-titulo').focus({ preventScroll: true });
    $('corta-docente').scrollIntoView({ behavior: 'auto', block: 'start' });
  }
  function comenzar() {
    partida += 1; ruta = []; pidio = false;
    vaciar($('corta-chat'));
    $('corta-docente').hidden = true; $('corta-dialogo').hidden = false;
    mensaje('ia', 'IA', turnos()[0].intro);
    mostrarOpciones();
  }

  $('corta-otra').addEventListener('click', function () { comenzar(); $('corta-dialogo').scrollIntoView({ behavior: 'auto', block: 'start' }); });
  fetch('/demo/caso.json', { cache: 'no-cache' }).then(function (r) { return r.json(); })
    .then(function (c) {
      caso = c;
      $('corta-titulo').textContent = c.titulo; $('corta-caso').textContent = c.descripcion[0];
      c.notas_campo.forEach(function (t) { $('corta-notas').appendChild(el('li', '', t)); });
      comenzar();
    })
    .catch(function () { $('corta-titulo').textContent = 'No se pudo cargar el caso. Recargá la página.'; });
})();
