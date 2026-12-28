from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('logistica_app', '0003_hoja_ruta_estado'),
    ]

    operations = [
        migrations.AddField(
            model_name='hojaruta',
            name='km_recorridos',
            field=models.PositiveIntegerField(blank=True, null=True, verbose_name='km recorridos'),
        ),
    ]
