"""Consulta del clima y de la zona horaria mediante Open-Meteo."""

import json
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings
from django.core.cache import cache

URL_CLIMA = 'https://api.open-meteo.com/v1/forecast'
TIEMPO_ESPERA_SEGUNDOS = 4
CACHE_SEGUNDOS = 600

DESCRIPCIONES_CLIMA = (
    ((0,), 'Despejado', '☀️'),
    ((1,), 'Principalmente despejado', '🌤️'),
    ((2,), 'Parcialmente nublado', '⛅'),
    ((3,), 'Nublado', '☁️'),
    ((45, 48), 'Niebla', '🌫️'),
    ((51, 53, 55, 56, 57), 'Llovizna', '🌦️'),
    ((61, 63, 65, 66, 67, 80, 81, 82), 'Lluvia', '🌧️'),
    ((71, 73, 75, 77, 85, 86), 'Nieve', '❄️'),
    ((95, 96, 99), 'Tormenta', '⛈️'),
)


def coordenadas_validas(latitud, longitud):
    return (
        latitud is not None
        and longitud is not None
        and -90 <= latitud <= 90
        and -180 <= longitud <= 180
    )


def descripcion_clima(codigo):
    """Traduce los códigos WMO de Open-Meteo a texto y emoji en español."""
    for codigos, descripcion, icono in DESCRIPCIONES_CLIMA:
        if codigo in codigos:
            return descripcion, icono
    return 'Clima desconocido', '🌡️'


def consultar_api(latitud, longitud):
    consulta = urlencode(
        {
            'latitude': f'{latitud:.4f}',
            'longitude': f'{longitud:.4f}',
            'current': 'temperature_2m,weather_code',
            'timezone': 'auto',
        }
    )
    with urlopen(
        f'{URL_CLIMA}?{consulta}', timeout=TIEMPO_ESPERA_SEGUNDOS
    ) as respuesta:
        datos = json.load(respuesta)

    actual = datos['current']
    descripcion, icono = descripcion_clima(actual['weather_code'])
    return {
        'temperatura': round(float(actual['temperature_2m'])),
        'descripcion': descripcion,
        'icono': icono,
        'zona_horaria': datos['timezone'],
        'disponible': True,
        'es_fallback': False,
    }


def obtener_clima(latitud=None, longitud=None):
    """Devuelve el clima actual; si falla, usa la ubicación configurada."""
    usar_configuracion = not coordenadas_validas(latitud, longitud)
    if usar_configuracion:
        latitud = settings.CLIMA_LATITUD
        longitud = settings.CLIMA_LONGITUD

    tipo = 'config' if usar_configuracion else 'geo'
    clave = f'clima:{tipo}:{latitud:.2f}:{longitud:.2f}'
    datos = cache.get(clave)
    if datos is not None:
        return datos

    try:
        datos = consultar_api(latitud, longitud)
    except (OSError, ValueError, KeyError, TypeError):
        datos = None

    if datos is None and not usar_configuracion:
        try:
            datos = consultar_api(settings.CLIMA_LATITUD, settings.CLIMA_LONGITUD)
        except (OSError, ValueError, KeyError, TypeError):
            datos = None

    if datos is None:
        datos = {
            'temperatura': None,
            'descripcion': 'Clima no disponible',
            'icono': '—',
            'zona_horaria': settings.CLIMA_ZONA_HORARIA,
            'disponible': False,
            'es_fallback': True,
        }

    if usar_configuracion or datos['es_fallback']:
        datos['ciudad'] = settings.CLIMA_CIUDAD
    else:
        datos['ciudad'] = ''
    datos['es_fallback'] = usar_configuracion or datos['es_fallback']
    cache.set(
        clave,
        datos,
        CACHE_SEGUNDOS if datos['disponible'] else 60,
    )
    return datos
