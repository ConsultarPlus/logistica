# Módulo de Logística (Django + PostgreSQL)

ABM de **clientes, choferes, camiones y remitos**, y armado de **hojas de ruta**
(chofer + camión + fecha + uno o varios clientes con su remito).

## 1. Crear la base en pgAdmin

1. Abrí pgAdmin → conectate a tu servidor.
2. Clic derecho en *Databases* → *Create* → *Database...*
3. Nombre: `Logistica` (con mayúscula) → *Save*.
4. El usuario de la conexión (por defecto `logistica`) tiene que existir y tener permisos sobre esa base.

## 2. Abrir el proyecto en PyCharm

1. *File → Open* → elegí la carpeta `logistica`.
2. *Settings → Project → Python Interpreter → Add Interpreter → Virtualenv* (nuevo `.venv`).
3. En la terminal de PyCharm:

```bash
pip install -r requirements.txt
```

## 3. Configurar la conexión

`config/settings.py` lee estas variables de entorno (la lista completa está en `.env.example`):

| Variable            | Por defecto  |
|---------------------|--------------|
| `DJANGO_SECRET_KEY` | obligatoria  |
| `DJANGO_DEBUG`      | `False` (en desarrollo, `True`) |
| `DB_NAME`           | `Logistica`  |
| `DB_USER`           | `logistica`  |
| `DB_PASSWORD`       | vacía        |
| `DB_HOST`           | `localhost`  |
| `DB_PORT`           | `5432`       |

Cargalas en PyCharm:
*Run → Edit Configurations → (tu config de Django/manage.py) → Environment variables*,
por ejemplo `DJANGO_SECRET_KEY=clave-local;DJANGO_DEBUG=True;DB_PASSWORD=miClave`.
No guardes claves en el código ni en Git.

## 4. Crear las tablas y el usuario

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Entrá a <http://127.0.0.1:8000/> con el usuario creado.
El admin de Django también queda disponible en <http://127.0.0.1:8000/admin/>.

En pgAdmin vas a ver las tablas: `clientes`, `choferes`, `camiones`, `remitos`,
`hojas_ruta` y `hojas_ruta_detalle`.

## 5. Tests

Corren en SQLite en memoria, sin PostgreSQL:

```bash
DJANGO_SECRET_KEY=clave-local python manage.py test --settings=config.settings_test --noinput
```

`python manage.py test` (sin `--settings`) los corre contra PostgreSQL con las migraciones reales.

## 6. Docker y CPlus Platform

El proyecto se publica y despliega con CPlus Platform (ver `docs/DOCKERIZACION_PLATFORM.md`):

- `Dockerfile`: imagen con gunicorn; los estáticos se generan en el build y los sirve WhiteNoise.
- `entrypoint.sh`: aplica `migrate --noinput` una sola vez y arranca gunicorn en el puerto 8000.
- `compose.yml`: servicios `web` (imagen `${LOGISTICA_IMAGE}`) y `db` (PostgreSQL 16, volumen `pgdata`).
  Platform genera el `.env` de cada instalación; `.env.example` sólo documenta las variables.
- `GET /health/`: sin login, responde 200 si la base está accesible.
- No hay archivos subidos por usuarios, así que no hay volumen de media. El backup de Platform cubre PostgreSQL.

## Estructura

```
logistica/
├── config/                  # base.py (común), settings.py (producción), settings_test.py (tests), urls
├── logistica_app/
│   ├── models.py            # Cliente, Chofer, Camion, Remito, HojaRuta, HojaRutaDetalle
│   ├── forms.py             # formularios + formset del detalle de la hoja de ruta
│   ├── views.py             # ABM genéricos, hojas de ruta, Status, Estadísticas y /health/
│   ├── urls.py
│   ├── admin.py
│   ├── migrations/          # 0002 crea las secuencias de los códigos automáticos
│   ├── templatetags/        # filtro `atributo` para las tablas genéricas
│   ├── static/              # logo y estilos.css (colores de la marca)
│   └── tests.py
├── templates/               # Bootstrap 5 (vía CDN)
├── docs/                    # DOCKERIZACION_PLATFORM.md: contrato con CPlus Platform
├── Dockerfile, compose.yml, entrypoint.sh, .env.example
└── AGENTS.md, CLAUDE.md     # directivas para agentes de desarrollo
```

## Reglas de negocio implementadas

- Los códigos de choferes, remitos y hojas de ruta son correlativos y automáticos: se ven pero no se modifican. En una base nueva empiezan en 1.
- Los códigos de clientes (alfanumérico) y camiones (numérico) se cargan a mano y no se repiten; patente única
  (se guarda en mayúsculas y sin espacios).
- Un cliente no puede repetir su propio número de remito.
- En la hoja de ruta, el remito debe pertenecer al cliente del renglón
  (el combo se filtra solo al elegir el cliente).
- Un remito sólo puede estar en **una** hoja de ruta; la lista de remitos muestra en cuál está.
- Un remito cargado en una hoja de ruta no se puede modificar; para corregirlo, primero hay que quitarlo de la hoja.
- La hoja de ruta puede quedar sin remitos; el detalle muestra el total de bultos y se puede imprimir, también desde la impresora de cada fila del listado.
- El listado de hojas de ruta se ordena por código, fecha, chofer, camión o estado con un clic en el encabezado; un doble clic en la fila abre el detalle.
- Los km recorridos de cada hoja de ruta se cargan a mano (opcional).
- Cada hoja de ruta tiene un estado: ruta no iniciada (inicial), retirado, en tránsito, demorado, postergado o entregado.
- *Status* muestra las hojas de ruta de la semana por camión y día y se puede imprimir (apaisado).
- *Estadísticas* muestra remitos y bultos por mes, cliente, chofer, camión y destino; clientes con más remitos; km recorridos por camión y por chofer; hojas de ruta mensuales (últimos 6 meses) por camión y por chofer, y hojas por estado.
- La lista de hojas de ruta tiene un enlace que abre el recorrido en Google Maps, con las paradas en el orden de la hoja.
- No se puede borrar un cliente/chofer/camión/remito que esté en uso.

## Para ampliar Cliente

Cuando tengas la estructura completa, agregá los campos en `models.py` (clase `Cliente`),
sumalos a `ClienteForm.Meta.fields` en `forms.py` y a `columnas` en `ClienteLista` (views.py), y corré:

```bash
python manage.py makemigrations
python manage.py migrate
```
