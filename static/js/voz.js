/* Voz opcional del estudiante: dictado por micrófono y lectura en voz alta.
   Se carga solo si el docente habilitó la voz en la actividad. El audio no se guarda: se envía al servidor,
   vuelve como texto y la persona lo revisa antes de enviarlo. */
(function () {
  'use strict';
  var MAX = (window.vozConfig && window.vozConfig.max) || 60;
  var puedeGrabar = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
  var puedeHablar = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
  var grabacionActiva = null;

  var css = document.createElement('link');
  css.rel = 'stylesheet'; css.href = '/static/voz.css?v=voz-20261121';
  document.head.appendChild(css);

  function crear(tag, clase, texto) {
    var n = document.createElement(tag);
    if (clase) n.className = clase;
    if (texto !== undefined) n.textContent = texto;
    return n;
  }
  function formatoTiempo(seg) { return Math.floor(seg / 60) + ':' + ('0' + (seg % 60)).slice(-2); }
  function tipoSoportado() {
    var c = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];
    for (var i = 0; i < c.length; i++) { if (MediaRecorder.isTypeSupported(c[i])) return c[i]; }
    return '';
  }

  // ---------- dictado ----------
  function instalarMicrofono(campo) {
    if (!campo || campo.dataset.vozListo) return;
    campo.dataset.vozListo = '1';
    var boton = crear('button', 'voz-mic ghost', '🎙️');
    boton.type = 'button';
    boton.setAttribute('aria-label', 'Dictar por voz');
    boton.title = 'Dictar por voz';
    var estado = crear('div', 'voz-estado');
    estado.setAttribute('aria-live', 'polite');
    var enFila = campo.parentNode && campo.parentNode.classList.contains('chat-inputs');
    if (enFila) {
      campo.insertAdjacentElement('afterend', boton);
      campo.parentNode.insertAdjacentElement('afterend', estado);
    } else {
      var barra = crear('div', 'voz-barra');
      barra.appendChild(boton); barra.appendChild(estado);
      campo.insertAdjacentElement('afterend', barra);
    }
    if (!puedeGrabar) { boton.disabled = true; estado.textContent = 'Tu navegador no permite grabar audio.'; return; }

    var ctx = { campo: campo, boton: boton, estado: estado, rec: null, trozos: [], flujo: null, reloj: null, seg: 0, cancelada: false };
    boton.addEventListener('click', function () {
      if (ctx.rec && ctx.rec.state === 'recording') { detener(ctx); } else { empezar(ctx); }
    });
  }
  function mensaje(ctx, texto, enSegundos) {
    ctx.estado.textContent = texto || '';
    if (enSegundos) setTimeout(function () { if (ctx.estado.textContent === texto) ctx.estado.textContent = ''; }, enSegundos * 1000);
  }
  function empezar(ctx) {
    if (ctx.campo.readOnly || ctx.campo.disabled) { mensaje(ctx, 'Este campo no se puede completar ahora.', 6); return; }
    if (grabacionActiva && grabacionActiva !== ctx) { detener(grabacionActiva, true); }
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (flujo) {
      ctx.flujo = flujo; ctx.trozos = []; ctx.cancelada = false; ctx.seg = 0;
      var tipo = tipoSoportado();
      ctx.rec = tipo ? new MediaRecorder(flujo, { mimeType: tipo }) : new MediaRecorder(flujo);
      ctx.rec.addEventListener('dataavailable', function (e) { if (e.data && e.data.size) ctx.trozos.push(e.data); });
      ctx.rec.addEventListener('stop', function () { terminar(ctx); });
      ctx.rec.start();
      grabacionActiva = ctx;
      ctx.boton.classList.add('grabando'); ctx.boton.setAttribute('aria-pressed', 'true');
      ctx.boton.textContent = '⏹️'; ctx.boton.setAttribute('aria-label', 'Terminar de dictar'); ctx.boton.title = 'Terminar de dictar';
      mensaje(ctx, 'Grabando… 0:00 · tocá el botón para terminar');
      ctx.reloj = setInterval(function () {
        ctx.seg += 1; mensaje(ctx, 'Grabando… ' + formatoTiempo(ctx.seg) + ' · tocá el botón para terminar');
        if (ctx.seg >= MAX) detener(ctx);
      }, 1000);
    }).catch(function (err) {
      var n = err && err.name;
      mensaje(ctx, n === 'NotAllowedError' || n === 'SecurityError' ? 'No hay permiso para usar el micrófono. Habilitalo en el navegador y probá de nuevo.'
        : (n === 'NotFoundError' ? 'No se encontró un micrófono.' : 'No se pudo iniciar la grabación.'), 8);
    });
  }
  function detener(ctx, cancelar) {
    ctx.cancelada = !!cancelar;
    if (ctx.rec && ctx.rec.state === 'recording') ctx.rec.stop(); else terminar(ctx);
  }
  function restaurar(ctx) {
    clearInterval(ctx.reloj); ctx.reloj = null;
    if (ctx.flujo) { ctx.flujo.getTracks().forEach(function (t) { t.stop(); }); ctx.flujo = null; }
    if (grabacionActiva === ctx) grabacionActiva = null;
    ctx.boton.classList.remove('grabando'); ctx.boton.setAttribute('aria-pressed', 'false');
    ctx.boton.textContent = '🎙️'; ctx.boton.setAttribute('aria-label', 'Dictar por voz'); ctx.boton.title = 'Dictar por voz';
  }
  function terminar(ctx) {
    var trozos = ctx.trozos; ctx.trozos = [];
    var tipo = (ctx.rec && ctx.rec.mimeType) || 'audio/webm';
    restaurar(ctx);
    if (ctx.cancelada) { mensaje(ctx, 'Dictado cancelado.', 4); return; }
    if (!trozos.length) { mensaje(ctx, 'No se grabó nada. Probá de nuevo.', 6); return; }
    var blob = new Blob(trozos, { type: tipo.split(';')[0] });
    var datos = new FormData(); datos.append('audio', blob, 'voz');
    ctx.boton.disabled = true; mensaje(ctx, 'Pasando tu voz a texto…');
    fetch('/api/voz/transcribir', { method: 'POST', body: datos, credentials: 'same-origin' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        ctx.boton.disabled = false;
        if (res.ok && res.d && res.d.texto) {
          var previo = ctx.campo.value.trim();
          ctx.campo.value = previo ? previo + ' ' + res.d.texto : res.d.texto;
          ctx.campo.dispatchEvent(new Event('input', { bubbles: true }));
          ctx.campo.focus();
          mensaje(ctx, 'Listo. Revisá el texto antes de enviarlo: podés corregirlo.', 10);
        } else if (res.ok) {
          mensaje(ctx, 'No se entendió el audio. Probá de nuevo, más cerca del micrófono.', 8);
        } else {
          mensaje(ctx, (res.d && res.d.error) || 'No se pudo pasar la voz a texto. Escribí el mensaje.', 10);
        }
      }).catch(function () { ctx.boton.disabled = false; mensaje(ctx, 'No se pudo conectar. Escribí el mensaje.', 10); });
  }
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && grabacionActiva) detener(grabacionActiva, true); });

  // ---------- lectura en voz alta (la hace el navegador) ----------
  var leyendo = null;
  function vozEspanola() {
    var voces = speechSynthesis.getVoices() || [], i;
    for (i = 0; i < voces.length; i++) if (/^es[-_]AR/i.test(voces[i].lang)) return voces[i];
    for (i = 0; i < voces.length; i++) if (/^es/i.test(voces[i].lang)) return voces[i];
    return null;
  }
  function etiquetar(boton, leyendoAhora) {
    boton.textContent = leyendoAhora ? '⏹️ Detener' : '🔊 Escuchar';
    boton.setAttribute('aria-pressed', leyendoAhora ? 'true' : 'false');
  }
  function leer(msg, boton) {
    if (leyendo) { speechSynthesis.cancel(); etiquetar(leyendo.boton, false); var igual = leyendo.msg === msg; leyendo = null; if (igual) return; }
    var cuerpo = msg.querySelector('.markdown-body');
    var texto = (cuerpo ? cuerpo.innerText : msg.innerText).replace(/\s+/g, ' ').trim();
    if (!texto) return;
    var u = new SpeechSynthesisUtterance(texto);
    var v = vozEspanola(); if (v) { u.voice = v; u.lang = v.lang; } else { u.lang = 'es-AR'; }
    u.onend = u.onerror = function () { if (leyendo && leyendo.msg === msg) { etiquetar(boton, false); leyendo = null; } };
    leyendo = { msg: msg, boton: boton }; etiquetar(boton, true);
    speechSynthesis.speak(u);
  }
  function agregarEscuchar(msg) {
    if (!puedeHablar || msg.dataset.vozLeer || msg.classList.contains('alumno') || msg.classList.contains('nota')) return;
    if (!msg.querySelector('.markdown-body')) return;
    msg.dataset.vozLeer = '1';
    var b = crear('button', 'voz-leer ghost'); b.type = 'button';
    b.setAttribute('aria-label', 'Escuchar este mensaje'); etiquetar(b, false);
    b.addEventListener('click', function () { leer(msg, b); });
    msg.appendChild(b);
  }
  function observar(idChat) {
    var chat = document.getElementById(idChat);
    if (!chat) return;
    Array.prototype.forEach.call(chat.querySelectorAll('.msg'), agregarEscuchar);
    new MutationObserver(function (cambios) {
      cambios.forEach(function (c) {
        Array.prototype.forEach.call(c.addedNodes, function (n) {
          if (n.nodeType !== 1) return;
          if (n.classList.contains('msg')) agregarEscuchar(n);
          Array.prototype.forEach.call(n.querySelectorAll ? n.querySelectorAll('.msg') : [], agregarEscuchar);
        });
      });
    }).observe(chat, { childList: true });
  }

  // ---------- conexión con la pantalla del estudiante ----------
  ['msg-ia', 'msg-docente', 'msg-grupal', 'evidencia-inicial', 'texto-entrega', 'evidencia-reflexion', 'evidencia-transferencia']
    .forEach(function (id) { instalarMicrofono(document.getElementById(id)); });
  ['chat-ia', 'chat-docente', 'chat-grupal'].forEach(observar);
  window.addEventListener('pagehide', function () { if (puedeHablar) speechSynthesis.cancel(); });
})();
