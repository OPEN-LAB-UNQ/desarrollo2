import ast
import copy
import hashlib
import json
import logging
import os
import sqlite3
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from flask import Flask, request, session, jsonify, Response
from ai_privacy import minimize_text, private_completion, educational_history, public_event, json_de_respuesta, ProveedorIAError
from ia_grupal import analizar_chat_grupal

ROOT=Path(__file__).parent


class PayloadTests(unittest.TestCase):
    def test_masks_emails_and_explicit_identifiers_not_business_numbers(self):
        text='Contactame a maria+curso&#64;ejemplo.edu.ar. DNI: 12.345.678, CUIT 20-12345678-3. Tel: +54 9 221 555-1234. Ventas $123456789, margen 25%, 2024-2026.'
        clean=minimize_text(text)
        for value in ('maria','12345678-3','12.345.678','555-1234'):self.assertNotIn(value,clean)
        for value in ('$123456789','25%','2024-2026'):self.assertIn(value,clean)

    def test_known_identifier_case_insensitive_and_word_boundaries(self):
        self.assertEqual(minimize_text('ANA-PEREZ y ana-perez',('ana-perez',)), '[identificador omitido] y [identificador omitido]')
        self.assertEqual(minimize_text('Analizar el plan',('Ana',)), 'Analizar el plan')

    def test_payload_is_copy_strips_metadata_and_disables_store(self):
        client=Mock()
        original=[{'role':'user','content':'ana@example.org','name':'secret-name'}]
        before=copy.deepcopy(original)
        private_completion(client,messages=original,store=True,user='secret',metadata={'email':'secret'},model='gpt-4o-mini')
        sent=client.chat.completions.create.call_args.kwargs
        self.assertFalse(sent['store']); self.assertNotIn('metadata',sent); self.assertNotIn('user',sent)
        self.assertEqual(sent['messages'],[{'role':'user','content':'[correo omitido]'}])
        self.assertEqual(original,before)

    def test_otro_servidor_not_sent_unsupported_storage_flag(self):
        client=Mock();private_completion(client,messages=[{'role':'user','content':'Hola'}],provider='compatible',store=True)
        self.assertNotIn('store',client.chat.completions.create.call_args.kwargs)

    def test_installed_sdk_serializes_private_payload_without_network(self):
        import httpx
        from openai import OpenAI
        captured=[]
        def transport(request):
            captured.append(json.loads(request.content))
            return httpx.Response(200,json={'id':'test','object':'chat.completion','created':1,'model':'gpt-4o-mini',
                'choices':[{'index':0,'message':{'role':'assistant','content':'Prueba'},'finish_reason':'stop'}]})
        with OpenAI(api_key='only-test',http_client=httpx.Client(transport=httpx.MockTransport(transport))) as client:
            answer=private_completion(client,model='gpt-4o-mini',messages=[{'role':'user','content':'email@example.org'}])
        self.assertEqual(answer.choices[0].message.content,'Prueba')
        self.assertFalse(captured[0]['store']);self.assertNotIn('email@example.org',json.dumps(captured))

    def test_nontext_fails_before_network_no_fallback(self):
        client=Mock()
        with self.assertRaises(TypeError):private_completion(client,messages=[{'role':'user','content':[{'text':'secret'}]}])
        client.chat.completions.create.assert_not_called()

    def test_provider_error_does_not_expose_request(self):
        client=Mock();client.chat.completions.create.side_effect=ValueError('secret@example.org private prompt')
        with self.assertRaises(RuntimeError) as caught:private_completion(client,messages=[{'role':'user','content':'Hola'}])
        self.assertNotIn('secret',str(caught.exception));self.assertTrue(caught.exception.__suppress_context__)
        self.assertEqual(client.chat.completions.create.call_count,1)

    def test_history_filters_system_and_limits(self):
        rows=[{'from':'Alumno','msg':'Primero'},{'from':'Sistema','msg':'clasificación'}, {'from':'IA','msg':'Pregunta'},{'from':'Alumno','msg':'Último'}]
        self.assertEqual(educational_history(rows,2),'IA: Pregunta\nEstudiante: Último')

    def test_alert_is_neutral_without_mutating_original(self):
        original={'tipo':'ALERTA_IA','detalle':'tramposo','actor':'ficticio'}
        rendered=public_event(original)
        self.assertNotIn('tramposo',json.dumps(rendered));self.assertTrue(rendered['clasificacion_automatica'])
        self.assertEqual(original['detalle'],'tramposo')
        self.assertEqual(public_event({'tipo':'entrega','detalle':'Lista'}),{'tipo':'entrega','detalle':'Lista'})

    def test_group_sender_names_and_emails_are_not_sent(self):
        client=Mock();client.chat.completions.create.return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{}'))])
        rows=[{'from':'Caso','msg':'Costos 1000'},{'from':'Nombre Apellido','msg':'Soy Nombre Apellido. correo otro@example.org'},{'from':'Nombre Apellido','msg':'Reviso costos'}]
        analizar_chat_grupal(rows,client)
        sent=client.chat.completions.create.call_args.kwargs['messages'][0]['content']
        self.assertNotIn('Nombre Apellido',sent);self.assertNotIn('otro@example.org',sent)
        self.assertEqual(sent.count('Participante 1:'),2);self.assertIn('Costos 1000',sent)

    def test_all_current_provider_calls_use_boundary(self):
        for file in ('app.py','ia_grupal.py'):
            self.assertNotIn('.chat.completions.create(', (ROOT/file).read_text())


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.app=Flask(__name__);self.app.secret_key='testing-only'
        self.client=Mock();self.client.chat.completions.create.return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{}'))])
        self.save=Mock(return_value=99)
        self.hia=[{'from':'Alumno','msg':'Fundamento propio, firma alumna@example.org'},{'from':'IA','msg':'¿Qué evidencia usás?'}]
        self.hdoc=[{'from':'Alumno','msg':'SECRETO_CHAT_PRIVADO'},{'from':'Docente','msg':'SECRETO_DOCENTE'}]
        self.conn=sqlite3.connect(':memory:');self.conn.row_factory=sqlite3.Row
        self.conn.executescript("CREATE TABLE mensajes(id INTEGER PRIMARY KEY,remitente TEXT,mensaje TEXT,canal TEXT,caso_id INTEGER,session_id INTEGER); INSERT INTO mensajes VALUES(1,'Ana','CURSO_CORRECTO','Grupal',1,10),(2,'Ana','CURSO_AJENO','Grupal',1,11)")
        conn=self.conn
        class DB:
            def __enter__(self):return conn
            def __exit__(self,*_):pass
        recorrido={'mecanismo':'exploracion_flexible','requiere_fuentes':False,'requiere_declaracion':False,'evidencias':{'produccion_inicial':'PUNTO_PARTIDA'},'declaracion':{}}
        self.scope={'app':self.app,'request':request,'session':session,'jsonify':jsonify,'Response':Response,
            'json':json,'hashlib':hashlib,'html':__import__('html'),'client':self.client,'logger':logging.getLogger('test'),
            'seudonimos':__import__('seudonimos'),'verificacion_citas':__import__('verificacion_citas'),'SEUDONIMO_SECRETO':'testing-only',
            'private_completion':private_completion,'educational_history':educational_history,'public_event':public_event,
            'rol_requerido':lambda role:session.get('rol')==role,'sanitizar':lambda s:s,
            '_docente_contexto_from_request':lambda _: (1,10),
            'exigir_actividad':lambda accion,alumno_id=None,session_id=None:(1,10),'_emit_docentes':lambda e,p:None,
            'get_historial':lambda *a,**k:(self.hia,self.hdoc),
            'get_entrega_final':lambda *a,**k:{'contenido_entrega':'ENTREGA_FINAL alumna@example.org'},
            'get_caso':lambda *a:{'titulo':'Caso ficticio'},'get_evaluacion_docente':lambda *a,**k:None,
            'criterios_desde_rubrica':lambda _:[],
            'get_puntaje_max_evaluacion':lambda _:35,'guardar_sugerencia_evaluacion_ia_v8':self.save,
            'get_sugerencia_evaluacion_ia_v8':lambda i:{'id':i,'alumno_id':'alumna@example.org','caso_id':1,'session_id':10,
                'payload':{'comprension_problema':5,'puntaje_total':35,'nivel_global':'Alto'}},
            'resolver_sugerencia_evaluacion_ia_v8':Mock(side_effect=lambda i,d,o='':{'id':i,'decision':d}),
            'guardar_evaluacion_docente':Mock(),'DECISIONES_SUGERENCIA_EVAL':('revisada','descartada'),
            '_json_error':lambda e:(jsonify(error=str(e)),500),
            'get_contexto_alumno_asignado':lambda:({'id':1},1,10),'estado_recorrido_edid':lambda *a:recorrido,
            'limiter':SimpleNamespace(limit=lambda _:lambda f:f),'guardar_entrega_final':self.save,
            'socketio':Mock(),'contexto_socket':lambda:{},'get_validacion_docente':lambda *a,**k:{'observaciones':'SECRETO_VALIDACION'},
            'caso_contexto_texto':lambda _: 'Caso ficticio','get_caso_activo_id':lambda:1,'get_sesion_activa_id':lambda:10,'sesion_docente_actual_id':lambda:10,
            'get_caso_activo':lambda:{},'DBConn':DB,'analizar_chat_grupal':analizar_chat_grupal,
            'get_config':lambda *a,**k:'','get_politicas_institucionales':lambda:'','os':__import__('os'),'json_de_respuesta':json_de_respuesta,'ProveedorIAError':ProveedorIAError,
            'declaracion_ia':Mock(texto=Mock(return_value='')),'AI_PROVIDERS':{'openai':{'label':'IA principal','model':'gpt-4o-mini','base_url':None}}}
        tree=ast.parse((ROOT/'app.py').read_text())
        names={'api_sugerir_devolucion_docente','api_sugerir_evaluacion_integral','seudonimo_ia','api_entregar','api_analizar_alumno','api_analizar_grupal',
            'api_resolver_sugerencia_evaluacion','_normalizar_sugerencia_eval','_texto_evidencia','_consigna_evidencias',
            'resolver_proveedor_ia','cliente_para_ia','clave_proveedor_ia','proveedor_ia_actividad','completar_ia','con_politicas_institucionales',
            '_hay_trabajo_del_estudiante','_sin_revision_afirmada','_etapas_para_ia','_neutral','_neutral_en','_sin_ausencia_de_entrega','_armar_devolucion','_sin_preguntas_repetidas'}
        constantes=('MARCO_POLITICAS','PROMPT_ANALISIS','PROMPT_EVALUAR_ENTREGA','CRITERIOS_EVAL_CLASICOS','MAX_EVIDENCIAS_POR_LISTA','MAX_TEXTO_EVIDENCIA','MUESTRA_RECIENTE',
            'SIN_REGISTRO','SIN_ENTREGA_IA','_REVISION_AFIRMADA','_ELOGIO','_VALORATIVAS','_JUICIO_ACTITUD','_CONCLUSION','_ACTITUD','_SIN_ENTREGA','_CLAUSULA_REGISTRO')
        self.scope['re']=__import__('re')
        nodes=[n for n in tree.body if (isinstance(n,ast.FunctionDef) and n.name in names) or
            (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constantes for t in n.targets))]
        exec(compile(ast.Module(body=nodes,type_ignores=[]),'actual-routes','exec'),self.scope)
        self.http=self.app.test_client()
        with self.http.session_transaction() as s:s.update(rol='docente',username='docente-ficticio')

    def tearDown(self):self.conn.close()

    def sent_text(self):return self.client.chat.completions.create.call_args.kwargs['messages'][0]['content']

    def test_feedback_and_rubric_exclude_private_chat(self):
        for route in ('sugerir_devolucion','sugerir_evaluacion_integral'):
            response=self.http.get('/api/docente/'+route+'/alumna@example.org')
            self.assertEqual(response.status_code,200,response.get_data(as_text=True))
            payload=self.sent_text()
            self.assertNotIn('SECRETO',payload);self.assertNotIn('alumna@example.org',payload)
            self.assertIn('ENTREGA_FINAL',payload);self.assertIn('Fundamento propio',payload)

    def test_evidence_by_criterion_drops_scores_total_and_level(self):
        modelo={'criterios':{'claridad':{'pasajes':['«ordena en tres pasos» muestra una estructura excelente',5],'comprobar':'¿La conclusión sigue a los datos?','puntaje':5},
                             'uso_datos':{'pasajes':['No cita cifras del caso'],'comprobar':3}},
                'comprension_problema':5,'puntaje_total':31,'nivel_global':'Alto','devolucion':'Excelente trabajo','criterios_rubrica':{'x':5},'limites':'Muestra parcial.'}
        self.client.chat.completions.create.return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(modelo)))])
        response=self.http.get('/api/docente/sugerir_evaluacion_integral/alumna@example.org')
        self.assertEqual(response.status_code,200,response.get_data(as_text=True))
        data=response.get_json()
        for prohibida in ('puntaje_total','nivel_global','devolucion','criterios_rubrica','comprension_problema','justificacion_ia'):
            self.assertNotIn(prohibida,data)
        self.assertEqual(data['criterios']['claridad'],{'pasajes':['«ordena en tres pasos»'+__import__('verificacion_citas').AVISO],'comprobar':'¿La conclusión sigue a los datos?'})
        self.assertEqual(data['criterios']['uso_datos']['pasajes'],[])
        self.assertEqual(data['criterios']['uso_datos']['comprobar'],'')
        self.assertEqual(data['limites'],'Muestra parcial.')
        self.assertEqual(len(data['criterios']),7)
        guardado=json.dumps(self.save.call_args.args[1])
        for prohibida in ('puntaje','nivel_global','Excelente','"5"',': 5'):self.assertNotIn(prohibida,guardado)
        consigna=self.sent_text()
        self.assertIn('No pongas notas',consigna);self.assertNotIn('nivel_global',consigna);self.assertNotIn('puntaje_total',consigna)

    def test_resolving_suggestion_never_touches_teacher_evaluation(self):
        guardar=self.scope['guardar_evaluacion_docente']
        for decision,esperado in (('revisada',200),('descartada',200),('aprobada',400),('aplicada',400),('rechazada',400),('',400)):
            r=self.http.post('/api/docente/sugerencia_evaluacion/7/resolver',json={'decision':decision,'estado_evaluacion':'cerrada'})
            self.assertEqual(r.status_code,esperado,decision)
            self.assertNotIn('puntaje',r.get_data(as_text=True))
        guardar.assert_not_called()

    @patch.dict(os.environ, {"ANALISIS_ENTREGA_IA": "1"})  # de fábrica viene apagado
    def test_submission_keeps_original_but_sends_minimized(self):
        with self.http.session_transaction() as s:s.update(rol='alumno',username='alumna@example.org')
        response=self.http.post('/api/alumno/entregar',json={'texto':'Entrega con alumna@example.org'})
        self.assertEqual(response.status_code,200)
        self.assertNotIn('SECRETO',self.sent_text());self.assertNotIn('alumna@example.org',self.sent_text())
        self.assertEqual(self.save.call_args.args[:2],('alumna@example.org','Entrega con alumna@example.org'))

    @patch.dict(os.environ, {"ANALISIS_ENTREGA_IA": "1"})  # de fábrica viene apagado
    def test_submission_is_saved_when_ai_fails(self):
        with self.http.session_transaction() as s:s.update(rol='alumno',username='alumna@example.org')
        self.client.chat.completions.create.side_effect=RuntimeError('proveedor caído')
        response=self.http.post('/api/alumno/entregar',json={'texto':'Entrega sin análisis'})
        self.assertEqual(response.status_code,200,response.get_data(as_text=True))
        self.assertEqual(self.save.call_args.args[:2],('alumna@example.org','Entrega sin análisis'))
        self.assertNotIn('proveedor',response.get_data(as_text=True))

    def test_analysis_excludes_private_observations(self):
        self.assertEqual(self.http.get('/api/docente/analizar/alumna@example.org').status_code,200)
        self.assertNotIn('SECRETO',self.sent_text());self.assertIn('PUNTO_PARTIDA',self.sent_text())

    def test_group_does_not_mix_sessions(self):
        self.assertEqual(self.http.get('/api/docente/analizar_grupal').status_code,200)
        self.assertIn('CURSO_CORRECTO',self.sent_text());self.assertNotIn('CURSO_AJENO',self.sent_text())

    def test_unauthorized_cannot_trigger_ai(self):
        with self.http.session_transaction() as s:s.clear()
        self.assertEqual(self.http.get('/api/docente/sugerir_devolucion/a').status_code,403)
        self.client.chat.completions.create.assert_not_called()


if __name__=='__main__':unittest.main()
