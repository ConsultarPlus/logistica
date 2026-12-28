from urllib.parse import urlencode

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models


def codigo_automatico(secuencia, etiqueta='código'):
    """Código correlativo que asigna PostgreSQL al insertar; no se edita."""
    return models.PositiveIntegerField(
        etiqueta, unique=True, editable=False,
        db_default=models.Func(models.Value(secuencia), function='nextval'))


class Cliente(models.Model):
    # Estructura provisoria: se ampliará cuando esté definida la tabla completa.
    codigo = models.CharField('código', max_length=20, unique=True)
    descripcion = models.CharField('descripción', max_length=200)

    class Meta:
        db_table = 'clientes'
        ordering = ['descripcion']
        verbose_name = 'cliente'
        verbose_name_plural = 'clientes'

    def __str__(self):
        return f'{self.codigo} - {self.descripcion}'


dni_validator = RegexValidator(r'^\d{7,8}$', 'El DNI debe tener 7 u 8 dígitos, sin puntos.')
cuit_validator = RegexValidator(r'^\d{2}-?\d{8}-?\d$', 'Formato de CUIT inválido (ej: 20-12345678-9).')


class Chofer(models.Model):
    codigo = codigo_automatico('choferes_codigo_seq')
    nombre = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100)
    fecha_nacimiento = models.DateField('fecha de nacimiento', null=True, blank=True)
    dni = models.CharField('DNI', max_length=8, unique=True, validators=[dni_validator])
    domicilio = models.CharField(max_length=200, blank=True)
    cuit = models.CharField('CUIT', max_length=13, blank=True, validators=[cuit_validator])
    observaciones = models.TextField(blank=True)

    class Meta:
        db_table = 'choferes'
        ordering = ['apellido', 'nombre']
        verbose_name = 'chofer'
        verbose_name_plural = 'choferes'

    def __str__(self):
        return f'{self.apellido}, {self.nombre} ({self.codigo})'


class Camion(models.Model):
    codigo_interno = models.PositiveIntegerField('código interno', unique=True)
    marca = models.CharField(max_length=60)
    modelo = models.CharField(max_length=60)
    patente = models.CharField(max_length=10, unique=True)
    observaciones = models.TextField(blank=True)

    class Meta:
        db_table = 'camiones'
        ordering = ['patente']
        verbose_name = 'camión'
        verbose_name_plural = 'camiones'

    def save(self, *args, **kwargs):
        self.patente = self.patente.upper().replace(' ', '')
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.patente} - {self.marca} {self.modelo}'


class Remito(models.Model):
    codigo_interno = codigo_automatico('remitos_codigo_interno_seq', 'código interno')
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name='remitos')
    numero_cliente = models.CharField('n° de remito del cliente', max_length=30)
    cantidad_bultos = models.PositiveIntegerField('cantidad de bultos', validators=[MinValueValidator(1)])
    origen = models.CharField(max_length=200)
    destino_localidad = models.CharField('localidad de destino', max_length=100)
    destino_domicilio = models.CharField('domicilio de destino', max_length=200)

    class Meta:
        db_table = 'remitos'
        ordering = ['-id']
        verbose_name = 'remito'
        verbose_name_plural = 'remitos'
        constraints = [
            # Un cliente no puede repetir su propia numeración
            models.UniqueConstraint(fields=['cliente', 'numero_cliente'], name='uq_remito_cliente_numero'),
        ]

    def validar_editable(self):
        """Un remito cargado en una hoja de ruta queda bloqueado."""
        hoja = HojaRuta.objects.filter(detalles__remito_id=self.pk).first() if self.pk else None
        if hoja:
            raise ValidationError(f'El remito está en la hoja de ruta {hoja.codigo} y no se puede modificar. '
                                  'Para corregirlo, primero quitalo de la hoja.')

    def clean(self):
        self.validar_editable()

    def __str__(self):
        return f'{self.codigo_interno} (cliente: {self.cliente.codigo} / n° {self.numero_cliente})'

    @property
    def destino(self):
        return f'{self.destino_domicilio}, {self.destino_localidad}'


class HojaRuta(models.Model):
    class Estado(models.IntegerChoices):
        NO_INICIADA = 1, 'Ruta no iniciada'
        RETIRADO = 2, 'Retirado'
        EN_TRANSITO = 3, 'En tránsito'
        DEMORADO = 4, 'Demorado'
        POSTERGADO = 5, 'Postergado'
        ENTREGADO = 6, 'Entregado'

    codigo = codigo_automatico('hojas_ruta_codigo_seq')
    chofer = models.ForeignKey(Chofer, on_delete=models.PROTECT, related_name='hojas_ruta')
    camion = models.ForeignKey(Camion, on_delete=models.PROTECT, related_name='hojas_ruta', verbose_name='camión')
    fecha = models.DateField()
    estado = models.PositiveSmallIntegerField(choices=Estado.choices, default=Estado.NO_INICIADA)
    km_recorridos = models.PositiveIntegerField('km recorridos', null=True, blank=True)

    class Meta:
        db_table = 'hojas_ruta'
        ordering = ['-fecha', '-id']
        verbose_name = 'hoja de ruta'
        verbose_name_plural = 'hojas de ruta'

    def __str__(self):
        return f'{self.codigo} - {self.fecha:%d/%m/%Y}'

    @property
    def total_bultos(self):
        return sum(d.remito.cantidad_bultos for d in self.detalles.select_related('remito'))

    @property
    def enlaces_google_maps(self):
        """Recorrido en Google Maps: primero los orígenes y después los destinos, en el orden de la hoja.

        Google acepta hasta 9 paradas intermedias por enlace; si hay más, se divide en tramos.
        """
        remitos = [d.remito for d in self.detalles.all()]
        # dict.fromkeys saca los domicilios repetidos sin perder el orden
        puntos = list(dict.fromkeys(
            f'{domicilio}, Argentina' for domicilio in [r.origen for r in remitos] + [r.destino for r in remitos]))
        maximo = 11  # salida + 9 paradas + llegada
        enlaces = []
        # Cada tramo empieza donde terminó el anterior
        for i in range(0, len(puntos) - 1, maximo - 1):
            salida, *paradas, llegada = puntos[i:i + maximo]
            datos = {'api': 1, 'origin': salida, 'destination': llegada, 'travelmode': 'driving'}
            if paradas:
                datos['waypoints'] = '|'.join(paradas)
            enlaces.append('https://www.google.com/maps/dir/?' + urlencode(datos))
        return enlaces


class HojaRutaDetalle(models.Model):
    """Cada renglón de la hoja: un cliente y el remito asociado."""
    hoja_ruta = models.ForeignKey(HojaRuta, on_delete=models.CASCADE, related_name='detalles')
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT)
    # OneToOne: un remito sólo puede viajar en una hoja de ruta
    remito = models.OneToOneField(Remito, on_delete=models.PROTECT, related_name='detalle_hoja')

    class Meta:
        db_table = 'hojas_ruta_detalle'
        ordering = ['cliente__descripcion', 'remito__numero_cliente']
        verbose_name = 'detalle de hoja de ruta'
        verbose_name_plural = 'detalles de hoja de ruta'

    def clean(self):
        if self.remito_id and self.cliente_id and self.remito.cliente_id != self.cliente_id:
            raise ValidationError({'remito': 'El remito seleccionado no pertenece a ese cliente.'})

    def __str__(self):
        return f'{self.hoja_ruta.codigo}: {self.cliente.codigo} / {self.remito.numero_cliente}'
