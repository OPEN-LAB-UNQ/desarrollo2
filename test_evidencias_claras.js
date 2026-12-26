// Pasajes por criterio: sin calificar, con su origen, lo dudoso aparte, y nada se inyecta.
const assert = require("assert");
const fs = require("fs");

const codigo = fs.readFileSync("static/js/docente_core.js", "utf8");
const tramo = (desde, hasta) => { const a = codigo.indexOf(desde), b = codigo.indexOf(hasta, a); assert.ok(a > 0 && b > a, "no encuentro " + desde); return codigo.slice(a, b); };
const esc = t => String(t || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const { leerPuntoEvidencia, ordenarEvidencias, htmlEvidencias, cuerpoEvidencia } = new Function("esc",
    tramo("function leerPuntoEvidencia", "window.abrirEvidenciasV10 =") + "return { leerPuntoEvidencia, ordenarEvidencias, htmlEvidencias, cuerpoEvidencia };")(esc);

assert.deepStrictEqual(leerPuntoEvidencia("«solo la cita»"), { cita: "solo la cita", texto: "", avisos: [] });
const data = {
    nombres: ["a", "b", "c"].map(id => ({ id, nombre: "Criterio " + id })),
    criterios: {
        a: { pasajes: ["«mido la demora»", "«de la IA» ⚠ Esta frase no la escribió el estudiante: revisá quién la dijo."], comprobar: "¿Cómo lo mediría?" },
        // Formato anterior: se toma la cita y se pierde la calificación.
        b: { a_favor: ["«comparo dos opciones»: muy bien logrado."], en_contra: ["«hacelo vos»: no hay propuesta.", "No se presenta nada."] },
        c: { pasajes: ["«con <img src=x>»"] },
    },
    origenes: { "mido la demora": "Entrega final" },
    limites: "Muestra parcial.",
};
const orden = ordenarEvidencias(data).criterios;
assert.deepStrictEqual(orden.map(c => [c.pasajes.length, c.revisar.length]), [[1, 1], [2, 0], [1, 0]]);
const html = htmlEvidencias(data, { a: "Claridad." });
for (const texto of ["«mido la demora»", "Entrega final", "Revisar antes de usar", "Hay 1 cita para revisar", "Pasajes: 2", "Qué comprobar:", "¿Cómo lo mediría?"]) assert.ok(html.includes(texto), texto);
for (const texto of ["A favor", "en contra", "En contra", "bien logrado", "no hay propuesta", "No se presenta"]) assert.ok(!html.includes(texto), "no debe calificar: " + texto);
assert.ok(cuerpoEvidencia({ pasajes: [], revisar: [], comprobar: "" }).includes("No se encontraron pasajes."));
assert.ok(!html.includes("<img"), "el texto de la IA se escapa");
assert.ok(!/\son[a-z]+=/.test(html), "sin manejadores en línea: la política de seguridad los bloquea");
const acciones = fs.readFileSync("static/js/security_actions.js", "utf8");
assert.ok(acciones.includes("case 'evidencias':") && acciones.includes("case 'pregunta':"), "faltan acciones");
const enCuadro = htmlEvidencias(data, {}, true);
assert.ok(enCuadro.includes("Los pasajes están en el cuadro") && !enCuadro.includes("evid-criterio"), "con cuadro no se repiten las tarjetas");

// El ponderado suma lo mismo que la nota, con y sin pesos.
const ponderados = new Function(tramo("function ponderadosEvaluacion", "function pintarPonderadosV10") + "return ponderadosEvaluacion;")();
const suma = l => l.reduce((a, c) => a + c.aporte, 0);
const iguales = ponderados([5, 5, 0, 0, 0, 0, 0].map(valor => ({ peso: 1, tope: 5, valor })), 10);
assert.ok(Math.abs(suma(iguales) - 100 / 35) < 1e-9 && Math.abs(iguales[0].parte - 100 / 7) < 1e-9);
const pesados = ponderados([{ peso: 30, tope: 4, valor: 4 }, { peso: 70, tope: 4, valor: 2 }], 10);
assert.deepStrictEqual(pesados.map(c => [Math.round(c.parte), Math.round(c.aporte * 100) / 100]), [[30, 3], [70, 3.5]]);
assert.strictEqual(suma(ponderados([5, 4, 3].map(valor => ({ peso: 1, tope: 5, valor })), 35)), 28);

// Criterios y pesos al armar el caso.
const editor = new Function(tramo("function rubricaDesdeCriterios", "function filaCriterio") + "return { rubricaDesdeCriterios, criteriosParaEditar, criteriosDeTexto };")();
const tres = [["Diagnóstico", "qué pasa", "50"], ["Flujos: caja", "cuánto falta", "30"], ["Decisión", "qué elige", "20"]].map(([nombre, descripcion, peso]) => ({ nombre, descripcion, peso }));
const r = editor.rubricaDesdeCriterios([...tres, { nombre: "", descripcion: "", peso: "" }]);
assert.strictEqual(r.texto, "- Diagnóstico (peso 50): qué pasa\n- Flujos - caja (peso 30): cuánto falta\n- Decisión (peso 20): qué elige");
assert.deepStrictEqual(editor.criteriosDeTexto(r.texto).map(c => c.peso), [50, 30, 20]);
assert.ok(editor.rubricaDesdeCriterios(tres.map(c => ({ ...c, peso: "" }))).texto.startsWith("- Diagnóstico: qué pasa"));
for (const [filas, motivo] of [[tres.slice(0, 2), "tres criterios"], [tres.map((c, i) => ({ ...c, peso: i ? c.peso : "40" })), "suman 90"],
    [tres.map((c, i) => ({ ...c, peso: i ? c.peso : "" })), "todos los criterios"], [tres.map(c => ({ ...c, nombre: "x" })), "necesita un nombre"],
    [[tres[0], tres[0], tres[2]], "mismo nombre"]]) assert.ok(editor.rubricaDesdeCriterios(filas).error.includes(motivo), motivo);
assert.deepStrictEqual(editor.criteriosParaEditar([2, 3, 2, 2, 1].map(p => ({ nombre: "n" + p, descripcion: "d", peso: p }))).map(c => c.peso), [20, 30, 20, 20, 10]);
assert.strictEqual(editor.criteriosParaEditar([1, 1, 1].map((p, i) => ({ nombre: "n" + i, descripcion: "", peso: p }))).reduce((a, c) => a + c.peso, 0), 100);
assert.ok(editor.rubricaDesdeCriterios(tres.map(c => ({ ...c, descripcion: "" }))).texto.includes("- Decisión (peso 20): Decisión"));
assert.deepStrictEqual(editor.criteriosParaEditar([{ nombre: "A", descripcion: "2 de 10 puntos", peso: 2 }, { nombre: "B", descripcion: "B", peso: 3 }, { nombre: "C", descripcion: "qué mira", peso: 5 }]).map(c => c.descripcion), ["", "", "qué mira"]);
const htmlPropuesta = new Function("esc", tramo("function htmlPropuesta", "window.abrirEvidenciasV10 =") + "return htmlPropuesta;")(esc);
const lectura = (nombre, puntaje) => ({ nombre, propuestas: { a: { puntaje, motivo: "nombra una medición <b>", pasajes: ["«mido»"] } } });
const propuesta = htmlPropuesta("a", [lectura("Uno", 3), lectura("Dos", 1)], 4);
for (const texto of ["se separan mucho", "Puntaje propuesto: <strong>3</strong> de 4", 'data-security-value="1|a"', "Usar 1", "&lt;b&gt;", "«mido»"]) assert.ok(propuesta.includes(texto), texto);
assert.ok(propuesta.indexOf("nombra") < propuesta.indexOf("Puntaje propuesto"), "las razones van antes que el número");
assert.ok(!htmlPropuesta("a", [lectura("Uno", 3), lectura("Dos", 2)], 4).includes("se separan"), "un punto de diferencia es lo esperable");
assert.ok(htmlPropuesta("b", [lectura("Uno", 3)], 4).includes("No propone puntaje"));
assert.ok(fs.readFileSync("static/js/security_actions.js", "utf8").includes("case 'usar-puntaje':"));
console.log("pasajes, ponderados y criterios: ok");
