from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from public_usage import public_usage_metrics


class PublicUsageMetricsTest(unittest.TestCase):
    def test_counts_only_student_authored_dialogue_and_active_cases(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "usage.db"
            with sqlite3.connect(path) as conn:
                conn.executescript("""
                    CREATE TABLE casos (id INTEGER PRIMARY KEY, activo INTEGER);
                    CREATE TABLE mensajes (
                        alumno_id TEXT, remitente TEXT, tipo_evento TEXT, t TEXT
                    );
                    CREATE TABLE entregas_finales (id INTEGER PRIMARY KEY);
                    CREATE TABLE evaluaciones_docentes (id INTEGER PRIMARY KEY);
                    INSERT INTO entregas_finales VALUES (1), (2);
                    INSERT INTO evaluaciones_docentes VALUES (1);
                    INSERT INTO casos VALUES (1, 1), (2, 0);
                    INSERT INTO mensajes VALUES
                        ('Estudiante@ejemplo.edu', 'Alumno', 'consulta_ia', '2026-09-01T10:00:00'),
                        ('estudiante@ejemplo.edu', 'Alumno', 'chat', '2026-09-02T10:00:00'),
                        ('estudiante@ejemplo.edu', 'IA', 'respuesta_ia', '2026-09-02T10:01:00'),
                        ('estudiante@ejemplo.edu', 'Alumno', 'coevaluacion_enviada', '2026-09-02T10:02:00'),
                        ('', 'Alumno', 'chat', '2026-09-02T10:03:00');
                """)
            # La implementación PostgreSQL utiliza DBConn; aislar explícitamente
            # esa dependencia en la base de prueba, no la base de la aplicación.
            with patch('public_usage.DBConn', lambda: sqlite3.connect(path)):
                self.assertEqual(
                    public_usage_metrics(path, cutoff=date(2026, 9, 20)),
                    {
                        "casos": 1,
                        "estudiantes": 1,
                        "interacciones": 2,
                        "entregas": 2,
                        "evaluaciones": 1,
                        "desde": "01/09/2026",
                        "corte": "20/09/2026",
                    },
                )


if __name__ == "__main__":
    unittest.main()
