"""Estudiante y actividad con que una cuenta docente abre su panel."""
import json
import unittest

import test_permisos_rutas as base

A, db = base.A, base.db


class InicioPanelTests(base.PermisosRutasTests):
    ALUMNO = "inicial@ejemplo.edu"

    def fijar(self, cuenta, alumno, sid):
        db.set_config(f"inicio_panel:{self.cuentas[cuenta]}", json.dumps({"alumno": alumno, "session_id": sid}))
        self.addCleanup(db.set_config, f"inicio_panel:{self.cuentas[cuenta]}", "")

    def inscribir(self, sid):
        with A.DBConn() as c:
            caso = c.execute("SELECT caso_id FROM sesiones_actividad WHERE id=?", (sid,)).fetchone()["caso_id"]
            c.execute("INSERT INTO estado_alumnos (alumno_id,caso_id,session_id,congelado) VALUES (?,?,?,0)",
                      (self.ALUMNO, caso, sid))
        def quitar():
            with A.DBConn() as c:
                c.execute("DELETE FROM estado_alumnos WHERE alumno_id=?", (self.ALUMNO,))
        self.addCleanup(quitar)

    def panel(self, cliente):
        return cliente.get("/docente").get_data(as_text=True)

    def test_abre_la_actividad_y_el_estudiante_fijados(self):
        db.activar_sesion(self.s1)
        self.inscribir(self.s2)
        self.fijar("admin@x.edu", self.ALUMNO, self.s2)
        admin = self.cliente("admin@x.edu")
        self.assertIn(f'data-inicial="{self.ALUMNO}" data-inicial-sesion="{self.s2}"', self.panel(admin))
        self.assertEqual(admin.get("/api/docente/sesiones").get_json()["activa"]["id"], self.s2)
        self.assertEqual(db.get_sesion_activa_id(), self.s1)
        # Si elige otra actividad, manda su elección y no se preselecciona nadie.
        self.assertEqual(admin.post("/api/docente/actividad_actual", json={"session_id": self.s1}).status_code, 200)
        self.assertNotIn("data-inicial", self.panel(admin))
        # Las demás cuentas no cambian.
        self.assertNotIn("data-inicial", self.panel(self.cliente("a@x.edu")))

    def test_sin_inscripcion_o_sin_permiso_no_preselecciona(self):
        db.activar_sesion(self.s1)
        self.fijar("admin@x.edu", self.ALUMNO, self.s2)
        self.assertNotIn("data-inicial", self.panel(self.cliente("admin@x.edu")))
        self.inscribir(self.s2)
        self.fijar("a@x.edu", self.ALUMNO, self.s2)
        a = self.cliente("a@x.edu")
        self.assertNotIn("data-inicial", self.panel(a))
        self.assertEqual(a.get("/api/docente/sesiones").get_json()["activa"]["id"], self.s1)

    def test_preferencia_ilegible_se_ignora(self):
        db.activar_sesion(self.s1)
        clave = f"inicio_panel:{self.cuentas['admin@x.edu']}"
        self.addCleanup(db.set_config, clave, "")
        for valor in ("no es json", "[1]", '{"session_id": "x"}'):
            db.set_config(clave, valor)
            self.assertEqual(self.cliente("admin@x.edu").get("/docente").status_code, 200, valor)


# Las pruebas heredadas ya corren en su propio módulo.
for nombre in [n for n in dir(base.PermisosRutasTests) if n.startswith("test_")]:
    setattr(InicioPanelTests, nombre, None)


if __name__ == "__main__":
    unittest.main()
