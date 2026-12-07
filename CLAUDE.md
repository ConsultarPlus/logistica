# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Módulo de logística en Django 5.2 + PostgreSQL: ABM de clientes, choferes, camiones y remitos, y armado de hojas de ruta. El código, los nombres de URL y los textos de la interfaz están en español (es-ar).

## Comandos

El entorno virtual está en `.venv` (Windows); si no está activado, usar `.venv\Scripts\python.exe`.

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
python manage.py test --settings=config.settings_test --noinput
python manage.py test --settings=config.settings_test logistica_app.tests.LogisticaTests.test_patente_normalizada   # un solo test
```

`DJANGO_SECRET_KEY` es obligatoria siempre (en desarrollo, cualquier valor y `DJANGO_DEBUG=True`). Los settings son `config/base.py` (común), `config/settings.py` (producción, PostgreSQL con `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`) y `config/settings_test.py` (SQLite en memoria, que usa el builder de CPlus Platform). En `settings_test` las migraciones de `logistica_app` están desactivadas, porque crean secuencias con SQL de PostgreSQL, y `nextval()` se emula. Sin `--settings`, los tests corren contra PostgreSQL con las migraciones reales.

### Docker / CPlus Platform

Lo que se cambie de Docker, compose, dependencias, variables, settings, migraciones, arranque o persistencia tiene que respetar `docs/DOCKERIZACION_PLATFORM.md`. `entrypoint.sh` aplica las migraciones y arranca gunicorn en el puerto 8000. `compose.yml` define `web` (`${LOGISTICA_IMAGE}`) y `db` (volumen `pgdata`). WhiteNoise sirve los estáticos, que se generan con `collectstatic` en el build. `GET /health/` no pide login.

## Arquitectura

### ABM genéricos

Cada entidad se define en `views.py` con una clase `XxxConfig` (modelo, form, `titulo`, `url_base`, `success_url`) combinada con las vistas base `ListadoView`, `AltaView`, `ModificacionView` y `BajaView`. La `Config` va primero en la herencia.

`url_base` une las piezas: el diccionario `ABMS` de `urls.py` genera los nombres `<url_base>_lista`, `_alta`, `_modificacion` y `_baja`, y las plantillas genéricas (`listado.html`, `formulario.html`, `confirmar_baja.html`) arman los enlaces a partir de él. La clave en `ABMS` y el `url_base` deben coincidir.

Para agregar una entidad: modelo, form (con `BootstrapMixin`), `Config` y vistas, entrada en `ABMS`, enlace en `_menu.html` (lo usan el menú superior y el panel lateral) y `admin.py`. Para agregar un campo: modelo, `Meta.fields` del form, `columnas` del listado y migración. `Cliente` tiene una estructura provisoria que se va a ampliar.

### Códigos automáticos

Los códigos de chofer, remito y hoja de ruta los asigna una secuencia de PostgreSQL (`codigo_automatico` en `models.py`). La secuencia se crea a mano en la migración (ver `0002`), antes del campo que la usa. `CodigoAutomaticoMixin` los muestra en los formularios como solo lectura. Los códigos de cliente (alfanumérico) y de camión (numérico) se cargan a mano.

### Hojas de ruta

No usan el alta/modificación genérica: `HojaRutaFormMixin` redefine `post()` para guardar cabecera y `DetalleFormSet` en una misma transacción, así que `form_valid()` no se ejecuta.

Las reglas de los renglones están repartidas:

- **Modelo:** un remito viaja en una sola hoja (`OneToOneField`) y debe pertenecer al cliente del renglón (`HojaRutaDetalle.clean`).
- **Formset** (`BaseDetalleFormSet`): sin remitos repetidos. Una hoja puede no tener remitos.
- **Navegador** (`hoja_ruta_form.html`): filtra los remitos por cliente usando las clases `js-cliente`/`js-remito` que agrega el form y el mapa `remito_cliente` que pasa la vista.

Un remito cargado en una hoja queda bloqueado: para modificarlo hay que quitarlo antes de la hoja. Lo valida `Remito.clean()`, así que aplica a los formularios y al admin, pero no a `save()` ni `update()` directos. Esto también evita que `HojaRutaDetalle.cliente` quede distinto de `Remito.cliente`.

### Estilos

Bootstrap 5 por CDN más `logistica_app/static/logistica_app/estilos.css`, que redefine sus variables. El rojo de la marca se reserva para la sección activa del menú superior, el panel lateral y los botones son azules y los de eliminar, rojos. El modo oscuro usa `data-bs-theme` (se guarda en `localStorage`): en las plantillas no usar colores fijos como `bg-white`, sino las variables del tema. La hoja de ruta se imprime desde su detalle: los ajustes están en `@media print` y `no-print` oculta elementos al imprimir.

### Bajas

Las FK usan `PROTECT` y `BajaView` convierte `ProtectedError` en un mensaje al usuario. La excepción es el detalle de la hoja, que se borra en cascada y deja libres sus remitos.
