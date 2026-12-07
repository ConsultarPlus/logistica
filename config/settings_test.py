"""Settings de tests: SQLite en memoria, sin secretos ni DB productiva."""

from django.db.backends.signals import connection_created

from .base import *  # noqa: F401,F403

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
        'TEST': {'NAME': ':memory:'},
    }
}

# Las migraciones de logistica_app crean secuencias con SQL de PostgreSQL: en tests las tablas
# se crean desde los modelos y nextval() se emula, con números correlativos por secuencia.
MIGRATION_MODULES = {'logistica_app': None}

_secuencias = {}


def _nextval(secuencia):
    _secuencias[secuencia] = _secuencias.get(secuencia, 0) + 1
    return _secuencias[secuencia]


def _emular_secuencias(sender, connection, **kwargs):
    if connection.vendor == 'sqlite':
        connection.connection.create_function('nextval', 1, _nextval)


connection_created.connect(_emular_secuencias)
