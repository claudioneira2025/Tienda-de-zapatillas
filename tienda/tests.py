import json
import shutil
import tempfile
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from . import views

User = get_user_model()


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

    def test_catalogo_ofrece_tallas_del_37_al_45_con_su_stock(self):
        response = self.client.get('/')
        producto = response.context['productos'][0]

        self.assertEqual(
            [talla['numero'] for talla in producto['tallas']],
            [str(numero) for numero in range(37, 46)],
        )
        self.assertEqual(
            producto['stock'],
            sum(talla['stock'] for talla in producto['tallas']),
        )
        self.assertContains(response, 'Elige tu talla')
        self.assertContains(response, 'disponible')
        self.assertContains(response, '(agotada)')


class TiendaConStockTest(TestCase):
    def setUp(self):
        directorio = tempfile.TemporaryDirectory()
        self.addCleanup(directorio.cleanup)

        self.archivo = Path(directorio.name) / 'productos.json'
        shutil.copyfile(views.ARCHIVO_PRODUCTOS, self.archivo)

        parche = patch.object(views, 'ARCHIVO_PRODUCTOS', self.archivo)
        parche.start()
        self.addCleanup(parche.stop)

        productos = views.leer_productos()
        for producto in productos:
            cantidad = 0 if producto['id'] in (2, 6) else 3
            producto['stock_por_talla'] = {
                talla: cantidad for talla in views.TALLAS
            }
        views.guardar_productos(productos)

        self.stock_inicial = {
            producto['id']: dict(producto.get('stock_por_talla', {}))
            for producto in views.leer_productos()
        }

    def producto_de(self, producto_id):
        return next(
            item for item in views.leer_productos() if item['id'] == producto_id
        )

    def stock_de(self, producto_id, talla):
        return self.producto_de(producto_id).get('stock_por_talla', {}).get(talla, 0)

    def stock_total_de(self, producto_id):
        return sum(self.producto_de(producto_id).get('stock_por_talla', {}).values())

    def lineas_de_la_bolsa(self):
        return [
            {clave: valor for clave, valor in item.items() if clave != 'linea_id'}
            for item in self.client.session.get('bolsa', [])
        ]


