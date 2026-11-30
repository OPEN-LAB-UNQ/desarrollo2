"""La evaluación coincide con lo declarado: criterios del caso, IA solo con registro y cierre con todos los puntajes."""
from testing_utils import same_origin_client
import os
import tempfile
import unittest
from unittest.mock import patch

_fd, _SQLITE = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["DESARROLLO2_SQLITE_PATH"] = _SQLITE
os.environ["DESARROLLO2_TESTING"] = "1"
os.environ.pop("DATABASE_URL", None)

import db_backend  # noqa: E402

db_backend.DATABASE_URL = ""

os.environ["ANALISIS_POR_ESTUDIANTE"] = "1"
_ENTORNO = dict(os.environ)
import app as A  # noqa: E402

os.environ.clear()
os.environ.update(_ENTORNO)
import account_auth  # noqa: E402
import db  # noqa: E402
import permisos  # noqa: E402
import privacy  # noqa: E402
from evaluation_contract import criterios_desde_rubrica, validar_payload_evaluacion  # noqa: E402

PUNTOS = ("Diagnóstico, intereses y MAAN: 2 puntos. Flujos y viabilidad financiera: 3. Paquetes y estrategia: 2. "
          "Sensibilidad y decisión revisada: 2. Reflexión crítica y fuentes: 1. Total: 10.")


class RubricaTests(unittest.TestCase):
    def test_rubrica_por_puntos(self):
        c = criterios_desde_rubrica(PUNTOS)
        self.assertEqual([x["peso"] for x in c], [2, 3, 2, 2, 1])
        self.assertEqual(c[0]["nombre"], "Diagnóstico, intereses y MAAN")
        self.assertEqual(c[1]["descripcion"], "3 de 10 puntos")
        self.assertEqual(len(criterios_desde_rubrica("Preparación (intereses, límite y alternativa): 2 puntos. Intercambio: 3. Acuerdo: 5. Total: 10 puntos.")), 3)

    def test_rubrica_por_puntos_no_inventa(self):
        self.assertEqual(criterios_desde_rubrica(PUNTOS.replace("Total: 10", "Total: 12")), [])
        self.assertEqual(criterios_desde_rubrica("Valoración cualitativa: diagnóstico; actores. Sin nota automática."), [])
        self.assertEqual(criterios_desde_rubrica("Total: 35\n- Claridad: se entiende"), [])

    def test_vinetas_sin_dos_puntos(self):
        c = criterios_desde_rubrica("Criterios de supervision docente:\n- Claridad del problema.\n- Publico objetivo.\n- Propuesta de valor.\n- Total: 10")
        self.assertEqual([x["nombre"] for x in c], ["Claridad del problema", "Publico objetivo", "Propuesta de valor"])
        self.assertTrue(all("peso" not in x for x in c))

    def test_las_rubricas_que_ya_se_leian_no_cambian(self):
        mixta = "- Uno: a\n- Dos: b\n- Tres: c\n- Entregar antes del viernes."
        self.assertEqual([c["nombre"] for c in criterios_desde_rubrica(mixta)], ["Uno", "Dos", "Tres"])

    def test_no_se_cierra_con_puntajes_sin_poner(self):
        validar_payload_evaluacion({"estado": "borrador", "sin_puntuar": ["claridad"]})
        for malo in ({"estado": "cerrada", "sin_puntuar": ["claridad"]}, {"sin_puntuar": "claridad"}):
            with self.assertRaises(ValueError):
                validar_payload_evaluacion(malo)


