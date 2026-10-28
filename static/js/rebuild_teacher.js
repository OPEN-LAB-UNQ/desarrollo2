/* Ayudas de interfaz: ninguna selección publica ni envía preguntas. */
(() => {
  'use strict';
  document.querySelectorAll('.rebuild-source').forEach(link => link.addEventListener('click', () => {
    const history = document.getElementById('rebuild-history');
    if (history) history.open = true;
  }));
  document.querySelectorAll('.copy-question').forEach(button => button.addEventListener('click', async () => {
    const field = document.getElementById(button.dataset.question);
    const status = button.parentElement.querySelector('.copy-status');
    try {
      await navigator.clipboard.writeText(field.value);
      status.textContent = 'Copiada. Revisá dónde incorporarla: todavía no se envió al estudiante.';
    } catch (_) {
      field.focus(); field.select();
      status.textContent = 'Texto seleccionado. Usá Copiar y luego pegalo donde corresponda.';
    }
  }));
  document.querySelectorAll('.rebuild-feedback-form').forEach(form => form.addEventListener('submit', event => {
    const fields = Array.from(form.querySelectorAll('textarea'));
    // Reserva para títulos y separadores que agrega el servidor.
    const length = fields.reduce((n, field) => n + field.value.trim().length, 0);
    if (length > 19700) {
      event.preventDefault();
      form.querySelector('.feedback-status').textContent = 'Acortá la devolución y la trayectoria: juntas admiten hasta 20000 caracteres, incluidos sus títulos. Lo escrito sigue aquí.';
    }
  }));
})();
