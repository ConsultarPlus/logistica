# Dockerización de proyectos Django para CPlus Platform

**Estado:** contrato vigente verificado en la rama `desarrollo` (`de9cb96`).

**Alcance:** nuevos componentes con `estrategia_deployment="docker"`, publicados por el builder Linux y desplegados en instalaciones Docker Compose.

**Lectores:** desarrolladores y agentes que preparan un repositorio nuevo.

Las palabras **obligatorio**, **recomendado**, **condicional** y **futuro** distinguen lo que exige hoy el código de Platform de las prácticas propuestas. El alta y la primera publicación todavía requieren preparar el checkout y el entorno Python del builder. La automatización de esa preparación se describe al final, sin presentarla como disponible.

## 1. Circuito vigente y responsabilidades

1. Se crea un `Producto` y un `Componente` activo, con código técnico único de letras, números o `_` (hasta 40 caracteres), `estrategia_deployment="docker"` y las dos configuraciones JSON de las secciones 3 y 4.
2. Fuera de Platform se deja listo un checkout Git en el builder. El publicador exige que `repo_path` sea la raíz de ese checkout, con árbol limpio, `origin` y rama remota accesibles, Git, Docker y Python disponibles. El publicador hace `fetch`, cambia a la rama configurada si hace falta y avanza solo por fast-forward; no clona ni crea el entorno virtual.
3. A pedido del operador, Platform publica una versión nueva: valida fuentes, Compose, dependencias y tests; construye desde la raíz del checkout con `docker build .`; sube la imagen y verifica su digest en Harbor. Guarda commit, rama, referencia etiquetada, digest y contenido del Compose del commit en la `Release`. No se puede reutilizar una versión ya registrada.
4. La instalación tiene una reserva LXC utilizable. En su primer deployment genérico, Platform escribe el Compose de la release y genera `.env` con credenciales propias de esa instalación, modo `0600`. En actualizaciones, conserva los datos existentes, verifica la compatibilidad del Compose, respalda PostgreSQL, cambia la imagen al digest de la release, arranca los servicios de aplicación y comprueba migraciones y salud HTTP.

El **repositorio del producto** aporta código, Dockerfile, Compose, settings de producción y tests, migraciones, arranque, endpoint de salud y declaración de dependencias. **Platform** configura la publicación y el deployment, genera los secretos de cada instalación, ejecuta el pipeline de release y administra el backup PostgreSQL y la restauración. No se guarda un manifiesto adicional específico de Platform en el repositorio del producto.

XAdminWeb tiene rutas y valores propios en el ejecutor (`/var/www/xadminweb/manage.py`, dependencia Redis y fallback histórico de publicación); no son requisitos de un producto nuevo. Recibos figura en las pruebas como componente Docker genérico: su variable de imagen sale de `web.image` y su Compose incluye `db`, con worker opcional que usa la misma imagen. El ejemplo de este documento sigue el circuito genérico, sin copiar la configuración particular de XAdminWeb.

Evidencia principal: [`publication_services.py`](../apps/despliegues/publication_services.py), [`builder_publish.py`](../apps/despliegues/builder_publish.py), [`docker_preparer.py`](../apps/aprovisionamiento/docker_preparer.py) y [`docker_executor.py`](../apps/despliegues/docker_executor.py).

## 2. Contrato del repositorio y de Docker

| Categoría | Requisito o práctica |
| --- | --- |
| **Obligatorio** | `Dockerfile` y `../manage.py` en la raíz del checkout; módulo de tests indicado por `django_settings_module`, terminado en `.settings_test`; imagen construible con contexto `.`. |
| **Obligatorio para Docker genérico** | `compose_path` configurado y Compose versionado en el commit, con servicios `web` y `db`. `web.image` debe ser una variable simple `${IMAGEN}` o `${IMAGEN:?mensaje}`; se admiten comillas alrededor. `db` debe ser PostgreSQL con datos persistentes montados en `/var/lib/postgresql/data`. |
| **Obligatorio para instalación inicial** | Configuración de deployment con `django_settings_module`, `db_name` y `db_user`; el Compose debe pasar a `web` las variables Django/DB y a `db` las `POSTGRES_*` generadas en `.env`. `web` debe contener `../manage.py` en la ruta configurada y poder ejecutar `python`. |
| **Condicional** | Redis, workers, beat y otros servicios solo si el producto los necesita. Para actualizarlos con la release deben resolver a la misma referencia de imagen que `web`. `media` requiere persistencia si el producto guarda archivos de usuarios. |
| **Recomendado** | `.dockerignore`, `.env.example`, `../README.md`, dependencias fijadas, imagen base con versión explícita, usuario no privilegiado cuando sea compatible y endpoint `GET /health/` sin autenticación que responda 200 y consulte la DB con una operación liviana. Platform no comprueba la existencia de los tres archivos de documentación/exclusión. |
| **No soportado hoy por el flujo genérico** | Deployment sin PostgreSQL `db`; nombres alternativos para `web`/`db`; sustitución automática de una imagen distinta de la de `web`; ejecutar comandos libres declarados por el producto en la configuración de publicación. |

