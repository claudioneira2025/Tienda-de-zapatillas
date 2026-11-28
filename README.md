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
│   │       ├── administrar.html
│   │       ├── autenticacion.html
│   │       ├── base.html
│   │       └── bolsa.html
│   ├── static/
│   │   └── tienda/
│   │       └── img/
│   │           ├── ATTRIBUTION.md
│   │           └── fotos del catálogo
│   ├── __init__.py
│   ├── apps.py
│   ├── clima.py
│   ├── context_processors.py
│   ├── forms.py
│   ├── tests.py
│   ├── urls.py
│   └── views.py
├── manage.py
├── README.md
└── requirements.txt
```

`venv/` y `db.sqlite3` se crean localmente y están excluidos por `.gitignore`.

## Catálogo y filtro

Los ocho productos están definidos en `tienda/data/productos.json`, cada uno con `id`, `nombre`, `marca`, `precio`, `stock_por_talla` e imagen. `stock_por_talla` es un objeto con una clave por talla (del 37 al 45) y su cantidad disponible. La vista abre ese archivo, obtiene las marcas para el selector y cuenta con un ciclo `for` y una condición `if` cuántos productos del resultado tienen alguna talla con stock.

El filtro no distingue mayúsculas de minúsculas:

- Todas las zapatillas: <http://127.0.0.1:8000/>
- Solo una marca: <http://127.0.0.1:8000/?marca=Nike>
- También acepta otra capitalización: <http://127.0.0.1:8000/?marca=nike>

La cantidad mostrada corresponde a los productos con alguna talla disponible dentro del resultado filtrado. El total que aparece en cada tarjeta se calcula sumando todas las tallas. El precio está expresado en la moneda de ejemplo del catálogo; puedes editar nombres, marcas, precios y las existencias de cada talla directamente en el JSON.

## Pruebas

Ejecuta todas las pruebas del proyecto con:

```powershell
python manage.py test tienda
```

## Clima y zona horaria en la navbar

La barra de navegación muestra un widget con el icono, la temperatura, el estado del tiempo y la hora local. Al cargar cualquier página, el navegador solicita la geolocalización del visitante (`navigator.geolocation`) y llama a `/clima/api/?lat=<latitud>&lon=<longitud>`. Esa vista valida las coordenadas y, desde `tienda/clima.py`, consulta la API gratuita de Open-Meteo (`current=temperature_2m,weather_code&timezone=auto`), que también devuelve la zona horaria IANA del lugar. El reloj se calcula en el navegador con `Intl.DateTimeFormat` usando esa zona, y se actualiza cada 30 segundos.

Si el visitante rechaza el permiso, no hay geolocalización o falla la consulta, se usa la ubicación de respaldo configurada y se etiqueta el resultado con el nombre de la ciudad. Las respuestas se guardan 10 minutos en la caché de Django (60 segundos si hubo error) para no repetir llamadas innecesarias.

La ciudad por defecto se puede cambiar con variables de entorno antes de arrancar el servidor:

```powershell
$env:CLIMA_LATITUD = '-33.45'
$env:CLIMA_LONGITUD = '-70.67'
$env:CLIMA_CIUDAD = 'Santiago'
$env:CLIMA_ZONA_HORARIA = 'America/Santiago'
```

La geolocalización solo funciona en `localhost` o HTTPS, que son los contextos seguros exigidos por los navegadores. En HTTP normal se mostrará directamente el clima de la ciudad configurada.

## Configuración para producción

En desarrollo local, el sitio usa una clave de uso exclusivo local. En producción, configura `DJANGO_SECRET_KEY` con un valor privado, `DJANGO_DEBUG=false` y `DJANGO_ALLOWED_HOSTS` con los dominios permitidos, además de un servidor web adecuado. No publiques la clave secreta. El correo del botón de contacto (`contacto@pasofirme.example`) es un valor de ejemplo que debes reemplazar.

.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001

## Tallas, bolsa y compra

Cada tarjeta tiene un selector de talla (del 37 al 45) que muestra cuántas unidades quedan y desactiva las tallas agotadas. El botón **Agregar a la bolsa** envía un `POST` a `/comprar/<id>/` con la talla elegida. La vista comprueba que el producto exista, que la talla sea válida y que esa talla concreta tenga stock; si es así, resta una unidad solo de `stock_por_talla[talla]` en `tienda/data/productos.json` y guarda el artículo en la bolsa de la sesión (`id`, talla, precio y cantidad). Cada clic crea una línea independiente con su propio identificador e `id`, así que agregar dos veces la misma zapatilla y talla muestra dos pares separados, cada uno con su precio y su botón **Eliminar**, y el total suma ambos. Si la talla elegida está agotada pero quedan otras, se muestra un error específico; si no queda ninguna talla, el botón aparece desactivado como **Agotado**.

La navbar muestra el icono 🛍️ con el número de artículos y enlaza a `/bolsa/`, donde se ven las tallas, el precio de cada par y el total. Cada línea tiene un casillero pequeño (sin tickear al inicio) y un botón **Eliminar** (`POST /bolsa/eliminar/<linea_id>/`) que quita solo ese par de la bolsa y devuelve una unidad al catálogo; las demás líneas, tallas y artículos no se tocan. Al tickear casilleros, un script en la misma plantilla recalcula el total sumando solo los productos elegidos. **Finalizar pedido** (`POST /bolsa/finalizar/`) compra únicamente los pares tickeados (envía sus `linea_id` en `seleccionados`) y deja los demás en la bolsa; si no hay ninguno seleccionado, muestra un aviso. El stock ya se descontó al agregar cada artículo, así que al finalizar no se devuelve ni se vuelve a restar.

El archivo se reescribe por completo usando un archivo temporal y un bloqueo en memoria para que dos compras simultáneas dentro del mismo proceso no se pisen. Si vas a servir la app con varios procesos o servidores, convendría mover el stock a una tabla con una fila por producto y talla y usar una actualización atómica (`F('stock')`).

Los totales anteriores del catálogo se migraron a `stock_por_talla` repartiéndolos de forma uniforme entre las nueve tallas; ajusta las cantidades desde la pantalla de administración o editando el JSON.

Ejecuta las pruebas del catálogo, las tallas, la bolsa, la compra, la administración y los accesos con:

```powershell
python manage.py test tienda
```

## Accesos: clientes y administrador

Hay dos formularios de entrada distintos, con la misma plantilla pero permisos diferentes:

- **Clientes:** `/registro/` crea la cuenta y entra automáticamente; `/login/` permite volver a entrar. Si no hay sesión, la navbar muestra **Iniciar sesión** y **Registro**; si la hay, muestra `Hola, <usuario>` y **Salir** (`POST /logout/`).
- **Administrador:** `/administrar/login/` es una página propia con el estilo de la tienda. Solo acepta cuentas con `is_staff`: si intenta entrar un usuario normal, se muestra un error y no se inicia sesión. Tras entrar se vuelve a `/administrar/` (o al destino indicado en `next`). Si se intenta abrir `/administrar/` sin sesión de staff, se redirige a este login.

Los enlaces `next` solo aceptan rutas del propio sitio; se ignoran las URLs externas.

Crea la cuenta de administrador con:

```powershell
python manage.py createsuperuser
```

## Pantalla de administración

La ruta `/administrar/` muestra una tabla con una columna por talla y un campo numérico por zapatilla. Al guardar se validan los valores: deben ser enteros mayores o iguales que cero. La vista usa el mismo bloqueo que las compras para no mezclar escrituras, y el total de cada zapatilla se recalcula solo. Si quieres saltarte la pantalla, el panel clásico de Django sigue disponible en `/admin/`.


