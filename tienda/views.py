import json
from pathlib import Path

from django.shortcuts import render


ARCHIVO_PRODUCTOS = Path(__file__).resolve().parent / 'data' / 'productos.json'


def inicio(request):
    with ARCHIVO_PRODUCTOS.open(encoding='utf-8') as archivo:
        productos = json.load(archivo)

    marcas = sorted({producto['marca'] for producto in productos})
    marca_seleccionada = request.GET.get('marca', '').strip()

    if marca_seleccionada:
        productos = [
            producto
            for producto in productos
            if producto['marca'].casefold() == marca_seleccionada.casefold()
        ]

    for producto in productos:
        producto['precio_formateado'] = f"{producto['precio']:,.0f}".replace(',', '.')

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