El publicador instala `../requirements.txt` si existe, mediante `uv pip` o `pip`; no ejecuta un mecanismo alternativo de instalación de dependencias. Por eso, **se recomienda** incluirlo para proyectos nuevos. La imagen no debe incorporar `.env` reales, credenciales, dumps ni media. El Compose productivo consume la imagen publicada: no usa `build:` para `web` ni monta el checkout del builder. `compose_path` debe ser YAML relativo a la raíz Git; el archivo se lee del commit exacto y no puede superar 64 KiB. La validación del builder usa `docker compose config --quiet --no-interpolate --no-env-resolution`; la resolución efectiva de variables se comprueba en destino.

### Actualizaciones, migraciones y salud

En una actualización, Platform comprueba que el proyecto Compose y los servicios existentes sigan presentes. No permite sustituir imágenes de infraestructura ni cambiar montajes, puertos o redes existentes, ni valores existentes del entorno de un servicio. También verifica que el volumen PostgreSQL real coincida con el Compose. Un cambio de topología que infrinja esas reglas necesita un procedimiento específico; guardar un Compose nuevo en la release no basta.

Platform ejecuta `migrate --plan` antes de cambiar la aplicación y `migrate --plan --check` después del arranque. **El arranque de la aplicación debe aplicar `migrate --noinput` una sola vez**, antes de servir tráfico. No se deben lanzar migraciones simultáneamente desde `web`, workers y beat; el ejemplo mantiene una sola réplica de `web` y deja esa tarea en su entrypoint. Si quedan migraciones pendientes, el deployment falla. Platform no ejecuta `collectstatic` en el deployment normal: si el proyecto lo necesita, debe resolverlo en la imagen o en un paso de arranque controlado. La restauración administrada sí ejecuta `migrate --noinput` después de restaurar la DB.

`healthcheck_url` se consulta desde el LXC por SSH mediante `curl`. Cuando se configura explícitamente, debe ser HTTP hacia `127.0.0.1` con puerto; ese puerto es también el destino de Nginx Proxy Manager. Para componentes genéricos el ejecutor acepta 200, 301 o 302; **se recomienda** responder 200 en `/health/` sin redirección. El healthcheck interno de Compose puede complementar esta comprobación, pero no la reemplaza.

### Persistencia y backups

`db` debe mantener `/var/lib/postgresql/data` en un volumen o bind mount persistente, estable entre releases. Platform verifica ese montaje antes de reemplazar el Compose. El backup preventivo y el backup bajo demanda cubren **PostgreSQL**; no equivalen a un backup automático de `media`. La restauración acepta un dump PostgreSQL y, opcionalmente, un archivo de media; espera `web` y `db` y usa `media_path` para localizar los archivos. Documentar y respaldar por separado cualquier volumen de negocio adicional. No modificar ni borrar volúmenes como parte del arranque normal.

## 3. `Componente.configuracion_publicacion`

El JSON de publicación Docker admite **solo** las claves siguientes. `branch` y `python` son las únicas claves con valores predeterminados insertados por el validador; las demás opcionales permanecen ausentes. “Automatizable” describe una **posibilidad de la etapa 3**, no una función disponible hoy.

