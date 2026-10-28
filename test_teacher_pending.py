import sqlite3,unittest
from teacher_pending import pending_threads

class PendingTests(unittest.TestCase):
 def test_scope_and_historical_feedback(self):
  c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
  c.executescript('''CREATE TABLE mensajes(id INTEGER,alumno_id TEXT,caso_id INTEGER,session_id INTEGER,remitente TEXT,espacio TEXT,canal TEXT,tipo_evento TEXT,mensaje TEXT,t TEXT);
  CREATE TABLE casos(id INTEGER,titulo TEXT);
  CREATE TABLE evaluaciones_docentes(alumno_id TEXT,caso_id INTEGER,session_id INTEGER,estado TEXT,actualizado_en TEXT);''')
  c.executemany('INSERT INTO mensajes VALUES(?,?,?,?,?,?,?,?,?,?)',[
   (1,'a',1,10,'Alumno','General','Canal','chat','¿Qué tengo que entregar?','2026-01-01'),
   (2,'a',2,20,'Docente','Docente','Docente','chat','Respuesta de otra actividad','2026-01-02'),
   (3,'b',1,10,'Alumno','Docente','Canal','chat','Gracias, ¿hasta cuándo?','2026-01-03'),
   (4,'c',1,10,'Alumno','Docente','Canal','chat','Gracias','2026-01-04'),
   (5,'d',1,10,'Alumno','Docente','Canal','chat','¿Qué hago?','2026-01-05'),
   (6,'d',1,10,'Docente','Docente','Canal','chat','Respuesta','2026-01-06'),
   (7,'e',1,10,'Alumno','Alumno ↔ IA','ia','chat','¿Qué hago?','2026-01-07')])
  c.execute("INSERT INTO evaluaciones_docentes VALUES ('a',1,10,'cerrada','2026-01-02')")
  class DB:
   def __enter__(self): return c
   def __exit__(self,*args): pass
  rows={r['alumno_id']:r for r in pending_threads(DB)}
  self.assertEqual(set(rows),{'a','b','c'})
  self.assertEqual(rows['a']['categoria'],'historico')
  self.assertEqual(rows['b']['categoria'],'revisar')
  self.assertEqual(rows['c']['categoria'],'acuse')

if __name__=='__main__': unittest.main()
