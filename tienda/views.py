import json
import os
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import login, logout
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from .clima import coordenadas_validas, obtener_clima
from .forms import LoginForm, RegistroForm


ARCHIVO_PRODUCTOS = Path(__file__).resolve().parent / 'data' / 'productos.json'
TALLAS = [str(numero) for numero in range(37, 46)]
TALLAS_VALIDAS = set(TALLAS)
_bloqueo_stock = threading.Lock()


def leer_productos():
    with ARCHIVO_PRODUCTOS.open(encoding='utf-8') as archivo:
        return json.load(archivo)


def guardar_productos(productos):
    """Escribe el catálogo en un archivo temporal y lo reemplaza de una vez."""
    with tempfile.NamedTemporaryFile(
        mode='w',
        encoding='utf-8',
        dir=ARCHIVO_PRODUCTOS.parent,
        delete=False,
    ) as temporal:
        json.dump(productos, temporal, ensure_ascii=False, indent=2)
        temporal.write('\n')
        ruta_temporal = temporal.name

    os.replace(ruta_temporal, ARCHIVO_PRODUCTOS)


def formatear_precio(valor):
    return f'{valor:,.0f}'.replace(',', '.')


def preparar_producto(producto):
    """Completa los datos calculados a partir del stock por talla."""
    producto['precio_formateado'] = formatear_precio(producto['precio'])
    stock_por_talla = producto.get('stock_por_talla', {})
    producto['stock'] = sum(stock_por_talla.values())
    producto['tallas'] = [
        {
            'numero': talla,
            'stock': stock_por_talla.get(talla, 0),
            'disponible': stock_por_talla.get(talla, 0) > 0,
        }
        for talla in TALLAS
    ]
    return producto


def url_inicio(marca=''):
    url = reverse('tienda:inicio')
    if marca:
        url = f'{url}?{urlencode({"marca": marca})}'
    return f'{url}#productos'