| Clave | Tipo y obligatoriedad | Predeterminado | Descripción y ejemplo válido | Restricciones | Automatizable en etapa 3 |
| --- | --- | --- | --- | --- | --- |
| `repo_path` | Texto, sí | Ninguno | Raíz Git local en el builder: `/builder/ejemplo-web`. | Ruta absoluta Linux, sin NUL; al publicar debe existir, ser raíz del repo y estar limpia. | Sí, desde código único y raíz autorizada. |
| `branch` | Texto, no | `produccion` | Rama origen: `produccion`. | Nombre Git de hasta 80 caracteres; sin `..`, `//` ni terminación `/`, `.`, `.lock`. El formulario web ofrece `produccion`, `desarrollo` y la rama configurada. | Sí, usar valor predeterminado salvo elección explícita. |
| `repository` | Texto, sí | Ninguno | Repositorio de imagen: `registry.cplus.ar/consultar/ejemplo-web`. | Minúsculas según patrón del validador, al menos un `/`, hasta 174 caracteres; la referencia con versión debe caber en 255. | Sí, si se aprueba prefijo Harbor y regla de nombres. |
| `python` | Texto, no | `""` | Intérprete para tests: `/builder/ejemplo-web/.venv/bin/python`. | Si se declara, ruta absoluta Linux cuyo nombre final sea `python`, `python3` o `python3.N`. Si queda vacío se busca `.venv/bin/python`, `venv/bin/python`, `python3`. | Sí, después de preparar y verificar el venv. |
| `django_settings_module` | Texto, sí | Ninguno | Settings de pruebas: `ejemplo.settings_test`. | Módulo Python válido que termine exactamente en `.settings_test`; el archivo debe existir en el checkout. | Solo si el proyecto declara su paquete o se comprueba una coincidencia única. |
| `test_runner` | Texto, sí | Ninguno | `django` o `pytest`; el ejemplo usa `django`. | No admite otros runners ni comandos shell. | Sí, `django` como convención para proyectos nuevos. |
| `compose_path` | Texto, opcional en el validador; **necesario para Docker genérico** | Ausente | Compose de producción: `compose.yml`. | Ruta relativa `.yml`/`.yaml`, sin `\`, NUL, segmentos vacíos, `.` o `..`; archivo existente en el commit y hasta 64 KiB. | Sí, `compose.yml` como convención. |
| `test_suites` | Lista, condicional | Ausente | Suites Django ordenadas, por ejemplo `[{"django_settings_module":"ejemplo.settings_test","database_engine":"sqlite3","args":[]}]`. | Entre 1 y 20; solo con runner `django`. Cada objeto requiere exactamente esas tres claves. Módulo `settings_test` o `settings_test_*`; motor `sqlite3` o `postgresql`; `args` solo `--timing`, `--tag=...`, `--exclude-tag=...`, `--parallel 1..4`. | No generar salvo necesidad real de varias suites. |
| `test_env_file` | Texto, condicional | Ausente | Archivo privado del builder: `/home/cplus-deploy/.config/ejemplo/testing.env`. | Solo con `test_suites`, obligatorio si alguna suite usa PostgreSQL. Ruta absoluta, fuera del checkout, archivo regular sin symlink, propiedad del usuario ejecutor y modo `0600`; variables con patrón `NOMBRE_TEST_VARIABLE`. | No desde datos del componente; requiere aprovisionamiento seguro. |

Cada elemento de `test_suites` contiene exactamente estas claves, sin valores predeterminados:

| Clave de suite | Tipo y obligatoriedad | Ejemplo | Restricción y generación |
| --- | --- | --- | --- |
| `django_settings_module` | Texto, sí | `ejemplo.settings_test_postgres` | Nombre terminado en `.settings_test` o `.settings_test_*`; archivo presente. Se puede sugerir desde el repositorio, pero debe comprobarse. |
| `database_engine` | Texto, sí | `sqlite3` | Solo `sqlite3` o `postgresql`; no se infiere de forma segura de la extensión del archivo. |
| `args` | Lista de textos, sí | `["--timing"]` | Puede ser `[]`; solo los argumentos permitidos indicados arriba. No generar opciones por defecto. |

El builder inyecta `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=True`, `LOCAL_DEV=True` y `DJANGO_SETTINGS_MODULE` durante las pruebas; el settings de tests debe funcionar sin secretos ni DB de producción. Sin `test_suites`, exige SQLite **en memoria** y ejecuta `manage.py check` más `manage.py test --noinput` o `pytest` según el runner. **SQLite es la opción recomendada** para proyectos nuevos que no necesiten características de PostgreSQL.

La opción `test_suites` con PostgreSQL **no es hoy genérica**: el código del builder exige base `test_xadmin_builder`, rol `xadmin_test`, host `127.0.0.1`, puerto de conexión `55432`, servidor PostgreSQL 16 y nombres fijos de bases de test/clones. Un producto nuevo que necesite tests PostgreSQL requiere revisar ese acoplamiento antes de declararse compatible. El entorno privado no debe versionarse.

Referencia: [`publication_config.py`](../apps/despliegues/publication_config.py) y [`builder_publish.py`](../apps/despliegues/builder_publish.py).

## 4. `Componente.configuracion_deployment`

El JSON contiene configuración **no secreta**. Para preparar un componente Docker genérico deben existir las tres primeras claves. El preparador genera `.env` por instalación y permite que `instalacion.configuracion.docker` sobrescriba únicamente `remote_path`, `manage_path`, `media_path`, `backup_dir`, `healthcheck_url` y `public_scheme`.

| Clave | Tipo y obligatoriedad | Predeterminado efectivo | Descripción y ejemplo válido | Restricciones | Automatizable en etapa 3 |
| --- | --- | --- | --- | --- | --- |
| `django_settings_module` | Texto, sí | Ninguno | Settings productivos: `ejemplo.settings`. | Módulo Python con al menos un punto; Platform lo escribe en `.env`. | Solo si se declara o se identifica sin ambigüedad. |
| `db_name` | Texto, sí | Ninguno | Nombre PostgreSQL: `ejemplo`. | Identificador `[A-Za-z_][A-Za-z0-9_]*`. | Sí, con regla de nombre y comprobación de colisiones. |
| `db_user` | Texto, sí | Ninguno | Usuario PostgreSQL: `ejemplo`. | Igual patrón que `db_name`. | Sí, con la misma regla. |
| `environment` | Objeto texto→texto, no | `{}` | Variables adicionales no secretas: `{"FEATURE_LABEL":"demo"}`. | Nombres de entorno válidos; valores de una línea, máximo 512 caracteres; nombres que parezcan secretos y colisiones con variables generadas se rechazan. | `{}` por defecto; extras requieren datos del producto. |
| `env_keys` | Objeto nombre lógico→nombre de variable, no | Mapa de nombres de la tabla siguiente | Renombra una variable generada: `{"allowed_hosts":"APP_ALLOWED_HOSTS"}`. | Solo claves lógicas admitidas; nombres de entorno válidos, sin duplicados ni colisiones con `environment`. El código Django y el Compose deben usar los nombres elegidos. | `{}` por defecto; variantes solo a pedido. |
| `remote_path` | Texto, no | `/opt/cplus/apps/{codigo.lower()}` | Directorio de instalación: `/opt/cplus/apps/ejemplo_web`. | Ruta absoluta Linux, sin NUL ni saltos de línea; el directorio padre debe existir en el LXC. | Sí, desde código. |
| `manage_path` | Texto, no | `/app/manage.py` | Ruta dentro de `web`: `/app/manage.py`. | Ruta absoluta Linux, sin NUL ni saltos de línea. | Sí, usar convención si la imagen la cumple. |
| `media_path` | Texto, no | Directorio de `manage_path` + `/media` en restauración | Ruta dentro de `web`: `/app/media`. | Ruta absoluta Linux, sin NUL ni saltos de línea; relevante para restaurar media. | Sí, usar convención si el proyecto la cumple. |
| `backup_dir` | Texto, no | `/var/backups/cplus` | Carpeta de dumps en el LXC: `/var/backups/cplus`. | Ruta absoluta validada por el servicio de backup; se prepara al instalar. | Sí, predeterminado global. |
| `healthcheck_url` | Texto, no | `http://127.0.0.1/` si se omite | URL consultada en el LXC: `http://127.0.0.1:8000/health/`. | Si se declara: HTTP, host exactamente `127.0.0.1`, puerto explícito, sin credenciales ni saltos de línea. Su puerto alimenta NPM. | Sí, si se adopta puerto y ruta convencionales. |
| `public_scheme` | Texto, no | En preparación: `https` con dominio, `http` sin dominio | Esquema público: `https`. | Solo `http` o `https`; afecta los orígenes CSRF generados. | Sí, desde presencia de dominio salvo elección explícita. |

