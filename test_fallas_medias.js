// Avisos del chat del estudiante, vaciado de la actividad y estado de la evaluación (recorrido del 29/11/2026).
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const leer = nombre => fs.readFileSync(__dirname + '/static/js/' + nombre, 'utf8');

// ---- Estudiante: se carga alumno_core.js entero sobre una pantalla mínima.
function pantallaEstudiante() {
  const elementos = {}, manejadores = {}, estado = {ack: null, error: null, sincronizaciones: 0, pendientes: []};
  const nodo = (id = '') => ({
    id, value: '', hidden: false, disabled: false, textContent: '', innerHTML: '', style: {}, dataset: {}, hijos: [], oyentes: {},
    addEventListener(tipo, f) { (this.oyentes[tipo] = this.oyentes[tipo] || []).push(f); },
    escribir() { (this.oyentes.input || []).forEach(f => f()); },
    setAttribute() {}, closest() { return null; }, focus() {}, scrollTo() {},
    appendChild(h) { this.hijos.push(h); },
    insertAdjacentElement(_, h) { elementos[h.id] = h; },
    parentNode: {insertAdjacentElement(_, h) { elementos[h.id] = h; }},
  });
  ['msg-ia', 'msg-docente', 'msg-grupal', 'chat-ia', 'chat-docente', 'typing-ia', 'btn-ia'].forEach(id => elementos[id] = nodo(id));
  const socket = {
    connected: true,
    on(evento, f) { manejadores[evento] = f; },
    emit() {},
    timeout() { return {emit: (evento, datos, cb) => estado.pendientes.push(cb)}; },  // la respuesta llega después
  };
  const window = {
    location: {pathname: '/alumno/a', hash: ''},
    chatStudentContext: {user: 'a@x.edu', caso_id: 1, session_id: 1},
    syncIndividualChats: () => { estado.sincronizaciones++; },
  };
  const contexto = {
    window, console, location: window.location, history: {replaceState() {}}, setTimeout() {}, alert() {},
    io: () => socket,
    document: {getElementById: id => elementos[id] || null, createElement: () => nodo(), addEventListener() {},
               querySelectorAll: () => [], querySelector: () => null},
    marked: {parse: t => t}, DOMPurify: {sanitize: t => t},
  };
  vm.runInNewContext(leer('alumno_core.js'), contexto);
  const aviso = campo => { const a = elementos['alerta-' + campo]; return a && !a.hidden ? a.textContent : null; };
  const llega = (evento, datos) => manejadores[evento]({alumno_id: 'a@x.edu', caso_id: 1, session_id: 1, ...datos});
  const responder = () => estado.pendientes.splice(0).forEach(cb => cb(estado.error, estado.ack));
  return {elementos, manejadores, estado, socket, contexto, aviso, llega, responder};
}

function probarAvisos() {
  const p = pantallaEstudiante();
  const enviarIA = () => { p.elementos['msg-ia'].value = 'mi mensaje'; p.contexto.enviarAIA(); p.responder(); };

  // IA pausada: llega por el aviso del servidor y por la respuesta al envío; queda en el recuadro, no en el chat.
  const pausa = 'Tu docente pausó la IA por un momento.';
  p.estado.ack = {ok: false, error: pausa};
  p.llega('chat_ia_update', {from: 'Sistema', msg: pausa});
  enviarIA();
  assert.strictEqual(p.aviso('msg-ia'), pausa);
  assert.strictEqual(p.elementos['chat-ia'].hijos.length, 0, 'el aviso no va en el chat que se redibuja');
  assert.strictEqual(p.elementos['msg-ia'].value, 'mi mensaje', 'se conserva lo escrito');
  assert.strictEqual(p.elementos['typing-ia'].style.display, 'none');
  p.llega('chat_ia_update', {from: 'IA', msg: 'respuesta anterior'});
  p.manejadores.connect();
  assert.strictEqual(p.aviso('msg-ia'), pausa, 'ni una respuesta ni la reconexión borran la pausa');
  p.llega('chat_ia_update', {from: 'Sistema', msg: 'La IA vuelve a estar disponible.'});
  assert.strictEqual(p.aviso('msg-ia'), 'La IA vuelve a estar disponible.');
  p.elementos['msg-ia'].escribir();
  assert.strictEqual(p.aviso('msg-ia'), null, 'se va cuando la persona edita');

  // Mensaje largo: sigue hasta que vuelve a enviar y ese envío sale bien.
  p.estado.ack = {ok: false, error: 'Mensaje demasiado largo (máx 2000 caracteres).'};
  enviarIA();
  assert.match(p.aviso('msg-ia'), /2000 caracteres/);
  p.estado.ack = {ok: true};
  enviarIA();
  assert.strictEqual(p.aviso('msg-ia'), null);

  // La IA todavía responde el mensaje anterior: el aviso deja de aplicar cuando llega la respuesta.
  p.estado.ack = {ok: false, error: 'La IA sigue respondiendo tu mensaje anterior.', motivo: 'ia_ocupada'};
  p.elementos['typing-ia'].style.display = 'flex';
  enviarIA();
  assert.match(p.aviso('msg-ia'), /sigue respondiendo/);
  assert.strictEqual(p.elementos['typing-ia'].style.display, 'flex');
  p.llega('chat_ia_update', {from: 'IA', msg: 'lista'});
  assert.strictEqual(p.aviso('msg-ia'), null);

  // Conexión caída: queda hasta que vuelve.
  p.manejadores.disconnect();
  assert.match(p.aviso('msg-ia'), /Se perdió la conexión/);
  p.socket.connected = false;
  enviarIA();
  assert.match(p.aviso('msg-ia'), /está caída/);
  p.socket.connected = true;
  p.manejadores.connect();
  assert.strictEqual(p.aviso('msg-ia'), null);

  // Sin confirmación del servidor.
  p.estado.error = new Error('timeout'); p.estado.ack = undefined;
  enviarIA();
  assert.match(p.aviso('msg-ia'), /No recibí confirmación/);
  p.elementos['msg-docente'].value = 'hola'; p.contexto.enviarADocente(); p.responder();
  assert.match(p.aviso('msg-docente'), /No se pudo confirmar/);
  assert.strictEqual(p.elementos['msg-docente'].value, 'hola');
  assert.strictEqual(p.elementos['chat-docente'].hijos.length, 0);

  // El error de la IA que quedó guardado se ve en el historial: no se duplica en el recuadro.
  p.elementos['msg-ia'].escribir();
  const antes = p.estado.sincronizaciones;
  p.llega('chat_ia_update', {from: 'Sistema', msg: 'El mensaje quedó guardado…', guardado: true});
  assert.strictEqual(p.aviso('msg-ia'), null);
  assert.strictEqual(p.estado.sincronizaciones, antes + 1);

  // Un aviso de otra actividad no se muestra. El de datos sensibles conserva su candado.
  p.llega('chat_ia_update', {from: 'Sistema', msg: 'ajeno', session_id: 2});
  assert.strictEqual(p.aviso('msg-ia'), null);
  p.estado.error = null; p.estado.ack = {ok: false, error: 'No se envió.', datos_sensibles: true};
  enviarIA();
  assert.strictEqual(p.aviso('msg-ia'), '🔒 No se envió.');
}

