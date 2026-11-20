from django.test import TestCase


class CatalogoTest(TestCase):
    def test_inicio_muestra_productos_y_cuenta_stock(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['productos']), 8)
        self.assertEqual(response.context['productos_con_stock'], 6)
        self.assertContains(response, 'Air Motion')
        self.assertContains(response, '$89.990')

    def test_filtro_por_marca_solo_muestra_productos_de_esa_marca(self):
        response = self.client.get('/', {'marca': 'nike'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [producto['nombre'] for producto in response.context['productos']],
            ['Air Motion', 'Court Vision'],
        )
        self.assertEqual(response.context['productos_con_stock'], 1)

    def test_marca_sin_resultados_muestra_estado_vacio(self):
        response = self.client.get('/', {'marca': 'Marca inexistente'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['productos'], [])
        self.assertContains(response, 'No encontramos zapatillas de esa marca.')

    def test_catalogo_muestra_imagenes_reales(self):
        response = self.client.get('/')

        self.assertContains(response, '/static/tienda/img/air-motion.jpg')
        self.assertContains(
            response,
            '/static/tienda/img/new-balance-fresh-foam-arishi.jpg',
        )

    def test_productos_tienen_imagenes_de_la_marca_correcta(self):
        response = self.client.get('/')
        imagenes = {
            producto['nombre']: producto['imagen']
            for producto in response.context['productos']
        }

        self.assertEqual(
            imagenes,
            {
                'Air Motion': 'tienda/img/air-motion.jpg',
                'Court Vision': 'tienda/img/court-vision.jpg',
                'Ultrarun 5': 'tienda/img/adidas-ultrarun-5.jpg',
                'Grand Court': 'tienda/img/adidas-grand-court.jpg',
                'Suede Classic': 'tienda/img/puma-suede-classic.jpg',
                'RS-X Street': 'tienda/img/puma-rs-x-street.jpg',
                '574 Core': 'tienda/img/574-core.jpg',
                'Fresh Foam Arishi': 'tienda/img/new-balance-fresh-foam-arishi.jpg',
            },
        )