Nombres predeterminados de `env_keys` (la clave lógica es la que puede sobrescribirse):

| Clave lógica | Variable | Clave lógica | Variable |
| --- | --- | --- | --- |
| `settings` | `DJANGO_SETTINGS_MODULE` | `debug` | `DJANGO_DEBUG` |
| `secret_key` | `DJANGO_SECRET_KEY` | `allowed_hosts` | `DJANGO_ALLOWED_HOSTS` |
| `csrf_origins` | `DJANGO_CSRF_TRUSTED_ORIGINS` | `csrf_cookie_secure` | `CSRF_COOKIE_SECURE` |
| `db_name` | `DB_NAME` | `db_user` | `DB_USER` |
| `db_password` | `DB_PASSWORD` | `db_host` | `DB_HOST` |
| `db_port` | `DB_PORT` | `postgres_db` | `POSTGRES_DB` |
| `postgres_user` | `POSTGRES_USER` | `postgres_password` | `POSTGRES_PASSWORD` |

El preparador asigna `DB_HOST=db`, `DB_PORT=5432` y comparte usuario, nombre y contraseña entre las variables `DB_*` y `POSTGRES_*`. Genera secreto Django y contraseña nuevos en la instalación inicial; si ya existe `.env`, lo valida y conserva en vez de reemplazar sus credenciales. No colocar secretos en `configuracion_deployment`, el repositorio, la imagen ni los ejemplos.

Referencia: [`deployment_config.py`](../apps/despliegues/deployment_config.py) y [`docker_preparer.py`](../apps/aprovisionamiento/docker_preparer.py).

