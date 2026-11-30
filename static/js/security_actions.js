/* Dynamic controls use data, never executable HTML attributes. */
document.addEventListener('click', function (event) {
  const node = event.target.closest('[data-security-action]');
  if (!node) return;
  const arg = node.getAttribute('data-security-value');
  switch (node.getAttribute('data-security-action')) {
    case 'retencion': guardarRetencion(Number(arg)); break;
    case 'evidencias': abrirEvidenciasV10(arg === 'abrir'); break;
    case 'pregunta': usarPreguntaJuicio(arg); break;
    case 'usar-puntaje': usarPuntajeIA(arg); break;
    case 'borrar-grupal': borrarMensajeGrupal(Number(arg)); break;
    case 'activar-trabajo': activarTrabajoContacto(Number(arg)); break;
    case 'sugerencia': usarSugerencia(arg); break;
    case 'borrar-bibliografia': borrarBibliografia(Number(arg)); break;
    case 'quitar-codocente': quitarCodocente(Number(arg)); break;
    case 'visibilidad': setVisibilidadAlumnoV5(arg, node.getAttribute('data-security-hidden') === 'true'); break;
    default: return;
  }
  event.preventDefault();
});
