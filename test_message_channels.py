import sqlite3
import unittest
from message_channels import message_kind, MESSAGE_KIND_SQL, is_acknowledgement
from db_backend import _translate_sql

class Contracts(unittest.TestCase):
    def test_sql_python_same(self):
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE mensajes (alumno_id,espacio,canal,tipo_evento)')
        for space in [None,'General','IA','Alumno ↔ IA','Docente','Pares','Grupal']:
            for channel in [None,'ia','IA','Alumno','Canal','Docente','Evaluacion','Grupal']:
                for event in ['chat','coevaluacion']:
                    row=dict(alumno_id='alumno',espacio=space,canal=channel,tipo_evento=event)
                    db.execute('DELETE FROM mensajes')
                    db.execute('INSERT INTO mensajes VALUES (?,?,?,?)',tuple(row.values()))
                    self.assertEqual(message_kind(row),db.execute('SELECT '+MESSAGE_KIND_SQL+' FROM mensajes').fetchone()[0])

    def test_ack_not_questions(self):
        self.assertTrue(is_acknowledgement('Muchas gracias😁'))
        self.assertFalse(is_acknowledgement('Gracias, ¿hasta cuándo puedo entregar?'))

    def test_upserts_without_space(self):
        for clause in ['ON CONFLICT(id)','ON CONFLICT (id)','ON\nCONFLICT(id)']:
            sql,_,wants_id=_translate_sql('INSERT INTO rebuild_config (session_id) VALUES (?) '+clause+' DO NOTHING')
            self.assertFalse(wants_id)
            self.assertNotIn('RETURNING',sql)
        _,_,wants_id=_translate_sql('INSERT INTO mensajes (mensaje) VALUES (?)')
        self.assertTrue(wants_id)

if __name__=='__main__': unittest.main()