## 5. Ejemplo Django mínimo compatible

Este ejemplo usa un componente `EJEMPLO_WEB`, PostgreSQL 16 y una sola réplica `web`. Los nombres de Harbor y Git son ilustrativos. Cada bloque indica el archivo correspondiente dentro del repositorio del **producto**. Los scripts `.sh` deben guardarse con finales de línea LF. Los archivos recomendados `.dockerignore`, `../.gitignore` y `.env.example` se incluyen para evitar secretos en Git y en la imagen y explicar el entorno, aunque Platform no comprueba su presencia.

```text
ejemplo-web/
├── Dockerfile
├── compose.yml
├── requirements.txt
├── entrypoint.sh
├── .dockerignore
├── .env.example
├── .gitignore
├── manage.py
└── ejemplo/
    ├── __init__.py
    ├── base.py
    ├── settings.py
    ├── settings_test.py
    ├── urls.py
    ├── views.py
    ├── wsgi.py
    └── tests.py
```

`ejemplo/__init__.py` está vacío.

### `Dockerfile`

```dockerfile
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY ../requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY .. .
CMD ["sh", "/app/entrypoint.sh"]
```

Para una reproducción más estricta, fijar también el digest de la imagen base. El build no ejecuta migraciones ni necesita secretos de una instalación.

### `requirements.txt`

```text
Django==5.1.2
gunicorn==23.0.0
psycopg[binary]==3.2.3
```

### `compose.yml`

```yaml
services:
  db:
    image: postgres:16-alpine
    env_file: [.env]
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB"]
      interval: 5s
      timeout: 3s
      retries: 20
    restart: unless-stopped
  web:
    image: ${EJEMPLO_IMAGE:?obligatoria}
    env_file: [.env]
    ports:
      - "8000:8000"
    volumes:
      - media:/app/media
    depends_on:
      db:
        condition: service_healthy
    restart: unless-stopped
volumes:
  pgdata:
  media:
```

El puerto `8000` del host LXC coincide con `healthcheck_url` y el puerto de destino de NPM. Conservar los nombres y orígenes de los volúmenes, puertos y redes al publicar una actualización ordinaria. PostgreSQL y media persisten al recrear contenedores; el backup automático de Platform cubre PostgreSQL, no el volumen media.

### `entrypoint.sh`

```sh
#!/bin/sh
set -eu
python /app/manage.py migrate --noinput --no-color
exec gunicorn ejemplo.wsgi:application --bind 0.0.0.0:8000 --workers 2
```

Solo `web` usa este entrypoint. Si se agregan workers o beat, deben usar la misma imagen con un comando propio que **no** ejecute migraciones. No escalar `web` a varias réplicas con este mecanismo de migración sin definir antes una ejecución única.

### `manage.py`

```python
import os
import sys

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ejemplo.settings")
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)
```

### `ejemplo/base.py`

```python
import os

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG", "False").lower() == "true"
ALLOWED_HOSTS = [x for x in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if x]
CSRF_TRUSTED_ORIGINS = [x for x in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if x]
CSRF_COOKIE_SECURE = os.environ.get("CSRF_COOKIE_SECURE", "False").lower() == "true"
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
ROOT_URLCONF = "ejemplo.urls"
WSGI_APPLICATION = "ejemplo.wsgi.application"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
```

### `ejemplo/settings.py`

```python
import os
from .base import *

DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.environ["DB_NAME"],
    "USER": os.environ["DB_USER"],
    "PASSWORD": os.environ["DB_PASSWORD"],
    "HOST": os.environ["DB_HOST"],
    "PORT": os.environ["DB_PORT"],
}}
```

### `ejemplo/settings_test.py`

```python
from .base import *

DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": ":memory:",
    "TEST": {"NAME": ":memory:"},
}}
```

Estas settings de tests no importan la conexión productiva. El builder proporciona `DJANGO_SECRET_KEY` temporal y verifica que SQLite permanezca en memoria.

### `ejemplo/views.py`, `ejemplo/urls.py` y `ejemplo/wsgi.py`

```python
# ejemplo/views.py
from django.db import connection
from django.http import JsonResponse

def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
```

```python
# ejemplo/urls.py
from django.urls import path
from .views import health

urlpatterns = [path("", health), path("health/", health)]
```

```python
# ejemplo/wsgi.py
import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ejemplo.settings")
application = get_wsgi_application()
```

### `ejemplo/tests.py`

```python
from django.test import TestCase

class HealthTests(TestCase):
    def test_health(self):
        self.assertEqual(self.client.get("/health/").status_code, 200)
```

### `.dockerignore`, `.gitignore` y `.env.example` (recomendados)