class SinRegistroTests(unittest.TestCase):
    SOLO_IA = [{"from": "IA", "msg": "Hola, ¿empezamos?"}]

    @classmethod
    def setUpClass(cls):
        db_backend.DATABASE_URL, db.DB_PATH = "", _SQLITE
        db.init_db()
        account_auth.ensure_schema(A.DBConn)
        permisos.ensure_schema(A.DBConn)
        privacy.ensure_schema(A.DBConn)
        with A.DBConn() as c:
            account_auth.provision(c, "docente@x.edu", "docente", account_auth.password_hash("x"))
            c.execute("UPDATE auth_accounts SET must_change=0")

    def cliente(self):
        cliente = same_origin_client(A.app)
        with A.app.test_request_context("/"):
            with A.DBConn() as c:
                account_auth._issue(c, dict(c.execute("SELECT * FROM auth_accounts WHERE email=?", ("docente@x.edu",)).fetchone()))
            from flask import session as s
            datos = {"username": s["username"], "rol": s["rol"], "auth_token": s["auth_token"], "privacy_version": privacy.NOTICE_VERSION}
        with cliente.session_transaction() as s:
            s.update(datos)
        return cliente

    def test_una_evaluacion_clasica_ya_cerrada_sigue_igual(self):
        caso = db.guardar_caso(None, "Caso por puntos", "E", "D", "C", "G", "P", PUNTOS)
        sid = db.crear_sesion("Actividad por puntos", caso_id=caso, activar=False)
        with A.DBConn() as c:
            cuenta = int(c.execute("SELECT id FROM auth_accounts WHERE email=?", ("docente@x.edu",)).fetchone()["id"])
            permisos.asignar(c, cuenta, sid, "responsable", "test")
            c.execute("INSERT INTO estado_alumnos (alumno_id, session_id, caso_id) VALUES (?, ?, ?)", ("antigua@x.edu", sid, caso))
        # Guardada cuando la rúbrica no se leía: formulario clásico de siete campos.
        db.guardar_evaluacion_docente("antigua@x.edu", comprension_problema=5, claridad=5, estado="cerrada", caso_id=caso, session_id=sid)
        cliente = self.cliente()
        url = f"/api/docente/evaluacion/antigua@x.edu?session_id={sid}"
        antes = cliente.get(url).get_json()
        self.assertEqual((antes["modo_formulario"], antes["comprension_problema"], antes["nota_10"], antes["sin_puntuar"]), ("clasico", 5, 3, []))
        r = cliente.post(f"/api/docente/evaluacion/antigua@x.edu/reabrir?session_id={sid}", json={})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:200])
        despues = cliente.get(url).get_json()
        self.assertEqual((despues["modo_formulario"], despues["claridad"], despues["nota_10"], despues["estado"]), ("clasico", 5, 3, "borrador"))
        # Un borrador clásico con campos vacíos se recuerda y sigue siendo clásico.
        r = cliente.post(url, json={"comprension_problema": 4, "estado": "borrador", "sin_puntuar": ["claridad"]})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:200])
        borrador = cliente.get(url).get_json()
        self.assertEqual((borrador["modo_formulario"], borrador["sin_puntuar"], borrador["nota_10"]), ("clasico", ["claridad"], None))
        ficha = cliente.get(f"/api/docente/ficha_estado/antigua@x.edu?session_id={sid}").get_json()
        self.assertIsNone(ficha["evaluacion_trabajo"]["nota_10"])
        self.assertEqual(cliente.post(url, json={"estado": "cerrada", "sin_puntuar": ["claridad"]}).status_code, 400)

    def test_solo_cuenta_lo_del_estudiante(self):
        hay = A._hay_trabajo_del_estudiante
        self.assertFalse(hay(self.SOLO_IA))
        self.assertFalse(hay(self.SOLO_IA, {"contenido_entrega": "  "}, [None, ""]))
        self.assertTrue(hay(self.SOLO_IA + [{"from": "Alumno", "msg": "una idea"}]))
        self.assertTrue(hay([], {"contenido_entrega": "mi entrega"}))
        self.assertTrue(hay([], None, ["punto de partida"]))

    def test_la_ia_no_se_ejecuta_sin_registro(self):
        cliente = self.cliente()
        with patch.dict(os.environ, {"ANALISIS_POR_ESTUDIANTE": "1"}), patch.object(A, "exigir_actividad", lambda *a, **k: (1, 1)), patch.object(A, "get_historial", lambda *a, **k: (self.SOLO_IA, [])), \
             patch.object(A, "get_entrega_final", lambda *a, **k: None), patch.object(A, "estado_recorrido_edid", lambda *a: {"mecanismo": "x", "evidencias": {}}), \
             patch.object(A, "completar_ia", side_effect=AssertionError("no se debe llamar a la IA")):
            for ruta in ("sugerir_evaluacion_integral", "sugerir_devolucion", "analizar"):
                r = cliente.get(f"/api/docente/{ruta}/alumno@x.invalid")
                self.assertEqual(r.status_code, 409, (ruta, r.get_data(as_text=True)[:200]))
                self.assertTrue(r.get_json()["sin_registro"])

    def test_el_aviso_de_la_aplicacion_no_es_evidencia(self):
        for texto in ("«Sin entrega final registrada.»: no presentó.", "«(todavía no hay entrega final)»: falta."):
            self.assertEqual(A._texto_evidencia(texto), "")
        self.assertEqual(A._texto_evidencia("No hay entrega todavía."), "No hay entrega todavía.")

    def test_la_devolucion_no_afirma_una_revision(self):
        texto = "Estimado:\n\nHe revisado tu avance en la tarea. Es importante definir el problema. Hemos leído tu texto! Seguí así."
        self.assertEqual(A._sin_revision_afirmada(texto), "Estimado:\n\nEs importante definir el problema. Seguí así.")
        self.assertEqual(A._sin_revision_afirmada("Con lo registrado hasta ahora, falta la entrega."), "Con lo registrado hasta ahora, falta la entrega.")