// ---- Docente: funciones sueltas de docente_core.js.
function funcionDocente(nombre) {
  const fuente = leer('docente_core.js');
  const inicio = fuente.indexOf(`window.${nombre} = async function`);
  const fin = fuente.indexOf('\n}', inicio);
  assert(inicio >= 0 && fin > inicio, 'No se encontró ' + nombre);
  return fuente.slice(inicio, fin).concat('\n}');
}

async function ejecutar(nombre, {status = 200, cuerpo = {ok: true}, argumentos = []} = {}) {
  const r = {alertas: [], llamadas: [], recargas: 0};
  const campo = {value: '', textContent: ''};
  const contexto = {
    window: {alumnoActual: 'a@x.edu', sesionActivaIdV9: 1, evaluacionDocenteEstadoV81: 'cerrada'},
    alert: t => r.alertas.push(t), confirm: () => true, prompt: () => 'BORRAR SESION',
    location: {reload: () => r.recargas++}, setTimeout: f => f(),
    el: () => campo, n: () => 0, calcularTotalEvaluacionDocenteV2: () => 7, sinPuntuarV10: () => [], qsCasoAlumno: () => '',
    fetch: async () => ({ok: status < 400, status, json: async () => cuerpo}),
  };
  ['cargarEvaluacionDocenteV2', 'cargarFichaEstadoAlumno', 'cargarResumenSesionV3', 'cargarAlumnos']
    .forEach(f => contexto[f] = () => r.llamadas.push(f));
  vm.runInNewContext(funcionDocente(nombre), contexto);
  await contexto.window[nombre](...argumentos);
  r.estado = contexto.window.evaluacionDocenteEstadoV81;
  return r;
}

(async () => {
  probarAvisos();

  const evento = {preventDefault() {}};
  let r = await ejecutar('vaciarSesionSeguro', {status: 403, cuerpo: {error: 'No autorizado'}, argumentos: [evento]});
  assert.deepStrictEqual(r.alertas, ['Error: No autorizado']);
  assert.strictEqual(r.recargas, 0);
  r = await ejecutar('vaciarSesionSeguro', {argumentos: [evento]});
  assert.deepStrictEqual(r.alertas, ['Sesión vaciada.']);
  assert.strictEqual(r.recargas, 1);

  r = await ejecutar('guardarEvaluacionDocenteV2', {cuerpo: {ok: true, evaluacion: {estado: 'cerrada'}}, argumentos: ['cerrada']});
  assert(r.llamadas.includes('cargarEvaluacionDocenteV2'), 'al cerrar se vuelve a leer el estado');
  assert(r.llamadas.includes('cargarFichaEstadoAlumno'));

  r = await ejecutar('reabrirEvaluacionDocenteV81');
  assert.strictEqual(r.estado, 'borrador');
  assert(r.llamadas.includes('cargarEvaluacionDocenteV2') && r.llamadas.includes('cargarFichaEstadoAlumno'));
  r = await ejecutar('reabrirEvaluacionDocenteV81', {status: 403, cuerpo: {error: 'No autorizado'}});
  assert.deepStrictEqual(r.alertas, ['Error: No autorizado']);
  assert.strictEqual(r.estado, 'cerrada');

  console.log('Avisos del chat, vaciado y estado de la evaluación OK.');
})().catch(e => { console.error(e); process.exit(1); });
