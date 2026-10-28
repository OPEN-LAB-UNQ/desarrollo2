import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from privacy_export import collect, save_review_bundle


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.c.row_factory = sqlite3.Row
        self.addCleanup(self.c.close)
        self.c.executescript('''CREATE TABLE auth_accounts(id,email,role,enabled,must_change,created_at,updated_at,password_hash);
            INSERT INTO auth_accounts VALUES(1,'a@example.invalid','alumno',1,0,1,1,'NEVER_EXPORT');
            INSERT INTO auth_accounts VALUES(2,'b@example.invalid','alumno',1,0,1,1,'OTHER_SECRET');
            CREATE TABLE mensajes(id,alumno_id,mensaje,session_id);
            INSERT INTO mensajes VALUES(1,'a@example.invalid','own',1);
            INSERT INTO mensajes VALUES(2,'b@example.invalid','not yours',1);
            CREATE TABLE auth_sessions(token_hash,account_id);
            INSERT INTO auth_sessions VALUES('SECRET_TOKEN',1);
            CREATE TABLE evaluaciones_coevaluacion(id,revisor_id,evaluado_id,devolucion);
            INSERT INTO evaluaciones_coevaluacion VALUES(1,'b@example.invalid','a@example.invalid','review');
            INSERT INTO evaluaciones_coevaluacion VALUES(2,'b@example.invalid','c@example.invalid','unrelated');
            CREATE TABLE juicio_docente_dialogos(id,alumno_id,caso_id,session_id,docente,rol,mensaje,t);
            INSERT INTO juicio_docente_dialogos VALUES(1,'a@example.invalid',1,1,'d@example.invalid','docente','juicio propio',1);
            INSERT INTO juicio_docente_dialogos VALUES(2,'b@example.invalid',1,1,'d@example.invalid','docente','juicio ajeno',1);''')

    def test_exact_subject_only(self):
        value = collect(self.c, ' A@EXAMPLE.INVALID ')
        self.assertEqual(value['counts']['mensajes'], 1)
        self.assertEqual(value['records']['mensajes'][0]['mensaje'], 'own')
        self.assertNotIn('not yours', json.dumps(value))

    def test_teacher_judgment_included(self):
        value = collect(self.c, 'a@example.invalid')
        self.assertEqual(value['counts']['juicio_docente_dialogos'], 1)
        self.assertIn('juicio propio', json.dumps(value))
        self.assertNotIn('juicio ajeno', json.dumps(value))

    def test_secrets_excluded(self):
        data = json.dumps(collect(self.c, 'a@example.invalid'))
        for forbidden in ('NEVER_EXPORT', 'OTHER_SECRET', 'SECRET_TOKEN', 'password_hash', 'auth_sessions'):
            self.assertNotIn(forbidden, data)

    def test_third_party_content_requires_review(self):
        value = collect(self.c, 'a@example.invalid')
        self.assertEqual(value['counts']['evaluaciones_coevaluacion'], 1)
        self.assertTrue(value['requires_human_review'])
        self.assertIn('BORRADOR', value['status'])
        self.assertNotIn('unrelated', json.dumps(value))

    def test_sql_injection_cannot_select_others(self):
        value = collect(self.c, "x'OR'1'='1@example.invalid")
        self.assertEqual(value['counts']['mensajes'], 0)

    def test_readonly_connection(self):
        self.c.execute('PRAGMA query_only=ON')
        self.assertEqual(collect(self.c, 'a@example.invalid')['counts']['mensajes'], 1)

    def test_permissions_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            root.chmod(0o700)
            path = save_review_bundle(root / 'DER-2026-TEST', collect(self.c, 'a@example.invalid'), 'test')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            with self.assertRaises(FileExistsError):
                save_review_bundle(path.parent, {}, 'test')

    def test_reject_public_parent(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            root.chmod(0o755)
            with self.assertRaises(ValueError):
                save_review_bundle(root / 'case', {}, 'test')


if __name__ == '__main__':
    unittest.main()
