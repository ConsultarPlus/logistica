from django.contrib import admin

from .models import Camion, Chofer, Cliente, HojaRuta, HojaRutaDetalle, Remito


class CodigoAutomaticoAdmin(admin.ModelAdmin):
    """Muestra el código automático en la edición; en el alta todavía no existe."""
    campo_codigo = 'codigo'

    def get_readonly_fields(self, request, obj=None):
        return (self.campo_codigo,) if obj else ()


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'descripcion')
    search_fields = ('codigo', 'descripcion')


@admin.register(Chofer)
class ChoferAdmin(CodigoAutomaticoAdmin):
    list_display = ('codigo', 'apellido', 'nombre', 'dni', 'cuit')
    search_fields = ('codigo', 'apellido', 'nombre', 'dni')


@admin.register(Camion)
class CamionAdmin(admin.ModelAdmin):
    list_display = ('codigo_interno', 'patente', 'marca', 'modelo')
    search_fields = ('patente', 'marca', 'modelo')


@admin.register(Remito)
class RemitoAdmin(CodigoAutomaticoAdmin):
    campo_codigo = 'codigo_interno'
    list_display = ('codigo_interno', 'cliente', 'numero_cliente', 'cantidad_bultos', 'destino_localidad')
    list_filter = ('cliente',)
    search_fields = ('codigo_interno', 'numero_cliente')


class DetalleInline(admin.TabularInline):
    model = HojaRutaDetalle
    extra = 1


@admin.register(HojaRuta)
class HojaRutaAdmin(CodigoAutomaticoAdmin):
    list_display = ('codigo', 'fecha', 'chofer', 'camion', 'estado', 'km_recorridos')
    list_filter = ('estado', 'fecha')
    inlines = [DetalleInline]
