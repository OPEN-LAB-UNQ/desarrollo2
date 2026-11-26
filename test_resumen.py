"""The retired summary redirects; it cannot reappear behind a different proxy."""
import unittest
from test_privacidad_sitio import A
class ResumenTests(unittest.TestCase):
    def test_redireccion_permanente_a_presentacion_vigente(self):
        for path in ('/resumen','/resumen/'):
            r=A.app.test_client().get(path)
            self.assertEqual(r.status_code,308)
            self.assertEqual(r.headers['Location'],'/latam/presentacion')
            self.assertNotIn('La aplicación ya tiene recorrido',r.get_data(as_text=True))
