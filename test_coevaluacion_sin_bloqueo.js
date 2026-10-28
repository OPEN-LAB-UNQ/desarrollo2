// La IA señala y no bloquea: la coevaluación se guarda aunque la IA la observe o no responda.
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const source = fs.readFileSync(__dirname + '/static/js/alumno_core.js', 'utf8');
const inicio = source.indexOf('window.enviarEvaluacion = async function');
const fin = source.indexOf('\n}\n', inicio);
assert(inicio >= 0 && fin > inicio, 'No se encontró enviarEvaluacion');
const funcion = source.slice(inicio, fin + 2);
assert(!/calidad|Pobre/.test(funcion), 'La coevaluación no debe depender de una calificación de la IA');

async function enviar({respuesta, falla = false, acepta = true}) {
  const emitidos = [], confirmaciones = [];
  const nodo = (value = '') => ({value, disabled: false, innerHTML: '', dataset: {}});
  const elementos = {'rubrica-tono': nodo('Respetuoso'), 'rubrica-utilidad': nodo('Útil'),
                     'msg-evaluacion': nodo('Me gustó la propuesta'), 'btn-enviar-eval': nodo()};
  const contexto = {
    window: {}, asignadoActual: 'Compañero/a A', alert: () => {},
    confirm: (texto) => { confirmaciones.push(texto); return acepta; },
    document: {getElementById: (id) => elementos[id]},
    fetchJson: async () => { if (falla) throw new Error('sin IA'); return respuesta; },
    socket: {emit: (evento, datos, cb) => { emitidos.push({evento, datos}); cb({ok: true}); }},
    cargarResumenAlumnoV3: () => {}, cargarCoevaluacionesEnviadas: () => {},
  };
  vm.runInNewContext(funcion, contexto);
  await contexto.window.enviarEvaluacion();
  return {emitidos, confirmaciones};
}

(async () => {
  // Observada por la IA (aunque el modelo insista en calificar): se ofrece revisar y se guarda si el estudiante acepta.
  let r = await enviar({respuesta: {observacion: 'Podrías sumar un ejemplo.', calidad: 'Pobre'}});
  assert.strictEqual(r.emitidos.length, 1);
  assert.strictEqual(r.emitidos[0].evento, 'evaluar_companero');
  assert.match(r.confirmaciones[0], /no es una nota/);
  assert.doesNotMatch(r.confirmaciones[0], /Pobre|insuficiente/i);

  // La IA no responde: se guarda sin preguntar.
  r = await enviar({falla: true});
  assert.strictEqual(r.emitidos.length, 1);
  assert.strictEqual(r.confirmaciones.length, 0);

  // Sin observación: se guarda directamente.
  r = await enviar({respuesta: {observacion: ''}});
  assert.strictEqual(r.emitidos.length, 1);

  // El estudiante elige seguir editando: es su decisión, no un bloqueo de la IA.
  r = await enviar({respuesta: {observacion: 'Podrías sumar un ejemplo.'}, acepta: false});
  assert.strictEqual(r.emitidos.length, 0);

  console.log('Coevaluación: se guarda aunque la IA observe o falle; la IA no califica ni bloquea OK.');
})().catch((e) => { console.error(e); process.exit(1); });
