/* Conversación de reconstrucción con una IA nueva. El texto se inserta siempre como texto, nunca como HTML. */
(() => {
  'use strict';
  const box = document.getElementById('rebuild-ia');
  if (!box) return;
  const list = document.getElementById('rebuild-ia-turnos');
  const input = document.getElementById('rebuild-ia-mensaje');
  const send = document.getElementById('rebuild-ia-enviar');
  const status = document.getElementById('rebuild-ia-estado');
  const post = async (url, body) => {
    const response = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({csrf: box.dataset.csrf, session_id: box.dataset.sid, config_version: box.dataset.version,
        conversacion: box.dataset.conversacion, ...body})});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw Object.assign(new Error(data.error || 'No se pudo enviar. Actualizá la página.'), {data});
    return data;
  };
  const paragraph = (text, className) => {
    const p = document.createElement('p');
    p.className = className; p.textContent = text;
    return p;
  };
  const controls = turn => {
    const bar = document.createElement('p');
    for (const [label, value] of [['Lo tomo', 'aceptada'], ['Lo descarto', 'descartada']]) {
      const button = document.createElement('button');
      button.type = 'button'; button.textContent = label; button.style.marginRight = '8px';
      button.addEventListener('click', async () => {
        const note = window.prompt('Opcional: ¿qué parte o por qué?', '');
        if (note === null) return;
        try {
          await post('/rebuild/marca', {mensaje_id: turn.dataset.id, marca: value, nota: note.slice(0, 500)});
          turn.querySelector('.rebuild-marca-actual').textContent = value === 'aceptada' ? 'La tomaste' : 'La descartaste';
        } catch (error) { status.textContent = error.message; }
      });
      bar.appendChild(button);
    }
    turn.appendChild(bar);
  };
  const add = (role, text, id) => {
    const turn = document.createElement('div');
    turn.className = 'rebuild-turno'; turn.dataset.id = id || ''; turn.dataset.rol = role;
    turn.append(paragraph(role === 'ia' ? 'IA' : 'Vos', 'muted'), paragraph(text, 'text'));
    if (role === 'ia') { turn.appendChild(paragraph('Sin marcar', 'muted rebuild-marca-actual')); controls(turn); }
    list.appendChild(turn);
  };
  list.querySelectorAll('[data-rol="ia"]').forEach(controls);
  send.addEventListener('click', async () => {
    const text = input.value.trim();
    if (!text) return;
    send.disabled = true; status.textContent = 'La IA está respondiendo…';
    try {
      const data = await post('/rebuild/ia', {mensaje: text});
      add('estudiante', text, data.mensaje_id); add('ia', data.respuesta.contenido, data.respuesta.id);
      input.value = ''; status.textContent = '';
    } catch (error) {
      if (error.data && error.data.mensaje_id) { add('estudiante', text, error.data.mensaje_id); input.value = ''; }
      status.textContent = error.message;
    } finally { send.disabled = false; }
  });
})();
