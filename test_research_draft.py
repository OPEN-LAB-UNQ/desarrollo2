import ast
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from flask import Flask
from research_draft import register_research_draft

ROOT=Path(__file__).parent

class ResearchDraftTests(unittest.TestCase):
    def setUp(self):
        self.app=Flask(__name__,template_folder=str(ROOT/'templates'))
        self.app.config.update(TESTING=True,SECRET_KEY='draft-tests-only')
        self.export=Mock(return_value='historical data must not leave')
        self.app.add_url_rule('/docente/exportar_investigacion.csv','docente_exportar_investigacion',lambda:self.export())
        self.app.add_url_rule('/docente','docente',lambda:'teaching works')
        self.app.add_url_rule('/privacidad','privacidad',lambda:'privacy')
        self.app.add_url_rule('/alumno','alumno',lambda:'learning works')
        register_research_draft(self.app)
        self.client=self.app.test_client()
    def account(self,role):
        return patch('research_draft.account_auth.current_account',return_value={'role':role} if role else None)
    def test_private_draft_teacher_only(self):
        for role in (None,'alumno'):
            with self.account(role):
                self.assertEqual(self.client.get('/docente/investigacion/borrador').status_code,403)
        with self.account('docente'):
            r=self.client.get('/docente/investigacion/borrador')
            self.assertEqual(r.status_code,200)
            self.assertIn('no-store',r.headers['Cache-Control'])
            self.assertIn('noindex',r.headers['X-Robots-Tag'])
    def test_no_collection_or_presumed_acceptance(self):
        with self.account('docente'):
            r=self.client.get('/docente/investigacion/borrador')
            text=r.get_data(as_text=True)
            self.assertIn('<fieldset disabled',text)
            self.assertNotIn('<form',text)
            self.assertNotIn(' checked',text)
            for value in ('analysis_consent','quotation_consent','históricos','doce meses','retirar'):
                self.assertIn(value,text)
            self.assertEqual(self.client.post('/docente/investigacion/borrador',data={'analysis_consent':'yes'}).status_code,405)
    def test_historical_export_denied_even_with_query(self):
        with self.account('docente'):
            for path in ('/docente/exportar_investigacion.csv','/docente/exportar_investigacion.csv?session_id=46'):
                r=self.client.get(path)
                self.assertEqual(r.status_code,409)
                self.assertEqual(r.json['estado'],'proyecto_no_iniciado')
                self.assertNotIn('historical data',r.get_data(as_text=True))
        self.export.assert_not_called()
    def test_student_cannot_export(self):
        for role in (None,'alumno'):
            with self.account(role):
                self.assertEqual(self.client.get('/docente/exportar_investigacion.csv').status_code,403)
        self.export.assert_not_called()
    def test_teaching_not_blocked(self):
        for path in ('/docente','/alumno','/privacidad'):
            self.assertEqual(self.client.get(path).status_code,200)
    def test_registration_and_no_student_invitation(self):
        tree=ast.parse((ROOT/'app.py').read_text())
        calls=[node for node in tree.body if isinstance(node,ast.Expr) and isinstance(node.value,ast.Call)]
        self.assertTrue(any(isinstance(n.value.func,ast.Name) and n.value.func.id=='register_research_draft' for n in calls))
        self.assertNotIn('research_consent_draft',(ROOT/'templates/alumno.html').read_text())
        self.assertNotIn('id="exportar-investigacion"',(ROOT/'templates/docente.html').read_text())

if __name__=='__main__':unittest.main()