```gitignore
.git
.venv
venv
__pycache__
**/__pycache__
*.pyc
.env
.env.*
!.env.example
*.dump
media/
db.sqlite3
```

```gitignore
.env
.venv/
__pycache__/
*.pyc
media/
db.sqlite3
```

```dotenv
EJEMPLO_IMAGE=
DJANGO_SETTINGS_MODULE=ejemplo.settings
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=http://127.0.0.1:8000
CSRF_COOKIE_SECURE=False
DB_NAME=ejemplo
DB_USER=ejemplo
DB_PASSWORD=
DB_HOST=db
DB_PORT=5432
POSTGRES_DB=ejemplo
POSTGRES_USER=ejemplo
POSTGRES_PASSWORD=
```

Los valores vacíos se completan fuera de Git; `DB_PASSWORD` y `POSTGRES_PASSWORD` deben coincidir. En el primer deployment Platform genera el `.env` real y escribe `EJEMPLO_IMAGE` con `@sha256:...`; no copiar el archivo de ejemplo al destino como configuración productiva. Para probar localmente los tests sin DB productiva: `DJANGO_SECRET_KEY=clave-local-de-prueba python manage.py test --settings=ejemplo.settings_test --noinput`.

## 6. JSON de alta del componente de referencia

Además de `codigo="EJEMPLO_WEB"`, `producto`, `activo=True` y `estrategia_deployment="docker"`, se configuran estos dos JSON. Ambos ejemplos pasan los validadores de Platform. Son configuraciones del **componente**, no archivos nuevos en el repositorio del producto.

### `configuracion_publicacion`

```json
{
  "repo_path": "/builder/ejemplo-web",
  "branch": "produccion",
  "repository": "registry.cplus.ar/consultar/ejemplo-web",
  "python": "/builder/ejemplo-web/.venv/bin/python",
  "django_settings_module": "ejemplo.settings_test",
  "test_runner": "django",
  "compose_path": "compose.yml"
}
```

`repo_path` y `python` deben existir realmente en el builder antes de solicitar la primera publicación. La URL Git de origen se configura hoy en `origin` del checkout; `repo_url` **no** es una clave aceptada por esta configuración Docker.

### `configuracion_deployment`

```json
{
  "django_settings_module": "ejemplo.settings",
  "db_name": "ejemplo",
  "db_user": "ejemplo",
  "environment": {},
  "env_keys": {},
  "remote_path": "/opt/cplus/apps/ejemplo_web",
  "manage_path": "/app/manage.py",
  "media_path": "/app/media",
  "backup_dir": "/var/backups/cplus",
  "healthcheck_url": "http://127.0.0.1:8000/health/",
  "public_scheme": "https"
}
```

Por ejemplo, `"env_keys": {"allowed_hosts": "APP_ALLOWED_HOSTS"}` es una variante admitida, pero entonces el código Django debe leer `APP_ALLOWED_HOSTS`; el ejemplo usa los nombres predeterminados.

## 7. Checklist de incorporación

- [ ] Código del componente único y compatible (`EJEMPLO_WEB`), estrategia `docker`, configuraciones de las secciones 3 y 4 válidas.
- [ ] Checkout del builder con `origin`, rama, permisos, intérprete y herramientas disponibles; árbol limpio.
- [ ] `Dockerfile`, `manage.py`, `settings_test.py` y Compose del commit presentes; `requirements.txt` recomendado para instalar dependencias.
- [ ] Compose con `web.image` variable, `db` PostgreSQL, volumen `/var/lib/postgresql/data`, `.env` consumido por ambos servicios y puerto coherente con NPM.
- [ ] Imagen sin secretos y `web` con Python, `manage.py`, migración única en su arranque y endpoint de salud 200.
- [ ] Tests aislados en SQLite memoria, salvo necesidad demostrada de PostgreSQL y revisión del acoplamiento actual del builder.
- [ ] Media y otros datos persistentes documentados; backup de media resuelto aparte del backup PostgreSQL.
- [ ] Primera release de prueba publicada por Platform y desplegada en una instalación de prueba; segunda release comprobada sin rehacer manualmente el builder.

## 8. Auditoría del alta actual y propuesta para la etapa 3

Esta sección es una **propuesta futura**. No describe capacidades ya implementadas ni autoriza cambios de infraestructura.

### Datos mínimos del alta

Hoy el operador carga ambos JSON. Para la operación propuesta, el usuario aportaría el nombre y código del producto/componente, la URL Git, los módulos de settings productivos y de tests si no se identifican inequívocamente, y cualquier necesidad específica: rama no predeterminada, intérprete distinto, puerto/ruta de salud, variables no secretas o renombres `env_keys`. Platform podría derivar la estrategia `docker`, `repo_path`, repositorio Harbor, rutas estándar, nombre/usuario de DB, runner `django`, `compose_path=compose.yml` y los valores predeterminados de entorno. Estas derivaciones requieren aprobar las convenciones y verificar colisiones; ninguna se aplica automáticamente hoy.

