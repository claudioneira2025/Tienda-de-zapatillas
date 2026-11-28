from django.conf import settings

from .views import formatear_precio


def bolsa_contexto(request):
    """Expone el resumen de la bolsa en todas las plantillas."""
    productos = []
    total = 0
    cantidad = 0

    for item in request.session.get('bolsa', []):
        producto = dict(item)
        producto['subtotal_formateado'] = formatear_precio(
            producto['precio'] * producto['cantidad']
        )
        productos.append(producto)
        total += producto['precio'] * producto['cantidad']
        cantidad += producto['cantidad']

    return {
        'bolsa': {
            'productos': productos,
            'cantidad': cantidad,
            'total_formateado': formatear_precio(total),
        },
    }


def clima_contexto(request):
    """Expone la zona horaria de respaldo para el reloj de la navbar."""
    return {'clima_zona_horaria': settings.CLIMA_ZONA_HORARIA}