class CompraTest(TiendaConStockTest):
    def test_el_catalogo_muestra_el_selector_de_talla_y_el_boton_de_agregar(self):
        response = self.client.get('/')

        self.assertContains(response, 'action="/comprar/1/"')
        self.assertContains(response, 'name="talla"', count=8)
        self.assertContains(response, 'Agregar a la bolsa')
        self.assertContains(response, 'type="submit" disabled', count=2)

    def test_agregar_rebaja_solo_la_talla_elegida_y_guarda_en_la_bolsa(self):
        response = self.client.post('/comprar/1/', {'talla': '40'}, follow=True)

        quedan = self.stock_inicial[1]['40'] - 1
        self.assertEqual(self.stock_de(1, '40'), quedan)
        self.assertEqual(self.stock_de(1, '41'), self.stock_inicial[1]['41'])
        self.assertEqual(
            self.stock_total_de(1),
            sum(self.stock_inicial[1].values()) - 1,
        )
        self.assertContains(
            response,
            f'Nike Air Motion talla 40 agregada a tu bolsa. '
            f'Quedan {quedan} par{"es" if quedan != 1 else ""} de la talla 40.',
        )
        self.assertTrue(self.client.session['bolsa'][0]['linea_id'])
        self.assertEqual(
            self.lineas_de_la_bolsa(),
            [
                {
                    'id': 1,
                    'nombre': 'Air Motion',
                    'marca': 'Nike',
                    'precio': 89990,
                    'precio_formateado': '89.990',
                    'imagen': 'tienda/img/air-motion.jpg',
                    'talla': '40',
                    'cantidad': 1,
                }
            ],
        )
        self.assertContains(response, 'bg-danger bolsa-contador">1<')

    def test_agregar_misma_talla_crea_dos_lineas_y_rebaja_solo_esa_talla(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        self.client.post('/comprar/1/', {'talla': '40'})

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'] - 2)
        self.assertEqual(self.stock_de(1, '41'), self.stock_inicial[1]['41'])
        self.assertEqual(len(self.lineas_de_la_bolsa()), 2)
        self.assertEqual(
            [item['cantidad'] for item in self.client.session['bolsa']],
            [1, 1],
        )
        self.assertEqual(
            len({item['linea_id'] for item in self.client.session['bolsa']}),
            2,
        )

    def test_agregar_otra_talla_crea_otro_item_y_rebaja_cada_talla(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        self.client.post('/comprar/1/', {'talla': '41'})

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'] - 1)
        self.assertEqual(self.stock_de(1, '41'), self.stock_inicial[1]['41'] - 1)
        self.assertEqual(
            [item['talla'] for item in self.client.session['bolsa']],
            ['40', '41'],
        )

    def test_talla_agotada_no_rebaja_las_demas_tallas(self):
        productos = views.leer_productos()
        producto = next(item for item in productos if item['id'] == 3)
        producto['stock_por_talla']['40'] = 0
        views.guardar_productos(productos)

        response = self.client.post('/comprar/3/', {'talla': '40'}, follow=True)

        self.assertEqual(self.stock_de(3, '40'), 0)
        self.assertEqual(self.stock_de(3, '39'), self.stock_inicial[3]['39'])
        self.assertNotIn('bolsa', self.client.session)
        self.assertContains(response, 'La talla 40 de Adidas Ultrarun 5 está agotada.')

    def test_agregar_sin_talla_no_rebaja_stock(self):
        response = self.client.post('/comprar/1/', follow=True)

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'])
        self.assertNotIn('bolsa', self.client.session)
        self.assertContains(
            response,
            'Elige una talla antes de agregar la zapatilla a tu bolsa.',
        )

    def test_agregar_talla_invalida_no_rebaja_stock(self):
        response = self.client.post('/comprar/1/', {'talla': '99'}, follow=True)

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'])
        self.assertNotIn('bolsa', self.client.session)
        self.assertContains(
            response,
            'Elige una talla antes de agregar la zapatilla a tu bolsa.',
        )

    def test_agregar_producto_agotado_no_modifica_el_stock(self):
        response = self.client.post('/comprar/2/', {'talla': '40'}, follow=True)

        self.assertEqual(self.stock_de(2, '40'), self.stock_inicial[2]['40'])
        self.assertNotIn('bolsa', self.client.session)
        self.assertContains(response, 'Nike Court Vision está agotada.')

    def test_agregar_producto_inexistente_no_modifica_el_catalogo(self):
        catalogo_original = views.leer_productos()

        response = self.client.post('/comprar/999/', {'talla': '40'}, follow=True)

        self.assertEqual(views.leer_productos(), catalogo_original)
        self.assertContains(response, 'No encontramos esa zapatilla en el catálogo.')

    def test_agregar_conserva_el_filtro_de_marca(self):
        response = self.client.post('/comprar/1/', {'marca': 'Nike', 'talla': '40'})

        self.assertRedirects(
            response,
            '/?marca=Nike#productos',
            fetch_redirect_response=False,
        )

    def test_agregar_solo_acepta_post(self):
        response = self.client.get('/comprar/1/')

        self.assertEqual(response.status_code, 405)


class BolsaTest(TiendaConStockTest):
    def test_pagina_bolsa_vacia(self):
        response = self.client.get('/bolsa/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tu bolsa está vacía.')
        self.assertContains(response, 'Ver zapatillas')
        self.assertNotContains(response, 'Finalizar pedido')

    def test_bolsa_muestra_productos_tallas_y_total(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        self.client.post('/comprar/4/', {'talla': '42'})

        response = self.client.get('/bolsa/')

        self.assertContains(response, 'Nike Air Motion')
        self.assertContains(response, 'Adidas Grand Court')
        self.assertContains(response, 'Talla 40')
        self.assertContains(response, 'Talla 42')
        self.assertContains(response, '$89.990')
        self.assertContains(response, '$69.990')
        self.assertContains(response, 'id="total-bolsa">$0<')
        self.assertContains(response, 'Finalizar pedido')
        self.assertContains(response, 'bg-danger bolsa-contador">2<')

    def test_bolsa_muestra_productos_repetidos_en_lineas_separadas(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        self.client.post('/comprar/1/', {'talla': '40'})

        response = self.client.get('/bolsa/')

        self.assertContains(
            response,
            '<h2 class="h6 fw-bold mb-1">Air Motion</h2>',
            count=2,
        )
        self.assertContains(response, 'Talla 40 · 1 par', count=2)
        self.assertContains(response, '$89.990', count=2)
        self.assertContains(response, 'id="total-bolsa">$0<')
        self.assertContains(response, 'btn btn-outline-danger btn-sm', count=2)
        self.assertContains(response, 'bg-danger bolsa-contador">2<')

    def test_bolsa_muestra_casilleros_sin_tickear_y_total_cero(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        self.client.post('/comprar/4/', {'talla': '42'})

        response = self.client.get('/bolsa/')

        self.assertContains(response, 'type="checkbox"', count=2)
        self.assertContains(response, 'name="seleccionados"', count=3)
        self.assertContains(response, 'data-precio="89990"')
        self.assertContains(response, 'data-precio="69990"')
        self.assertNotContains(response, ' checked')
        self.assertContains(response, '0 productos seleccionados')
        self.assertContains(response, 'id="total-bolsa">$0<')

    def test_bolsa_muestra_el_boton_de_eliminar(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        linea_id = self.client.session['bolsa'][0]['linea_id']

        response = self.client.get('/bolsa/')

        self.assertContains(response, f'formaction="/bolsa/eliminar/{linea_id}/"')
        self.assertContains(response, 'Eliminar')

    def test_eliminar_quita_el_articulo_y_devuelve_el_stock(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        linea_id = self.client.session['bolsa'][0]['linea_id']

        response = self.client.post(f'/bolsa/eliminar/{linea_id}/', follow=True)

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'])
        self.assertNotIn('bolsa', self.client.session)
        self.assertContains(
            response,
            'Nike Air Motion talla 40 eliminada de tu bolsa.',
        )
        self.assertContains(response, 'Tu bolsa está vacía.')
        self.assertNotContains(response, 'bg-danger bolsa-contador')

    def test_eliminar_una_linea_repeticion_devuelve_un_par_y_deja_la_otra(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        self.client.post('/comprar/1/', {'talla': '40'})
        ids = [item['linea_id'] for item in self.client.session['bolsa']]

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'] - 2)

        response = self.client.post(f'/bolsa/eliminar/{ids[0]}/', follow=True)

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'] - 1)
        self.assertEqual(
            [item['linea_id'] for item in self.client.session['bolsa']],
            [ids[1]],
        )
        self.assertContains(response, 'bg-danger bolsa-contador">1<')
        self.assertContains(response, '$89.990')

    def test_eliminar_solo_quita_la_talla_elegida(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        self.client.post('/comprar/1/', {'talla': '41'})
        linea_id = self.client.session['bolsa'][0]['linea_id']

        response = self.client.post(f'/bolsa/eliminar/{linea_id}/', follow=True)

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'])
        self.assertEqual(self.stock_de(1, '41'), self.stock_inicial[1]['41'] - 1)
        self.assertEqual(
            [item['talla'] for item in self.client.session['bolsa']],
            ['41'],
        )
        self.assertContains(response, 'Talla 41')
        self.assertNotContains(response, 'Talla 40')
        self.assertContains(response, 'bg-danger bolsa-contador">1<')

    def test_eliminar_articulo_ausente_no_modifica_la_bolsa_ni_el_stock(self):
        self.client.post('/comprar/1/', {'talla': '40'})

        response = self.client.post('/bolsa/eliminar/no-existe/', follow=True)

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'] - 1)
        self.assertEqual(self.stock_de(1, '41'), self.stock_inicial[1]['41'])
        self.assertEqual(
            [item['talla'] for item in self.client.session['bolsa']],
            ['40'],
        )
        self.assertContains(response, 'Ese artículo ya no está en tu bolsa.')

    def test_eliminar_solo_acepta_post(self):
        response = self.client.get('/bolsa/eliminar/no-existe/')

        self.assertEqual(response.status_code, 405)

    def test_finalizar_pedido_vacia_la_bolsa_pero_no_devuelve_stock(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        ids = [item['linea_id'] for item in self.client.session['bolsa']]

        response = self.client.post(
            '/bolsa/finalizar/',
            {'seleccionados': ids},
            follow=True,
        )

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'] - 1)
        self.assertNotIn('bolsa', self.client.session)
        self.assertContains(
            response,
            '¡Pedido finalizado! Gracias por comprar en Paso Firme.',
        )
        self.assertNotContains(response, 'bg-danger bolsa-contador')

    def test_finalizar_compra_solo_los_productos_seleccionados(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        self.client.post('/comprar/4/', {'talla': '42'})
        ids = [item['linea_id'] for item in self.client.session['bolsa']]

        response = self.client.post(
            '/bolsa/finalizar/',
            {'seleccionados': [ids[1]]},
            follow=True,
        )

        self.assertEqual(self.stock_de(1, '40'), self.stock_inicial[1]['40'] - 1)
        self.assertEqual(self.stock_de(4, '42'), self.stock_inicial[4]['42'] - 1)
        self.assertEqual(
            [item['linea_id'] for item in self.client.session['bolsa']],
            [ids[0]],
        )
        self.assertContains(
            response,
            '¡Pedido finalizado! Gracias por comprar en Paso Firme.',
        )
        self.assertContains(response, 'Quedan 1 producto en tu bolsa.')
        self.assertContains(response, 'bg-danger bolsa-contador">1<')

    def test_finalizar_sin_seleccion_no_compra_nada(self):
        self.client.post('/comprar/1/', {'talla': '40'})
        ids = [item['linea_id'] for item in self.client.session['bolsa']]

        response = self.client.post(
            '/bolsa/finalizar/',
            {'seleccionados': ['']},
            follow=True,
        )

        self.assertEqual(
            [item['linea_id'] for item in self.client.session['bolsa']],
            ids,
        )
        self.assertContains(response, 'Selecciona al menos un producto de la bolsa.')
        self.assertNotContains(
            response,
            '¡Pedido finalizado! Gracias por comprar en Paso Firme.',
        )
        self.assertContains(response, 'bg-danger bolsa-contador">1<')

    def test_finalizar_pedido_con_bolsa_vacia_muestra_aviso(self):
        response = self.client.post('/bolsa/finalizar/', follow=True)

        self.assertContains(response, 'Tu bolsa está vacía.')

    def test_finalizar_pedido_solo_acepta_post(self):
        response = self.client.get('/bolsa/finalizar/')

        self.assertEqual(response.status_code, 405)


class AdministrarTest(TiendaConStockTest):
    def datos_de_stock(self, **cambios):
        datos = {
            f'stock_{producto["id"]}_{talla}': 0
            for producto in views.leer_productos()
            for talla in views.TALLAS
        }
        datos.update(cambios)
        return datos

    def test_acceso_anonimo_redirige_al_login(self):
        response = self.client.get('/administrar/')

        self.assertRedirects(
            response,
            '/administrar/login/?next=/administrar/',
            fetch_redirect_response=False,
        )

    def test_usuario_normal_no_puede_entrar(self):
        usuario = User.objects.create_user(username='normal', password='clave')
        self.client.force_login(usuario)

        response = self.client.get('/administrar/')

        self.assertRedirects(
            response,
            '/administrar/login/?next=/administrar/',
            fetch_redirect_response=False,
        )

    def test_staff_ve_el_formulario_y_el_enlace_en_la_navbar(self):
        administrador = User.objects.create_user(
            username='admin', password='clave', is_staff=True
        )
        self.client.force_login(administrador)

        response = self.client.get('/administrar/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="stock_1_40"')
        self.assertContains(response, 'value="3"')
        self.assertContains(response, 'Guardar stock')
        self.assertContains(response, 'Administrar')

    def test_guardar_actualiza_solo_las_tallas_indicadas(self):
        administrador = User.objects.create_user(
            username='admin', password='clave', is_staff=True
        )
        self.client.force_login(administrador)

        response = self.client.post(
            '/administrar/',
            self.datos_de_stock(**{'stock_1_40': 7, 'stock_5_42': 2}),
            follow=True,
        )

        self.assertEqual(self.stock_de(1, '40'), 7)
        self.assertEqual(self.stock_de(1, '41'), 0)
        self.assertEqual(self.stock_de(5, '42'), 2)
        self.assertContains(response, 'Stock actualizado correctamente.')

    def test_guardar_rechaza_valores_no_numericos(self):
        administrador = User.objects.create_user(
            username='admin', password='clave', is_staff=True
        )
        self.client.force_login(administrador)

        response = self.client.post(
            '/administrar/',
            self.datos_de_stock(**{'stock_1_40': 'abc'}),
            follow=True,
        )

        self.assertEqual(self.stock_de(1, '40'), 3)
        self.assertContains(
            response,
            'Air Motion talla 40: escribe un número entero mayor o igual que 0.',
        )

    def test_guardar_rechaza_valores_negativos(self):
        administrador = User.objects.create_user(
            username='admin', password='clave', is_staff=True
        )
        self.client.force_login(administrador)

        response = self.client.post(
            '/administrar/',
            self.datos_de_stock(**{'stock_1_40': -1}),
            follow=True,
        )

        self.assertEqual(self.stock_de(1, '40'), 3)
        self.assertContains(
            response,
            'Air Motion talla 40: escribe un número entero mayor o igual que 0.',
        )


class AutenticacionTest(TestCase):
    CLAVE = 'ClaveSegura123!'

    def test_pagina_de_login_de_clientes(self):
        response = self.client.get('/login/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Iniciar sesión')
        self.assertContains(response, 'Soy administrador')
        self.assertContains(response, 'Regístrate')

    def test_registro_crea_la_cuenta_y_entra(self):
        response = self.client.post(
            '/registro/',
            {
                'username': 'cliente',
                'password1': self.CLAVE,
                'password2': self.CLAVE,
            },
        )

        self.assertRedirects(response, '/', fetch_redirect_response=False)
        usuario = User.objects.get(username='cliente')
        self.assertEqual(int(self.client.session['_auth_user_id']), usuario.pk)

    def test_login_de_cliente_con_credenciales_correctas(self):
        usuario = User.objects.create_user(username='cliente', password=self.CLAVE)

        response = self.client.post(
            '/login/',
            {'username': 'cliente', 'password': self.CLAVE},
        )

        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertEqual(int(self.client.session['_auth_user_id']), usuario.pk)

    def test_login_de_cliente_rechaza_credenciales_incorrectas(self):
        User.objects.create_user(username='cliente', password=self.CLAVE)

        response = self.client.post(
            '/login/',
            {'username': 'cliente', 'password': 'incorrecta'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_un_next_externo_no_se_usa_como_redireccion(self):
        User.objects.create_user(username='cliente', password=self.CLAVE)

        response = self.client.post(
            '/login/',
            {
                'username': 'cliente',
                'password': self.CLAVE,
                'next': 'https://sitio-malicioso.example',
            },
        )

        self.assertRedirects(response, '/', fetch_redirect_response=False)

    def test_logout_solo_por_post(self):
        usuario = User.objects.create_user(username='cliente', password=self.CLAVE)
        self.client.force_login(usuario)

        self.assertEqual(self.client.get('/logout/').status_code, 405)

        response = self.client.post('/logout/')

        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_admin_rechaza_usuario_normal(self):
        User.objects.create_user(username='cliente', password=self.CLAVE)

        response = self.client.post(
            '/administrar/login/',
            {'username': 'cliente', 'password': self.CLAVE},
            follow=True,
        )

        self.assertContains(response, 'Esa cuenta no tiene acceso de administrador.')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_admin_acepta_staff_y_redirige_al_panel(self):
        usuario = User.objects.create_user(
            username='admin', password=self.CLAVE, is_staff=True
        )

        response = self.client.post(
            '/administrar/login/',
            {'username': 'admin', 'password': self.CLAVE},
        )

        self.assertRedirects(response, '/administrar/', fetch_redirect_response=False)
        self.assertEqual(int(self.client.session['_auth_user_id']), usuario.pk)

    def test_navbar_muestra_acceso_o_nombre_de_usuario(self):
        response = self.client.get('/')

        self.assertContains(response, 'Iniciar sesión')
        self.assertContains(response, 'Registro')

        User.objects.create_user(username='cliente', password=self.CLAVE)
        self.client.force_login(User.objects.get(username='cliente'))
        response = self.client.get('/')

        self.assertContains(response, 'Hola, cliente')
        self.assertContains(response, 'Salir')
        self.assertNotContains(response, 'Iniciar sesión')


class ClimaTest(TestCase):
    def setUp(self):
        cache.clear()

    def respuesta_api(self, temperatura=23.2, codigo=0, zona='America/Santiago'):
        datos = {
            'timezone': zona,
            'current': {
                'time': '2026-11-27T21:45',
                'temperature_2m': temperatura,
                'weather_code': codigo,
            },
        }
        return BytesIO(json.dumps(datos).encode('utf-8'))

    def test_api_devuelve_clima_y_zona_horaria_de_las_coordenadas(self):
        with patch('tienda.clima.urlopen') as urlopen:
            urlopen.return_value = self.respuesta_api(temperatura=18.6, codigo=2)
            response = self.client.get('/clima/api/', {'lat': '-33.45', 'lon': '-70.67'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                'temperatura': 19,
                'descripcion': 'Parcialmente nublado',
                'icono': '⛅',
                'zona_horaria': 'America/Santiago',
                'disponible': True,
                'es_fallback': False,
                'ciudad': '',
            },
        )
        url_llamada = urlopen.call_args.args[0]
        self.assertIn('latitude=-33.4500', url_llamada)
        self.assertIn('longitude=-70.6700', url_llamada)
        self.assertIn('timezone=auto', url_llamada)

    def test_sin_coordenadas_usa_la_ciudad_configurada(self):
        with patch('tienda.clima.urlopen') as urlopen:
            urlopen.return_value = self.respuesta_api()
            response = self.client.get('/clima/api/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['ciudad'], 'Santiago')
        self.assertTrue(response.json()['es_fallback'])
        self.assertTrue(response.json()['disponible'])

    def test_coordenadas_invalidas_devuelven_error(self):
        for parametros in (
            {'lat': 'abc', 'lon': '1'},
            {'lat': '95', 'lon': '0'},
            {'lat': '-33.45'},
        ):
            response = self.client.get('/clima/api/', parametros)
            self.assertEqual(response.status_code, 400)
            self.assertIn('error', response.json())

    def test_fallo_de_la_api_usa_la_ciudad_configurada(self):
        with patch('tienda.clima.urlopen', side_effect=URLError('sin red')) as urlopen:
            response = self.client.get('/clima/api/', {'lat': '10', 'lon': '20'})

        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                'temperatura': None,
                'descripcion': 'Clima no disponible',
                'icono': '—',
                'zona_horaria': 'America/Santiago',
                'disponible': False,
                'es_fallback': True,
                'ciudad': 'Santiago',
            },
        )

    def test_consultas_repetidas_usan_la_memoria_cache(self):
        with patch('tienda.clima.urlopen') as urlopen:
            urlopen.return_value = self.respuesta_api()
            self.client.get('/clima/api/', {'lat': '-33.45', 'lon': '-70.67'})
            self.client.get('/clima/api/', {'lat': '-33.45', 'lon': '-70.67'})

        self.assertEqual(urlopen.call_count, 1)

    def test_endpoint_solo_acepta_get(self):
        self.assertEqual(self.client.post('/clima/api/').status_code, 405)

    def test_la_navbar_incluye_el_widget_de_clima(self):
        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="clima-widget"')
        self.assertContains(response, 'id="clima-reloj"')
        self.assertContains(response, 'navigator.geolocation')
        self.assertContains(response, '/clima/api/')
