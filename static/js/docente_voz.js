/* Interruptor de voz por actividad en el panel docente (pestaña Administración). */
(function () {
  'use strict';
  var casilla = document.getElementById('voz-check');
  var estado = document.getElementById('voz-estado');
  if (!casilla || !estado) return;

  function pintar(d) {
    if (!d.instalacion) {
      casilla.checked = false; casilla.disabled = true;
      estado.textContent = 'La voz no está activada en esta instalación. La activa la administración.';
      return;
    }
    casilla.disabled = !d.puede_editar; casilla.checked = !!d.habilitada;
    estado.textContent = d.habilitada
      ? 'Habilitada: los estudiantes de esta actividad ven el micrófono y el botón «Escuchar».'
      : (d.puede_editar ? 'Desactivada: los estudiantes escriben como siempre.' : 'Desactivada. Solo quien administra la actividad puede cambiarlo.');
  }
  function cargar() {
    fetch('/api/docente/voz', { credentials: 'same-origin' })
      .then(function (r) { return r.json(); }).then(pintar)
      .catch(function () { estado.textContent = 'No se pudo consultar el estado de la voz.'; });
  }
  casilla.addEventListener('change', function () {
    var quiere = casilla.checked; casilla.disabled = true; estado.textContent = 'Guardando…';
    fetch('/api/docente/voz', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ habilitada: quiere })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (d.error) { estado.textContent = d.error; cargar(); } else { pintar(d); }
    }).catch(function () { estado.textContent = 'No se pudo guardar.'; cargar(); });
  });
  cargar();
})();
