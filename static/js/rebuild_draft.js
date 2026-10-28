/* Borradores locales a la pestaña, separados por usuario y actividad. */
(() => {
  'use strict';
  const form = document.getElementById('rebuild-student-form');
  const status = document.getElementById('rebuild-draft-status');
  const receipt = JSON.parse(document.getElementById('rebuild-saved-draft')?.textContent || 'null');
  const warn = () => {
    if (status) status.textContent = 'No se pudo conservar el borrador en este navegador. Copiá tus respuestas antes de salir; podés intentar enviarlas normalmente.';
  };
  try {
    if (receipt) {
      const saved = JSON.parse(sessionStorage.getItem(receipt.key) || 'null');
      // No borrar un borrador editado después del envío o de otra actividad.
      if (saved && saved.pending === receipt.token) sessionStorage.removeItem(receipt.key);
    }
  } catch (_) { warn(); }
  if (!form) return;
  const key = form.dataset.draftKey;
  const fields = Array.from(form.querySelectorAll('textarea[name^="a"]'));
  const version = form.elements.namedItem('config_version').value;
  const confirmed = form.elements.namedItem('confirmed');
  const erase = document.createElement('button');
  erase.type = 'button';
  erase.textContent = 'Borrar borrador de este navegador';
  erase.style.marginTop = '12px';
  erase.addEventListener('click', () => {
    if (!window.confirm('Se borrarán las respuestas sin enviar de esta pestaña. Las reconstrucciones ya enviadas no se modifican. ¿Continuar?')) return;
    try {
      sessionStorage.removeItem(key);
      fields.forEach(field => { field.value = ''; });
      confirmed.checked = false;
      if (status) status.textContent = 'Borrador local eliminado. No se modificó ninguna entrega enviada.';
    } catch (_) { warn(); }
  });
  form.appendChild(erase);
  const save = (pending = null) => {
    try {
      sessionStorage.setItem(key, JSON.stringify({answers: fields.map(f => f.value), confirmed: confirmed.checked, pending, version}));
      if (status) status.textContent = 'Borrador conservado en esta pestaña.';
    } catch (_) { warn(); }
  };
  if (form.dataset.posted === '1') {
    // La respuesta del servidor conserva exactamente el envío que falló.
    save();
  } else {
    try {
      const saved = JSON.parse(sessionStorage.getItem(key) || 'null');
      if (saved && Array.isArray(saved.answers) && [3, 4].includes(saved.answers.length) && saved.answers.every(x => typeof x === 'string')) {
        // Si se retiró la pregunta opcional, mostrar su borrador para recuperarlo:
        // nunca descartar silenciosamente lo que ya se escribió.
        if (saved.answers.length === 4 && fields.length === 3 && saved.answers[3]) {
          const label = document.createElement('label');
          label.htmlFor = 'a3';
          label.textContent = 'Respuesta de la pregunta de control anterior (ya no activa). Copiala y vaciá este campo antes de enviar.';
          const extra = document.createElement('textarea');
          extra.id = 'a3'; extra.name = 'a3'; extra.maxLength = 20000;
          form.insertBefore(label, form.querySelector('button'));
          form.insertBefore(extra, form.querySelector('button'));
          fields.push(extra);
        }
        fields.forEach((f, i) => { f.value = saved.answers[i] || ''; });
        confirmed.checked = saved.confirmed === true && saved.version === version;
        if (status) status.textContent = 'Restauramos tu borrador. Revisá las consignas antes de enviarlo.';
      }
    } catch (_) { warn(); }
  }
  form.addEventListener('input', () => save());
  form.addEventListener('change', () => save());
  form.addEventListener('submit', () => save(form.elements.namedItem('attempt_token').value));
})();
