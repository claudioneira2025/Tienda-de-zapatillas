# Paso Firme

Sitio de muestra para una tienda de zapatillas, creado con Django. Muestra una landing en español con Inicio, Productos y Contacto. El catálogo vive en un archivo JSON, sin necesidad de cargar productos en la base de datos.

## Requisitos

- Windows 10 u 11
- Python compatible con Django 6.1
- PowerShell

Comprueba Python desde PowerShell:

```powershell
py --version
```

## Crear el proyecto desde cero

Abre PowerShell en la carpeta donde quieras crear el sitio y ejecuta:

```powershell
mkdir PasoFirme
cd PasoFirme
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install "Django>=6.1,<6.2"
django-admin startproject config .
python manage.py startapp tienda
```

Si PowerShell bloquea la activación del entorno, habilítala solo para la ventana actual:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
.\venv\Scripts\Activate.ps1
```

Después, copia los archivos de este proyecto a la estructura indicada abajo y ejecuta `pip install -r requirements.txt`.

## Ejecutar este proyecto

Desde la carpeta que contiene `manage.py`, activa el entorno e instala las dependencias:

```powershell
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Abre <http://127.0.0.1:8000/> en el navegador. Para salir del servidor usa `Ctrl+C`; para salir del entorno virtual ejecuta `deactivate`.

## Estructura

```text
PasoFirme/
├── config/
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── tienda/
│   ├── data/
│   │   └── productos.json
│   ├── templates/
│   │   └── tienda/
│   │       └── base.html
│   ├── static/
│   │   └── tienda/
│   │       └── img/
│   │           ├── ATTRIBUTION.md
│   │           └── fotos del catálogo
│   ├── __init__.py
│   ├── apps.py
│   ├── tests.py
│   ├── urls.py
│   └── views.py
├── manage.py
├── README.md
└── requirements.txt
```

`venv/` y `db.sqlite3` se crean localmente y están excluidos por `.gitignore`.

## Catálogo y filtro

Los ocho productos están definidos en `tienda/data/productos.json`, cada uno con `id`, `nombre`, `marca`, `precio`, `stock` e imagen. La vista abre ese archivo, obtiene las marcas para el selector y cuenta con un ciclo `for` y una condición `if` cuántos productos del resultado tienen stock mayor que cero.

El filtro no distingue mayúsculas de minúsculas:

- Todas las zapatillas: <http://127.0.0.1:8000/>
- Solo una marca: <http://127.0.0.1:8000/?marca=Nike>
- También acepta otra capitalización: <http://127.0.0.1:8000/?marca=nike>

La cantidad mostrada corresponde a los productos con stock dentro del resultado filtrado. El precio está expresado en la moneda de ejemplo del catálogo; puedes editar nombres, marcas, precios y existencias directamente en el JSON.

## Pruebas

Ejecuta las pruebas de la vista, el filtro y el estado vacío con:

```powershell
python manage.py test tienda
```

## Configuración para producción

En desarrollo local, el sitio usa una clave de uso exclusivo local. En producción, configura `DJANGO_SECRET_KEY` con un valor privado, `DJANGO_DEBUG=false` y `DJANGO_ALLOWED_HOSTS` con los dominios permitidos, además de un servidor web adecuado. No publiques la clave secreta. El correo del botón de contacto (`contacto@pasofirme.example`) es un valor de ejemplo que debes reemplazar.
