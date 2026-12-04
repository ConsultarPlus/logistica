from django.db import migrations, models


def codigo(secuencia, etiqueta):
    return models.PositiveIntegerField(
        db_default=models.Func(models.Value(secuencia), function='nextval'),
        editable=False, unique=True, verbose_name=etiqueta)


def crear_secuencia(secuencia):
    return migrations.RunSQL(f'CREATE SEQUENCE {secuencia}', f'DROP SEQUENCE {secuencia}')


def continuar_numeracion(secuencia, tabla, columna):
    """La secuencia sigue desde el código más alto ya cargado."""
    return migrations.RunSQL(
        f"SELECT setval('{secuencia}', COALESCE(MAX({columna}), 0) + 1, false) FROM {tabla}",
        migrations.RunSQL.noop)


class Migration(migrations.Migration):
    """Los códigos existentes se conservan; tienen que ser numéricos."""

    dependencies = [
        ('logistica_app', '0001_initial'),
    ]

    operations = [
        # Camiones: código manual. A los ya cargados se les da un número provisorio, que se puede modificar.
        migrations.AddField('camion', 'codigo_interno',
                            models.PositiveIntegerField('código interno', null=True, unique=True)),
        migrations.RunSQL(
            'UPDATE camiones SET codigo_interno = n.numero '
            'FROM (SELECT id, row_number() OVER (ORDER BY id) AS numero FROM camiones) n '
            'WHERE n.id = camiones.id',
            migrations.RunSQL.noop),
        migrations.AlterField('camion', 'codigo_interno',
                              models.PositiveIntegerField('código interno', unique=True)),

        crear_secuencia('choferes_codigo_seq'),
        migrations.AlterField('chofer', 'codigo', codigo('choferes_codigo_seq', 'código')),
        continuar_numeracion('choferes_codigo_seq', 'choferes', 'codigo'),

        crear_secuencia('remitos_codigo_interno_seq'),
        migrations.AlterField('remito', 'codigo_interno', codigo('remitos_codigo_interno_seq', 'código interno')),
        continuar_numeracion('remitos_codigo_interno_seq', 'remitos', 'codigo_interno'),

        crear_secuencia('hojas_ruta_codigo_seq'),
        migrations.AlterField('hojaruta', 'codigo', codigo('hojas_ruta_codigo_seq', 'código')),
        continuar_numeracion('hojas_ruta_codigo_seq', 'hojas_ruta', 'codigo'),
    ]