class SinCalificarTests(unittest.TestCase):
    CRITERIOS = [{"id": "c1", "nombre": "Datos", "descripcion": "usa datos"}]

    def test_la_evidencia_llega_sin_calificar(self):
        crudo = {"criterios": {"c1": {"pasajes": ["«mido la demora» es excelente", "«mido la demora»", "No presenta datos", "«otra cifra» y «una más»"],
                                      "comprobar": "Sería útil ver si lo identificó correctamente.", "a_favor": ["«x»"]}}, "limites": "Muestra parcial."}
        salida = A._normalizar_sugerencia_eval(crudo, self.CRITERIOS)
        self.assertEqual(salida["criterios"]["c1"], {"pasajes": ["«mido la demora»", "«otra cifra»", "«una más»"], "comprobar": ""})
        self.assertEqual(salida["formato"], "pasajes_v2")
        crudo["criterios"]["c1"]["comprobar"] = "¿Cómo lo mediría?"
        self.assertEqual(A._normalizar_sugerencia_eval(crudo, self.CRITERIOS)["criterios"]["c1"]["comprobar"], "¿Cómo lo mediría?")

    def test_cada_pasaje_dice_de_donde_sale(self):
        import verificacion_citas as vc
        data = {"criterios": {"c1": {"pasajes": ["«mido la demora»", "«lo pensé antes»", "«frase ajena»"]}}}
        vc.origenes(data, "Estudiante: lo pensé antes de preguntar", "En la entrega mido la demora.")
        self.assertEqual(data["origenes"], {"mido la demora": "Entrega final", "lo pensé antes": "Diálogo con la IA"})

    def test_la_devolucion_no_elogia(self):
        texto = "Has realizado un buen trabajo al plantear la propuesta. Falta el punto de equilibrio."
        self.assertEqual(A._sin_revision_afirmada(texto), "Falta el punto de equilibrio.")

    def test_el_juicio_no_da_veredictos_ni_reclama_lo_que_no_se_pide(self):
        import juicio_docente
        for texto in ("No des veredictos", "no menciones como faltante ninguna otra", "No saques conclusiones sobre actitud"):
            self.assertIn(texto, juicio_docente.SISTEMA)
        self.assertNotIn("a favor y en contra", juicio_docente.SISTEMA)
        simple = {"recorrido_simple": True, "requiere_fuentes": False, "requiere_declaracion": False, "evidencias": {"produccion_inicial": "idea"}}
        self.assertEqual(A._etapas_para_ia(simple, {}), "Punto de partida: idea\n")
        completo = A._etapas_para_ia({"requiere_fuentes": False, "requiere_declaracion": False, "evidencias": {}}, {})
        self.assertIn("Reflexión metacognitiva: No registrada", completo)
        self.assertNotIn("fuentes", completo)

    def test_se_quitan_valoraciones_y_juicios_sobre_la_actitud(self):
        texto = "Identificaste correctamente el problema. Esto sugiere una falta de involucramiento. El dato está."
        self.assertEqual(A._neutral(texto), "Identificaste el problema. El dato está.")

    def test_frases_vistas_con_la_ia_real(self):
        casos = {
            'Su respuesta fue: «no tengo tiempo», lo que indica que no se involucró en el análisis. No hay entrega.': 'Su respuesta fue: «no tengo tiempo». No hay entrega.',
            'El estudiante evade la tarea al pedir que otro la haga. No se observan datos.': 'No se observan datos.',
            'Aceptás 180 cajas, algo que está bien justificado. Falta la comparación.': 'Aceptás 180 cajas. Falta la comparación.',
            'Cada caja deja 9300, lo cual es un dato positivo. Falta el equilibrio.': 'Cada caja deja 9300. Falta el equilibrio.',
            'La decisión está bien fundamentada.': 'La decisión está fundamentada.',
            'El estudiante muestra una falta de disposición para trabajar. No hay datos.': 'No hay datos.',
            'El dato muestra cuánto falta financiar.': 'El dato muestra cuánto falta financiar.',
        }
        for antes, despues in casos.items():
            self.assertEqual(A._neutral(antes), despues, antes)

    def test_la_devolucion_no_contradice_la_entrega(self):
        crudo = "Con lo registrado hasta ahora, que todavía no incluye la entrega final, planteás la caja. Aún no hay una entrega final. Falta el equilibrio."
        con = A._armar_devolucion(crudo, {"entrega": True, "mensajes": 2})
        self.assertEqual(con, "Esta devolución parte de lo registrado hasta ahora: tus mensajes en el diálogo y tu entrega final.\n\nPlanteás la caja. Falta el equilibrio.")
        inventada = A._armar_devolucion("En el trabajo entregado, no se presentan datos. Mirá en tu entrega la caja.", {"entrega": False, "mensajes": 1})
        self.assertTrue(inventada.endswith("En lo registrado, no se presentan datos. Mirá en lo registrado la caja."), inventada)
        sin = A._armar_devolucion("Planteás la caja.", {"entrega": False, "mensajes": 1})
        self.assertIn("todavía no hay entrega final", sin)
        self.assertEqual(A._sin_ausencia_de_entrega("No hay entrega previa que permita ver el recorrido. La muestra es parcial."), "La muestra es parcial.")
        self.assertEqual(A._sin_ausencia_de_entrega("La entrega final compara dos opciones."), "La entrega final compara dos opciones.")

    def test_las_preguntas_repetidas_o_copiadas_no_se_muestran(self):
        data = {"criterios": {"a": {"comprobar": "¿Qué datos usás?"}, "b": {"comprobar": "¿Qué sostiene eso?"}, "c": {"comprobar": "¿Qué sostiene eso?"},
                              "d": {"comprobar": "¿Cómo llega al equilibrio?"}}}
        A._sin_preguntas_repetidas(data, "¿Qué datos usás?")
        self.assertEqual([v["comprobar"] for v in data["criterios"].values()], ["", "", "", "¿Cómo llega al equilibrio?"])

    def test_si_falta_algo_no_se_propone_el_maximo(self):
        data = {"propuestas": {"a": {"puntaje": 4, "aparece": "Compara opciones.", "falta": "Los datos comparados."},
                               "b": {"puntaje": 4, "aparece": "Calcula claramente el flujo.", "falta": "Nada."}}}
        salida = A._normalizar_puntajes(data, {"a": ["«x»"], "b": ["«y»"]}, 4)
        self.assertEqual((salida["a"]["puntaje"], salida["b"]["puntaje"]), (3, 4))
        self.assertEqual(salida["b"]["motivo"], "Aparece: Calcula el flujo.")

    def test_la_rubrica_del_editor_se_lee_con_sus_pesos(self):
        c = criterios_desde_rubrica("- Diagnóstico (peso 50): qué pasa\n- Flujos - caja (peso 30): cuánto falta\n- Decisión (peso 20): qué elige")
        self.assertEqual([(x["nombre"], x["peso"]) for x in c], [("Diagnóstico", 50), ("Flujos - caja", 30), ("Decisión", 20)])

    def test_los_textos_ya_no_prometen_a_favor_y_en_contra(self):
        for nombre in ("templates/presentacion.html", "templates/docente.html"):
            with open(nombre, encoding="utf-8") as archivo:
                self.assertNotIn("a favor y en contra", archivo.read(), nombre)


if __name__ == "__main__":
    unittest.main()
