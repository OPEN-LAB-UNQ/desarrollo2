"""Rebuild con una IA nueva, sobre la aplicación completa, con datos ficticios y la IA simulada."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_privacy_regressions as base
import rebuild_ia

A, db = base.A, base.db
PREVIO = ('CENTINELA_DIALOGO_ALUMNO', 'CENTINELA_DIALOGO_IA', 'CENTINELA_CHAT_DOCENTE', 'CENTINELA_ENTREGA',
          'CENTINELA_PUNTO_PARTIDA', 'CENTINELA_INTENTO_ANTERIOR', 'CENTINELA_DEVOLUCION', 'CENTINELA_OTRO_ESTUDIANTE',
          'CENTINELA_OTRA_CONVERSACION')


class RebuildIATests(base.PrivacyRegressionTests):
    def setUp(self):
        super().setUp()
        db.guardar(self.student, 'Alumno', 'IA', 'CENTINELA_DIALOGO_ALUMNO', espacio='IA', caso_id=self.cb, session_id=self.sb)
        db.guardar(self.student, 'IA', 'Alumno', 'CENTINELA_DIALOGO_IA', espacio='IA', caso_id=self.cb, session_id=self.sb)
        db.guardar(self.student, 'Alumno', 'Canal', 'CENTINELA_CHAT_DOCENTE', espacio='Docente', caso_id=self.cb, session_id=self.sb)
        db.guardar(self.peer, 'Alumno', 'IA', 'CENTINELA_OTRO_ESTUDIANTE', espacio='IA', caso_id=self.cb, session_id=self.sb)
        db.guardar_entrega_final(self.student, 'CENTINELA_ENTREGA', '', '', '', session_id=self.sb, caso_id=self.cb)
        db.guardar_evidencia_aprendizaje(self.student, 'inicial', 'CENTINELA_PUNTO_PARTIDA', caso_id=self.cb, session_id=self.sb)
        with A.DBConn() as c:
            c.execute('INSERT INTO rebuild_attempts(id,session_id,caso_id,alumno_id,questions,answers,created_at,config_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('viejo', self.sb, self.cb, self.student, json.dumps(['p']), json.dumps(['CENTINELA_INTENTO_ANTERIOR']), '2026-01-01T00:00:00+00:00', 'v0'))
            c.execute('INSERT INTO rebuild_feedback(id,attempt_id,teacher,feedback,created_at) VALUES(?,?,?,?,?)',
                      ('dev', 'viejo', 'admin', 'CENTINELA_DEVOLUCION', '2026-01-02T00:00:00+00:00'))
        rebuild_ia.guardar_mensaje(A.DBConn, self.sb, self.student, 'otra-conversacion', 'estudiante', 'CENTINELA_OTRA_CONVERSACION')
        with A.DBConn() as c:
            c.execute('INSERT INTO rebuild_attempts(id,session_id,caso_id,alumno_id,questions,answers,created_at,config_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('otra-conversacion', self.sb, self.cb, self.student, json.dumps(['p']), json.dumps(['r']), '2026-01-03T00:00:00+00:00', 'v0'))
        self.enviado = []
        def falsa(client, **kwargs):
            self.enviado.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='¿Qué dato te haría cambiar? <b>&'))])
        patcher = patch.object(A, 'private_completion', falsa)
        patcher.start()
        self.addCleanup(patcher.stop)

    def configurar(self, forma='con_ia', version='v1', enabled=1):
        with A.DBConn() as c:
            c.execute('DELETE FROM rebuild_config WHERE session_id=?', (self.sb,))
            c.execute('INSERT INTO rebuild_config(session_id,enabled,questions,updated_at,teacher,forma) VALUES(?,?,?,?,?,?)',
                      (self.sb, enabled, json.dumps(['Recorrido', 'Decisión', 'El costo sube un 20 %']), version, 'admin', forma))

    def abrir(self):
        r = self.student_client.get('/rebuild')
        self.assertEqual(r.status_code, 200)
        with self.student_client.session_transaction() as s:
            self.datos = dict(csrf=s['rebuild_csrf'], session_id=str(self.sb), config_version='v1',
                              conversacion=s.get('rebuild_attempt_token'))
        return r.get_data(as_text=True)

    def pedir(self, texto='Quiero repensar el precio', ruta='/rebuild/ia', **extra):
        return self.student_client.post(ruta, json=dict(self.datos, mensaje=texto, **extra))

    def enviar(self):
        return self.student_client.post('/rebuild', data=dict(
            csrf=self.datos['csrf'], session_id=str(self.sb), action='submit', config_version='v1',
            attempt_token=self.datos['conversacion'], a0='uno', a1='dos', a2='tres', confirmed='on'))

    def intentos(self):
        with A.DBConn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM rebuild_attempts WHERE config_version='v1' ORDER BY created_at").fetchall()]

    def test_nada_del_historial_previo_viaja_al_modelo(self):
        self.configurar()
        pagina = self.abrir()
        for centinela in ('CENTINELA_DIALOGO_ALUMNO', 'CENTINELA_ENTREGA', 'CENTINELA_PUNTO_PARTIDA'):
            self.assertNotIn(centinela, pagina)
        self.assertEqual(self.pedir('Primer mensaje').status_code, 200)
        self.assertEqual(self.pedir('Segundo mensaje').status_code, 200)
        self.assertEqual(len(self.enviado), 2)
        viajado = json.dumps([k['messages'] for k in self.enviado], ensure_ascii=False)
        for centinela in PREVIO:
            self.assertNotIn(centinela, viajado)
        roles = [m['role'] for m in self.enviado[1]['messages']]
        self.assertEqual(roles, ['system', 'user', 'assistant', 'user'])
        self.assertIn('Compartido B', self.enviado[1]['messages'][0]['content'])

    def test_registra_pedidos_respuestas_y_marcas(self):
        self.configurar()
        self.abrir()
        r = self.pedir('Pedido con <etiqueta>')
        self.assertEqual(r.get_json()['respuesta']['contenido'], '¿Qué dato te haría cambiar? <b>&')
        rid = r.get_json()['respuesta']['id']
        for marca in ('aceptada', 'descartada'):
            self.assertEqual(self.pedir(ruta='/rebuild/marca', mensaje_id=rid, marca=marca, nota='porque sí').status_code, 200)
        self.assertEqual(self.pedir(ruta='/rebuild/marca', mensaje_id=r.get_json()['mensaje_id'], marca='aceptada').status_code, 404)
        sueltas = self.admin_client.get('/rebuild?session_id=%d' % self.sb).get_data(as_text=True)
        self.assertIn('sin reconstrucción enviada', sueltas)
        self.assertIn('Pedido con &lt;etiqueta&gt;', sueltas)
        self.assertEqual(self.enviar().status_code, 302)
        ficha = self.admin_client.get('/rebuild?session_id=%d' % self.sb).get_data(as_text=True)
        for texto in ('Obtenida con una IA nueva', 'Obtenida sin asistencia', 'Pedido con &lt;etiqueta&gt;', 'Lo tomó', 'Lo descartó', 'porque sí'):
            self.assertIn(texto, ficha)
        self.assertEqual(self.intentos()[0]['forma'], 'con_ia')
        self.assertEqual(self.intentos()[0]['id'], self.datos['conversacion'])

    def test_cada_intento_abre_una_conversacion_nueva(self):
        self.configurar()
        self.abrir()
        primera = self.datos['conversacion']
        self.pedir('CENTINELA_PRIMERA')
        with self.student_client.session_transaction() as s:
            s.pop('rebuild_attempt_token')
        self.abrir()
        self.assertEqual(self.datos['conversacion'], primera)  # sin enviar: se retoma
        self.assertEqual(self.enviar().status_code, 302)
        self.abrir()
        self.assertNotEqual(self.datos['conversacion'], primera)
        self.enviado.clear()
        self.pedir('Otra vuelta')
        self.assertNotIn('CENTINELA_PRIMERA', json.dumps(self.enviado[0]['messages']))

    def test_sin_asistencia_no_usa_la_ia_ni_adjunta_conversaciones(self):
        self.configurar()
        self.abrir()
        self.pedir('Antes de cambiar la forma')
        self.configurar('sin_asistencia')
        self.assertEqual(self.pedir().status_code, 403)
        pagina = self.abrir()
        self.assertIn('no incorpora asistencia de IA', pagina)
        self.assertNotIn('id="rebuild-ia"', pagina)
        self.assertEqual(self.enviar().status_code, 302)
        intento = self.intentos()[0]
        self.assertEqual(intento['forma'], 'sin_asistencia')
        self.assertNotEqual(intento['id'], self.datos['conversacion'])
        self.assertIn('hubo una conversación de reconstrucción con IA',
                      self.admin_client.get('/rebuild?session_id=%d' % self.sb).get_data(as_text=True))

    def test_bloqueos(self):
        self.configurar(enabled=0)
        self.abrir()
        self.datos['conversacion'] = self.datos['conversacion'] or 'x'
        self.assertEqual(self.pedir().status_code, 403)
        self.configurar()
        self.abrir()
        self.assertEqual(self.pedir(csrf='otro').status_code, 403)
        self.assertEqual(self.pedir(conversacion='ajena').status_code, 409)
        self.assertEqual(self.pedir(config_version='vieja').status_code, 409)
        self.assertEqual(self.pedir('  ').status_code, 400)
        with A.DBConn() as c:
            c.execute('UPDATE estado_alumnos SET congelado=1 WHERE alumno_id=? AND session_id=?', (self.student, self.sb))
        self.assertEqual(self.pedir().status_code, 403)
        self.assertEqual(self.enviado, [])

    def test_si_la_ia_falla_el_pedido_queda_registrado(self):
        self.configurar()
        self.abrir()
        with patch.object(A, 'private_completion', side_effect=RuntimeError('caída')):
            r = self.pedir('Pedido sin respuesta')
        self.assertEqual(r.status_code, 502)
        self.assertEqual([m['contenido'] for m in rebuild_ia.mensajes(A.DBConn, self.sb, self.student)
                          if m['conversacion'] == self.datos['conversacion']], ['Pedido sin respuesta'])

    def test_el_juicio_docente_separa_las_formas(self):
        self.configurar()
        self.abrir()
        self.enviar()
        texto = A._reconstruccion_para_juicio(self.student, self.sb)
        self.assertIn('con una IA nueva', texto)
        self.assertIn('hecha sin asistencia', texto)

    def test_exportacion_y_borrado_incluyen_la_conversacion(self):
        import privacy_export, activity_cleanup
        self.configurar()
        self.abrir()
        rid = self.pedir('Dato propio').get_json()['respuesta']['id']
        self.pedir(ruta='/rebuild/marca', mensaje_id=rid, marca='aceptada')
        with A.DBConn() as c:
            datos = privacy_export.collect(c, self.student)['records']
            self.assertTrue(datos['rebuild_ia_mensajes'])
            self.assertTrue(datos['rebuild_ia_marcas'])
            activity_cleanup.delete_activity_records(c, self.cb, self.sb, self.student)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM rebuild_ia_mensajes').fetchone()[0], 0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM rebuild_ia_marcas').fetchone()[0], 0)


class BibliografiaRebuildTests(RebuildIATests):
    TEXTO = ('El punto de equilibrio indica cuantas unidades hay que vender para cubrir los costos fijos '
             'y los costos variables de un emprendimiento antes de obtener ganancia. ') * 3

    def cargar(self, sid=None):
        import bibliografia
        bibliografia.ensure_schema(A.DBConn)
        bibliografia.guardar_documento(A.DBConn, sid or self.sb, 'Costos para emprender', 'Autora Ficticia',
                                       'costos.txt', self.TEXTO.encode(), 'admin')

    def turnos_estudiante(self):
        return [m for m in rebuild_ia.mensajes(A.DBConn, self.sb, self.student)
                if m['rol'] == 'estudiante' and m['conversacion'] == self.datos['conversacion']]

    def test_recibe_solo_los_fragmentos_relacionados_y_quedan_registrados(self):
        self.cargar()
        self.configurar()
        alumno = self.abrir()
        self.pedir('No sé si los costos fijos cambian el equilibrio')
        self.pedir('zzzz qqqq')
        sistema = [k['messages'][0]['content'] for k in self.enviado]
        self.assertIn('Costos para emprender', sistema[0])
        self.assertIn('punto de equilibrio', sistema[0])
        self.assertNotIn('BIBLIOGRAFÍA', sistema[1])
        viajado = json.dumps([k['messages'] for k in self.enviado], ensure_ascii=False)
        for centinela in PREVIO:
            self.assertNotIn(centinela, viajado)
        primero, segundo = self.turnos_estudiante()
        self.assertEqual(primero['fragmentos'][0]['titulo'], 'Costos para emprender')
        self.assertEqual(segundo['fragmentos'], [])
        ficha = self.admin_client.get('/rebuild?session_id=%d' % self.sb).get_data(as_text=True)
        self.assertIn('Bibliografía que recibió la IA', ficha)
        self.assertIn('La IA no recibió fragmentos', ficha)
        self.assertNotIn('punto de equilibrio', self.abrir())
        self.enviar()
        propia = self.abrir()
        self.assertNotIn('Bibliografía que recibió la IA', propia)
        self.assertNotIn('punto de equilibrio', propia)

    def test_la_bibliografia_de_otra_actividad_no_viaja(self):
        self.cargar(self.sa)
        self.configurar()
        self.abrir()
        self.pedir('costos fijos y equilibrio')
        self.assertNotIn('Costos para emprender', self.enviado[0]['messages'][0]['content'])

    def test_una_copia_del_texto_no_llega_al_estudiante(self):
        self.cargar()
        self.configurar()
        self.abrir()
        copia = 'Según el texto, el punto de equilibrio indica cuantas unidades hay que vender para cubrir los costos.'
        llamadas = []
        def copiona(client, **kwargs):
            llamadas.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=copia))])
        with patch.object(A, 'private_completion', copiona):
            r = self.pedir('Resumime lo que dice sobre costos y equilibrio')
        self.assertEqual(len(llamadas), 2)
        self.assertEqual(r.get_json()['respuesta']['contenido'], rebuild_ia.PREGUNTA_DE_RESERVA)

    def test_sin_asistencia_no_busca_bibliografia(self):
        self.cargar()
        self.configurar('sin_asistencia')
        pagina = self.abrir()
        self.assertEqual(self.pedir('costos').status_code, 403)
        self.assertEqual(self.enviado, [])
        self.assertIn('no incorpora asistencia de IA', pagina)


for nombre in [n for n in dir(RebuildIATests) if n.startswith('test_') and n not in BibliografiaRebuildTests.__dict__]:
    setattr(BibliografiaRebuildTests, nombre, None)

# Las pruebas heredadas ya corren en su módulo.
for nombre in [n for n in dir(base.PrivacyRegressionTests) if n.startswith('test_')]:
    if nombre not in RebuildIATests.__dict__:
        setattr(RebuildIATests, nombre, None)

if __name__ == '__main__':
    unittest.main()