| Operación desde un Git existente | Estado actual y código reutilizable | Cambio mínimo propuesto para etapa 3 |
| --- | --- | --- |
| Alta de producto/componente | Modelos y Admin existentes en `models.py` y `admin.py`; validadores de los dos JSON. | Usar el Admin existente y pedir solo datos no derivables. |
| URL Git | Para publicación Docker el JSON rechaza `repo_url`; el checkout tiene `origin` configurado manualmente. El `repo_url` de publicación `tipo=git` es otro circuito. | Guardar URL Git autorizada en un campo opcional de `Componente` (migración justificada), sin introducir un manifiesto en el producto. Verificar formato y host autorizado. |
| Identidad SSH y acceso al Git | `RemoteReleasePublisher` usa el `RemoteRunner` y la identidad configurada para el builder; `builder_publish.py` hace `fetch`. | Probar `git ls-remote` con la identidad Git del builder y verificación de host activa. La autorización de esa identidad en cada repositorio privado sigue siendo una tarea humana de acceso. |
| Ruta y clonado | `repo_path` ya es obligatorio; preflight verifica existencia, raíz Git y árbol limpio. El publicador no clona. | Derivar `/builder/{identificador}`; validar raíz permitida, inexistencia de colisiones y `origin`; clonar como usuario SSH del builder. Si la ruta existe, verificarla y no borrar ni reemplazar nada. |
| Permisos | El ejecutor remoto corre con la identidad SSH configurada; no prepara permisos de `/builder`. | Crear solo dentro de una raíz previamente habilitada para ese usuario; verificar propiedad y escritura. La habilitación inicial de la raíz y credenciales queda en infraestructura. |
| Python y venv | Preflight busca intérprete configurado o `.venv/bin/python`, `venv/bin/python`, `python3`; no crea venv. | Elegir un intérprete instalado y aprobado, crear `.venv` si falta, verificar versión y guardar su ruta. Rechazar un venv existente incompatible sin destruirlo. |
| Dependencias | El publicador ya instala `requirements.txt` antes de tests en cada release. | Reutilizar ese paso en la primera publicación; en preparación solo comprobar que el archivo y el intérprete sean compatibles. No duplicar la instalación. |
| Tests PostgreSQL | `test_suites` y `test_env_file` existen, pero la instancia de testing está fijada a XAdmin. | Inicialmente recomendar SQLite; si un producto necesita PostgreSQL, generalizar antes la guarda del builder y aprovisionar una instancia aislada mediante un mecanismo autorizado. |
| JSON de publicación | Validador y servicio actuales resuelven `branch`/`python` y agregan timeouts globales; la configuración se ingresa hoy manualmente. | Generar `repo_path`, `repository`, `python`, `compose_path`, `branch` y `test_runner` donde haya una convención aprobada; pedir módulo de tests si no se identifica inequívocamente. No sobrescribir valores existentes. |
| JSON de deployment | Validador y `DockerApplicationPreparer` generan `.env` por instalación. | Proponer `db_name`, `db_user` y rutas por código; pedir módulo productivo y puerto/ruta de salud si no siguen convención. Reutilizar el preparador actual para instalaciones. |
| Harbor | `RegistryClient` consulta manifiestos; el publicador prueba tag ausente, hace push y verifica digest. Usa credenciales Docker ya presentes en builder. | Verificar alcance y acceso de lectura sin exponer credenciales; la capacidad efectiva de push se confirma con la primera publicación. No crear un proyecto Harbor por producto sin necesidad. |
| Reintentos y conflictos | Publicación usa bloqueo global del builder y rechaza árbol sucio, divergencias y etiquetas ya existentes. | Compartir ese bloqueo con preparación. Reintentar pasos seguros; en checkout, venv o JSON preexistentes exigir coincidencia o detenerse con diagnóstico saneado. Guardar la configuración completa solo al finalizar la preparación. |

### Operación propuesta

**Preparar builder** debe ser una operación independiente, solicitada desde el Admin del componente. Un `save()` de Admin no debería efectuar una tarea SSH prolongada ni dejar media configuración guardada si falla. Extender el preflight de `builder_publish.py` tampoco basta: ese preflight presupone un checkout ya existente, comienza cuando se solicita una versión y continúa hacia build/push. La operación nueva reutilizaría el `RemoteRunner`, las validaciones de configuración, la comprobación Git y el cliente de Harbor; devolvería un resultado por etapa sin publicar una release.