def destino_seguro(request, por_defecto):
    candidato = request.POST.get('next') or request.GET.get('next', '')
    if candidato and url_has_allowed_host_and_scheme(
        candidato,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidato
    return por_defecto


def pagina_acceso(request, formulario, titulo, descripcion, boton, **opciones):
    return render(
        request,
        'tienda/autenticacion.html',
        {
            'formulario': formulario,
            'titulo': titulo,
            'descripcion': descripcion,
            'boton': boton,
            'next': destino_seguro(request, ''),
            **opciones,
        },
    )


def login_usuario(request):
    if request.user.is_authenticated:
        return redirect('tienda:inicio')

    if request.method == 'POST':
        formulario = LoginForm(request, data=request.POST)
        if formulario.is_valid():
            usuario = formulario.get_user()
            login(request, usuario)
            messages.success(request, f'¡Hola, {usuario.username}!')
            return redirect(destino_seguro(request, reverse('tienda:inicio')))
    else:
        formulario = LoginForm(request)

    return pagina_acceso(
        request,
        formulario,
        'Iniciar sesión',
        'Entra con tu cuenta para comprar más rápido.',
        'Entrar',
        mostrar_registro=True,
        mostrar_admin_login=True,
    )


def registro(request):
    if request.user.is_authenticated:
        return redirect('tienda:inicio')

    if request.method == 'POST':
        formulario = RegistroForm(request.POST)
        if formulario.is_valid():
            usuario = formulario.save()
            login(request, usuario)
            messages.success(request, f'¡Cuenta creada! Bienvenida, {usuario.username}.')
            return redirect('tienda:inicio')
    else:
        formulario = RegistroForm()

    return pagina_acceso(
        request,
        formulario,
        'Crear cuenta',
        'Regístrate para guardar tus datos y comprar más rápido.',
        'Crear cuenta',
        mostrar_login=True,
    )


@require_POST
def logout_usuario(request):
    logout(request)
    messages.info(request, 'Sesión cerrada.')
    return redirect('tienda:inicio')


def administrar_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect(destino_seguro(request, reverse('tienda:administrar')))

    if request.method == 'POST':
        formulario = LoginForm(request, data=request.POST)
        if formulario.is_valid():
            usuario = formulario.get_user()
            if not usuario.is_staff:
                messages.error(
                    request,
                    'Esa cuenta no tiene acceso de administrador.',
                )
            else:
                login(request, usuario)
                messages.success(request, f'Bienvenido, {usuario.username}.')
                return redirect(destino_seguro(request, reverse('tienda:administrar')))
    else:
        formulario = LoginForm(request)

    return pagina_acceso(
        request,
        formulario,
        'Acceso de administrador',
        'Introduce las credenciales de una cuenta con permisos de administrador.',
        'Entrar al panel',
        solo_staff=True,
        mostrar_login=True,
    )


def agregar_a_bolsa(session, producto, talla):
    """Agrega cada par como una línea propia, aunque se repita producto y talla."""
    bolsa = session.get('bolsa', [])
    bolsa.append(
        {
            'linea_id': uuid4().hex,
            'id': producto['id'],
            'nombre': producto['nombre'],
            'marca': producto['marca'],
            'precio': producto['precio'],
            'precio_formateado': formatear_precio(producto['precio']),
            'imagen': producto['imagen'],
            'talla': talla,
            'cantidad': 1,
        }
    )
    session['bolsa'] = bolsa


@require_GET
def clima_api(request):
    """Devuelve en JSON el clima y la zona horaria para el widget de la navbar."""
    latitud_cruda = request.GET.get('lat')
    longitud_cruda = request.GET.get('lon')

    if (latitud_cruda is None) != (longitud_cruda is None):
        return JsonResponse({'error': 'Coordenadas incompletas.'}, status=400)

    latitud = longitud = None
    if latitud_cruda is not None:
        try:
            latitud = float(latitud_cruda)
            longitud = float(longitud_cruda)
        except ValueError:
            return JsonResponse({'error': 'Coordenadas no válidas.'}, status=400)
        if not coordenadas_validas(latitud, longitud):
            return JsonResponse({'error': 'Coordenadas no válidas.'}, status=400)

    return JsonResponse(obtener_clima(latitud, longitud))


def inicio(request):
    productos = leer_productos()

    marcas = sorted({producto['marca'] for producto in productos})
    marca_seleccionada = request.GET.get('marca', '').strip()

    if marca_seleccionada:
        productos = [
            producto
            for producto in productos
            if producto['marca'].casefold() == marca_seleccionada.casefold()
        ]

    for producto in productos:
        preparar_producto(producto)

    productos_con_stock = 0
    for producto in productos:
        if producto['stock'] > 0:
            productos_con_stock += 1

    return render(
        request,
        'tienda/base.html',
        {
            'productos': productos,
            'marcas': marcas,
            'marca_seleccionada': marca_seleccionada,
            'productos_con_stock': productos_con_stock,
        },
    )


@require_POST
def comprar(request, producto_id):
    marca = request.POST.get('marca', '').strip()
    talla = request.POST.get('talla', '').strip()

    if talla not in TALLAS_VALIDAS:
        messages.error(request, 'Elige una talla antes de agregar la zapatilla a tu bolsa.')
        return redirect(url_inicio(marca))

    with _bloqueo_stock:
        productos = leer_productos()
        producto = next(
            (item for item in productos if item['id'] == producto_id),
            None,
        )

        if producto is None:
            messages.error(request, 'No encontramos esa zapatilla en el catálogo.')
            return redirect(url_inicio(marca))

        stock_por_talla = producto.setdefault('stock_por_talla', {})
        stock_talla = stock_por_talla.get(talla, 0)
        if stock_talla <= 0:
            if sum(stock_por_talla.values()) <= 0:
                detalle = f'{producto["marca"]} {producto["nombre"]} está agotada.'
            else:
                detalle = (
                    f'La talla {talla} de {producto["marca"]} '
                    f'{producto["nombre"]} está agotada.'
                )
            messages.error(request, detalle)
            return redirect(url_inicio(marca))

        stock_por_talla[talla] = stock_talla - 1
        guardar_productos(productos)
        agregar_a_bolsa(request.session, producto, talla)
        stock_restante = stock_talla - 1

    mensaje = (
        f'{producto["marca"]} {producto["nombre"]} talla {talla} agregada a tu bolsa. '
        f'Quedan {stock_restante} par'
        f'{"es" if stock_restante != 1 else ""} de la talla {talla}.'
    )
    messages.success(request, mensaje)
    return redirect(url_inicio(marca))


def ver_bolsa(request):
    # Bolsas creadas antes de usar líneas individuales siguen siendo eliminables.
    bolsa = request.session.get('bolsa', [])
    if any('linea_id' not in articulo for articulo in bolsa):
        for articulo in bolsa:
            articulo.setdefault('linea_id', uuid4().hex)
        request.session['bolsa'] = bolsa
    return render(request, 'tienda/bolsa.html')


@require_POST
def eliminar_de_bolsa(request, linea_id):
    bolsa = request.session.get('bolsa', [])
    item = next(
        (
            articulo
            for articulo in bolsa
            if articulo.get('linea_id') == linea_id
        ),
        None,
    )

    if item is None:
        messages.error(request, 'Ese artículo ya no está en tu bolsa.')
        return redirect('tienda:bolsa')

    talla = item['talla']
    bolsa = [
        articulo
        for articulo in bolsa
        if articulo.get('linea_id') != linea_id
    ]
    if bolsa:
        request.session['bolsa'] = bolsa
    else:
        request.session.pop('bolsa', None)

    # El stock se descontó al agregar el artículo, así que se devuelve.
    with _bloqueo_stock:
        productos = leer_productos()
        producto = next(
            (producto for producto in productos if producto['id'] == item['id']),
            None,
        )
        if producto is not None:
            stock_por_talla = producto.setdefault('stock_por_talla', {})
            stock_por_talla[talla] = (
                stock_por_talla.get(talla, 0) + item['cantidad']
            )
            guardar_productos(productos)

    messages.success(
        request,
        f'{item["marca"]} {item["nombre"]} talla {talla} eliminada de tu bolsa.',
    )
    return redirect('tienda:bolsa')


@require_POST
def finalizar_pedido(request):
    bolsa = request.session.get('bolsa', [])
    if not bolsa:
        messages.info(request, 'Tu bolsa está vacía.')
        return redirect('tienda:inicio')

    seleccionados = {
        linea_id
        for linea_id in request.POST.getlist('seleccionados')
        if linea_id
    }
    comprados = [
        articulo
        for articulo in bolsa
        if articulo.get('linea_id') in seleccionados
    ]
    if not comprados:
        messages.info(request, 'Selecciona al menos un producto de la bolsa.')
        return redirect('tienda:bolsa')

    restantes = [
        articulo
        for articulo in bolsa
        if articulo.get('linea_id') not in seleccionados
    ]
    if restantes:
        request.session['bolsa'] = restantes
    else:
        request.session.pop('bolsa', None)

    messages.success(request, '¡Pedido finalizado! Gracias por comprar en Paso Firme.')
    if restantes:
        messages.info(
            request,
            f'Quedan {len(restantes)} producto'
            f'{"s" if len(restantes) != 1 else ""} en tu bolsa.',
        )

    return redirect('tienda:inicio')


@staff_member_required(login_url='tienda:administrar_login')
def administrar(request):
    errores = []

    if request.method == 'POST':
        with _bloqueo_stock:
            productos = leer_productos()

            for producto in productos:
                for talla in TALLAS:
                    campo = f'stock_{producto["id"]}_{talla}'
                    valor = request.POST.get(campo, '').strip()
                    try:
                        cantidad = int(valor)
                    except ValueError:
                        cantidad = -1

                    if cantidad < 0:
                        errores.append(
                            f'{producto["nombre"]} talla {talla}: '
                            'escribe un número entero mayor o igual que 0.'
                        )
                        continue

                    producto.setdefault('stock_por_talla', {})[talla] = cantidad

            if not errores:
                guardar_productos(productos)
                messages.success(request, 'Stock actualizado correctamente.')
                return redirect('tienda:administrar')

    else:
        productos = leer_productos()

    for error in errores:
        messages.error(request, error)

    for producto in productos:
        preparar_producto(producto)

    return render(
        request,
        'tienda/administrar.html',
        {
            'productos': productos,
            'tallas': TALLAS,
        },
    )
