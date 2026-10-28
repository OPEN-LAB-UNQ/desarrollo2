// Prueba del script real con DOM y sessionStorage simulados, sin dependencias.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(__dirname + '/static/js/rebuild_draft.js', 'utf8');
const store = new Map();
function page({key='user-a:1', posted=false, answers=['','',''], receipt=null, unavailable=false}={}) {
  const fields = Object.fromEntries(answers.map((value,i)=>['a'+i,{value}]));
  fields.confirmed={checked:false}; fields.attempt_token={value:'token-1'}; fields.config_version={value:'v1'};
  const handlers={}; const status={textContent:''};
  const respuestas=answers.map((_,i)=>fields['a'+i]);
  const form={dataset:{draftKey:key,posted:posted?'1':'0'},elements:{namedItem:n=>fields[n]},addEventListener:(n,f)=>handlers[n]=f,
    querySelectorAll:()=>respuestas,querySelector:()=>null,appendChild:()=>{},insertBefore:()=>{}};
  const nodo=()=>({style:{},addEventListener:()=>{}});
  const document={createElement:nodo,getElementById:n=>({'rebuild-student-form':form,'rebuild-draft-status':status,'rebuild-saved-draft':{textContent:JSON.stringify(receipt)}}[n])};
  const sessionStorage={getItem:k=>store.get(k)||null,setItem:(k,v)=>{if(unavailable)throw new Error('quota');store.set(k,v);},removeItem:k=>store.delete(k)};
  vm.runInNewContext(source,{document,sessionStorage});
  return {fields,handlers,status};
}
let p=page(); p.fields.a0.value='Primera\nRespuesta'; p.fields.a1.value='Segunda'; p.fields.a2.value='Tercera'; p.handlers.input();
assert.equal(JSON.parse(store.get('user-a:1')).answers[0],'Primera\nRespuesta');
p=page(); assert.equal(p.fields.a0.value,'Primera\nRespuesta');
assert.equal(page({key:'user-b:1'}).fields.a0.value,'');
assert.equal(page({key:'user-a:2'}).fields.a0.value,'');
p=page({posted:true,answers:['Servidor tras error','B','C']});
assert.equal(p.fields.a0.value,'Servidor tras error');
assert.equal(JSON.parse(store.get('user-a:1')).answers[0],'Servidor tras error');
p.handlers.submit();
assert.equal(JSON.parse(store.get('user-a:1')).pending,'token-1');
page({receipt:{key:'user-a:1',token:'otro'}}); assert.ok(store.has('user-a:1'));
page({receipt:{key:'user-a:1',token:'token-1'}}); assert.ok(!store.has('user-a:1'));
p=page(); p.fields.a0.value='Edición posterior'; p.handlers.submit(); p.handlers.input();
page({receipt:{key:'user-a:1',token:'token-1'}}); assert.ok(store.has('user-a:1'));
store.set('user-a:1','no es JSON'); assert.doesNotThrow(()=>page());
p=page({unavailable:true}); p.handlers.input(); assert.match(p.status.textContent,/No se pudo conservar/);
assert.ok(!source.includes('localStorage'));
console.log('Borradores: persistencia, restauración, aislamiento, errores, confirmación y almacenamiento no disponible OK.');