Se propone un campo opcional `Componente.repo_url` porque el validador actual no admite una URL en el JSON Docker y exige una configuración completa cuando ese JSON no está vacío. Permitir guardar solo la URL allí requeriría relajar el validador y haría aparecer el componente en el formulario de publicación antes de estar preparado. El campo permitiría conservar el origen para reintentos sin crear un modelo de estado adicional; **esta migración pertenece solo a la etapa 3**.

Secuencia mínima: validar datos y nombres → comprobar SSH/Git/Harbor → obtener el bloqueo compartido → comprobar o clonar checkout en ruta permitida → comprobar rama y árbol limpio → comprobar o crear venv con intérprete aprobado → verificar archivos y Compose → construir los dos JSON sin secretos → guardar la configuración del componente si no difiere de una configuración explícita existente → liberar bloqueo. Una ejecución repetida debe verificar lo ya preparado sin reescribir checkout, credenciales ni configuración; los errores deben ser reintentables después de corregir su causa. La primera release se solicita explícitamente por el circuito actual.

Archivos que requeriría una implementación acotada de la etapa 3:

| Archivo | Cambio propuesto |
| --- | --- |
| `apps/despliegues/models.py` y una migración nueva | Campo opcional `repo_url` en `Componente`, necesario para recordar el origen antes de tener un checkout; sin nuevas tablas. |
| `apps/despliegues/admin.py` | Acción/botón **Preparar builder** y presentación del resultado; reutilizar el alta actual. |
| Nuevo servicio pequeño en `apps/despliegues/` | Orquestar validación, ejecución remota y escritura final de la configuración; no incluir secretos en el resultado. |
| Nuevo script remoto junto a `builder_publish.py` | Comprobar Git, ruta, permisos, checkout, intérprete, venv y Compose con argumentos estructurados; compartir el bloqueo del publicador. |
| Pruebas de modelos/servicio/script remoto | Comprobar éxito, reintento idéntico y rechazo de conflictos reales de checkout/configuración. |

`publication_config.py`, `deployment_config.py`, el publicador y el ejecutor de instalaciones deberían permanecer sin cambios si las convenciones aprobadas generan valores que ya aceptan. Si la preparación necesita guardar una configuración incompleta durante el alta, habrá que revisar este diseño antes de implementarlo; esta propuesta escribe los JSON finales solo cuando el builder está listo.

### Decisiones pendientes antes de la etapa 3

1. Host/organización Git permitidos y quién concede acceso al repositorio privado a la identidad del builder.
2. Regla única para código, ruta `/builder`, nombre de DB/usuario y repositorio dentro del proyecto Harbor existente; resolución de colisiones.
3. Intérpretes Python aprobados en el builder y forma de elegir uno cuando el proyecto no use la versión predeterminada.
4. Si `/health/` y el puerto `8000` serán convenciones de alta o parámetros explícitos del componente.
5. Alcance inicial solo con tests SQLite, o generalización previa del aislamiento PostgreSQL hoy fijado a XAdmin.

## 9. Referencias de implementación

- Modelos, alta y release: [`models.py` L41](../apps/despliegues/models.py#L41), [`release_forms.py` L40](../apps/web/release_forms.py#L40), [`publication_services.py` L26](../apps/despliegues/publication_services.py#L26), [`publication_executor.py` L98](../apps/despliegues/publication_executor.py#L98).
- Validadores: [`publication_config.py` L10](../apps/despliegues/publication_config.py#L10), [`deployment_config.py` L13](../apps/despliegues/deployment_config.py#L13).
- Builder y Harbor: [`builder_publish.py` L55](../apps/despliegues/builder_publish.py#L55), [`builder_publish.py` L373](../apps/despliegues/builder_publish.py#L373), [`builder_registry.py` L62](../apps/despliegues/builder_registry.py#L62).
- Instalación, actualización y backup: [`docker_preparer.py` L39](../apps/aprovisionamiento/docker_preparer.py#L39), [`docker_executor.py` L306](../apps/despliegues/docker_executor.py#L306), [`docker_executor.py` L393](../apps/despliegues/docker_executor.py#L393), [`backup_services.py` L24](../apps/despliegues/backup_services.py#L24), [`mantenimiento.py` L50](../apps/instancias/mantenimiento.py#L50), [`npm_proxy_hosts.py` L17](../apps/aprovisionamiento/npm_proxy_hosts.py#L17).

Esta auditoría verifica el código y las pruebas locales de `desarrollo`. No comprueba el estado real del builder, el acceso a Git/Harbor ni un build o deployment del proyecto de ejemplo; esas verificaciones corresponden a la primera incorporación de prueba.
