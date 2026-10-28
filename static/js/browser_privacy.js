/* Limpieza acotada al almacenamiento propio de Desarrollo2, sin rastreadores. */
(() => {
  'use strict';
  const script = document.currentScript;
  const active = script?.dataset.sessionState === 'active';
  const clearDrafts = () => {
    try {
      for (const key of Object.keys(sessionStorage)) {
        if (key.startsWith('rebuild:') || key === 'docente-scroll-y') sessionStorage.removeItem(key);
      }
    } catch (_) { /* El cierre de sesión no depende del almacenamiento local. */ }
  };
  let channel;
  try { channel = new BroadcastChannel('desarrollo2-session'); } catch (_) { /* Navegador sin soporte. */ }
  const leave = () => {
    clearDrafts();
    if (active) window.location.replace('/');
  };
  if (channel) channel.onmessage = event => { if (event.data === 'signed-out') leave(); };
  if (!active) {
    // El servidor ya cerró la sesión; no se envían contenidos de borradores.
    clearDrafts();
    channel?.postMessage('signed-out');
    return;
  }
  let checking = false;
  const checkSession = async () => {
    if (checking || document.visibilityState === 'hidden') return;
    checking = true;
    try {
      const response = await fetch('/privacidad/sesion', {cache:'no-store',credentials:'same-origin'});
      if (response.ok && (await response.json()).active === false) leave();
    } catch (_) { /* Una falla de red no borra el trabajo ni cierra la sesión. */ }
    finally { checking = false; }
  };
  document.addEventListener('visibilitychange',checkSession);
  window.addEventListener('pageshow',event => { if (event.persisted) checkSession(); });
})();
