"""/resumen: una carilla A4 de la edición para Latinoamérica."""
from testing_utils import same_origin_client
import unittest
from test_privacidad_sitio import A


class ResumenTests(unittest.TestCase):
    def pagina(self, ruta='/resumen'):
        r = same_origin_client(A.app).get(ruta)
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)

    def test_se_publica_en_las_dos_formas_de_la_direccion(self):
        for ruta in ('/resumen', '/resumen/', '/latam/resumen', '/latam/resumen/'):
            self.assertIn('Comprender los aprendizajes para orientar la enseñanza.', self.pagina(ruta))

    def test_dice_que_hace_que_no_hace_y_a_donde_van_los_datos(self):
        h = self.pagina()
        for frase in ('Conserva el juicio evaluativo y la calificación', 'No asigna ni modifica calificaciones',
                      'No certifica autoría ni detecta fraude', 'puede tratarlos fuera de Argentina',
                      'Universidad Santo Tomás, sede Bogotá', 'Este servicio se ofrece hoy en América Latina. Todavía no se ofrece en la Unión Europea, el resto de Europa ni Estados Unidos',
                      '/latam/demo', '/latam/presentacion'):
            self.assertIn(frase, h)

    def test_cuenta_las_funciones_nuevas_sin_prometer_de_mas(self):
        h = self.pagina()
        for frase in ('Hitos del diálogo', 'se suma uno al azar', 'cuenta cómo aprendió', 'lista del curso',
                      'sin calificar', 'Puede equivocarse, también al citar', 'Todavía sin uso con un curso',
                      'texto pegado u otra IA'):
            self.assertIn(frase, h)

    def test_esta_preparada_para_una_carilla(self):
        h = self.pagina()
        self.assertIn('@page { size:A4; margin:0; }', h)
        self.assertIn('window.print()', h)

    def test_vocabulario_acordado(self):
        h = self.pagina().lower()
        for palabra in ('plataforma', 'score', 'verificar el aprendizaje'):
            self.assertNotIn(palabra, h)


if __name__ == '__main__':
    unittest.main()
