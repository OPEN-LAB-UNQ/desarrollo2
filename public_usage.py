"""Public, aggregate usage figures for the Desarrollo2 presentation."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from db import DBConn

DB_PATH = Path(__file__).resolve().parent / "mensajes_aulas.db"


def public_usage_metrics(db_path=DB_PATH, *, cutoff=None) -> dict:
    """Count recorded activity without returning learner identifiers or message text."""
    with DBConn() as conn:
        cases = conn.execute("SELECT COUNT(*) FROM casos WHERE activo = 1").fetchone()[0]
        learners, interactions, first_day = conn.execute(
            """
            SELECT COUNT(DISTINCT LOWER(TRIM(alumno_id))) AS estudiantes,
                   COUNT(*) AS interacciones,
                   MIN(SUBSTR(t, 1, 10)) AS primera_fecha
            FROM mensajes
            WHERE remitente = 'Alumno'
              AND tipo_evento IN ('consulta_ia', 'chat')
              AND TRIM(COALESCE(alumno_id, '')) <> ''
            """
        ).fetchone()
        deliveries = conn.execute("SELECT COUNT(*) FROM entregas_finales").fetchone()[0]
        evaluations = conn.execute("SELECT COUNT(*) FROM evaluaciones_docentes").fetchone()[0]

    cutoff = cutoff or datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()
    first_date = date.fromisoformat(first_day).strftime("%d/%m/%Y") if first_day else None
    return {
        "casos": int(cases),
        "estudiantes": int(learners),
        "interacciones": int(interactions),
        "entregas": int(deliveries),
        "evaluaciones": int(evaluations),
        "desde": first_date,
        "corte": cutoff.strftime("%d/%m/%Y"),
    }
