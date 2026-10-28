"""Ampliación aditiva; datos ficticios, sin modelos externos ni base productiva."""
import json
import unittest
import test_rebuild
from rebuild_guidance import CONTROL_QUESTION, reading_support, compose_feedback


class RebuildExtensionTests(test_rebuild.RebuildTests):
    def control_config(self, enabled=True):
        form=self.fields(self.teacher.get('/rebuild'))
        form.update(action='config',enabled='on',q0='Recorrido',q1='Decisión',q2='La demanda se duplica.',q3=CONTROL_QUESTION)
        if enabled: form['control_enabled']='on'
        return self.teacher.post('/rebuild',data=form)

    def four_answers(self):
        self.assertEqual(self.control_config().status_code,302)
        form=self.fields(self.student.get('/rebuild'))
        form.update(a0='Recorrido propio',a1='Decisión y criterios',a2='Cambio justificado',a3='Lo sostengo por estas razones.',confirmed='on')
        return form

    def test_optional_question_preserves_old_attempts_and_grades(self):
        old=self.submission(); self.student.post('/rebuild',data=old)
        current=self.four_answers()
        self.assertEqual(self.student.post('/rebuild',data=current).status_code,302)
        rows=self.conn.execute('SELECT questions,answers FROM rebuild_attempts ORDER BY created_at').fetchall()
        self.assertEqual([len(json.loads(r['questions'])) for r in rows],[3,4])
        self.assertEqual([len(json.loads(r['answers'])) for r in rows],[3,4])
        self.assertEqual(json.loads(rows[1]['answers'])[3],current['a3'])
        self.assertEqual(self.conn.execute('SELECT nota FROM evaluaciones_docentes').fetchone()[0],8)

    def test_fourth_answer_required_only_when_enabled(self):
        form=self.four_answers(); form['a3']=''
        response=self.student.post('/rebuild',data=form)
        self.assert_preserved(response,form,400)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM rebuild_attempts').fetchone()[0],0)

    def test_fourth_answer_preserved_after_config_changes(self):
        form=self.four_answers()
        self.assertEqual(self.control_config(False).status_code,302)
        response=self.student.post('/rebuild',data=form)
        self.assert_preserved(response,form,409)
        self.assertIn(form['a3'],response.get_data(as_text=True))
        form['config_version']=self.fields(response)['config_version']
        # A second submit must never silently discard the orphan fourth answer.
        self.assertEqual(self.student.post('/rebuild',data=form).status_code,409)
        form['a3']=''
        self.assertEqual(self.student.post('/rebuild',data=form).status_code,302)

    def test_three_question_form_survives_additional_question(self):
        form=self.submission(); self.control_config()
        response=self.student.post('/rebuild',data=form)
        self.assert_preserved(response,form,409)
        self.assertIn('name="a3"',response.get_data(as_text=True))

    def test_config_rejects_empty_control_question(self):
        form=self.fields(self.teacher.get('/rebuild'))
        form.update(action='config',enabled='on',control_enabled='on',q0='Uno',q1='Dos',q2='Tres',q3=' ')
        self.assertEqual(self.teacher.post('/rebuild',data=form).status_code,400)

    def test_trajectory_saved_as_explicit_student_visible_feedback(self):
        form=self.four_answers(); self.student.post('/rebuild',data=form)
        response=self.teacher.get('/rebuild?attempt='+form['attempt_token'])
        self.assertIn('trajectory_initial',response.get_data(as_text=True))
        feedback=self.fields(response)
        feedback.update(action='feedback',attempt_id=form['attempt_token'],feedback='Revisaste los límites.',
                        trajectory_initial='No registrado',trajectory_turn='Mensaje 12: objeción',
                        trajectory_final='Prueba pequeña',trajectory_present='Amplía con condiciones')
        self.assertEqual(self.teacher.post('/rebuild',data=feedback).status_code,302)
        body=self.student.get('/rebuild').get_data(as_text=True)
        for text in ('No registrado','Mensaje 12: objeción','Prueba pequeña','Amplía con condiciones'):
            self.assertIn(text,body)
        self.assertEqual(self.conn.execute('SELECT nota FROM evaluaciones_docentes').fetchone()[0],8)

    def test_support_scoped_and_escaped_and_never_sent_to_student(self):
        form=self.four_answers(); self.student.post('/rebuild',data=form)
        rows=[(1,'alumno-prueba',10,1,'alumno-prueba','ia','Revisaría el supuesto <script>alert(1)</script>','2026-09-28T10:00:00'),
              (2,'otro-alumno',10,1,'otro-alumno','ia','Alternativa de otra persona','2026-09-28T10:00:01'),
              (3,'alumno-prueba',10,2,'alumno-prueba','ia','Alternativa en otra cursada','2026-09-28T10:00:02')]
        self.conn.executemany('INSERT INTO mensajes VALUES(?,?,?,?,?,?,?,?)',rows); self.conn.commit()
        before=self.conn.execute('SELECT COUNT(*) FROM mensajes').fetchone()[0]
        body=self.teacher.get('/rebuild?attempt='+form['attempt_token']).get_data(as_text=True)
        self.assertIn('Coincidencia de vocabulario',body)
        self.assertIn('href="#rebuild-message-1"',body)
        self.assertNotIn('Alternativa de otra persona',body)
        self.assertNotIn('Alternativa en otra cursada',body)
        self.assertNotIn('<script>alert(1)</script>',body)
        self.assertNotIn('Coincidencia de vocabulario',self.student.get('/rebuild').get_data(as_text=True))
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM mensajes').fetchone()[0],before)


class GuidanceTests(unittest.TestCase):
    def test_no_private_chat_or_ia_turn_classified_as_student(self):
        base=dict(id=1,canal='ia',remitente='alumno',mensaje='Revisaría una alternativa',t='2026-09-30')
        for patch in (dict(remitente='IA'),dict(canal='docente'),dict(espacio='docente'),dict(espacio='pares')):
            self.assertEqual(reading_support([dict(base,**patch)],'alumno-test'),[])
        self.assertTrue(reading_support([base],'alumno-test'))

    def test_plain_nonmatching_text_does_not_produce_verdict(self):
        self.assertEqual(reading_support([dict(id=1,canal='ia',remitente='alumno',mensaje='Hola')],'x'),[])

    def test_feedback_limits_and_required_reasoning(self):
        with self.assertRaises(ValueError): compose_feedback({'trajectory_initial':'Supuesto'})
        with self.assertRaises(ValueError): compose_feedback({'feedback':'x'*19999,'trajectory_initial':'y'*100})
        self.assertEqual(compose_feedback({'feedback':'Lectura humana'}),'Lectura humana')


if __name__=='__main__':unittest.main()
