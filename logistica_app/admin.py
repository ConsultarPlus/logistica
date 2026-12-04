from django.contrib import admin

from .models import Camion, Chofer, Cliente, HojaRuta, HojaRutaDetalle, Remito


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'descripcion')
    search_fields = ('codigo', 'descripcion')


@admin.register(Chofer)
class ChoferAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'apellido', 'nombre', 'dni', 'cuit')
    search_fields = ('codigo', 'apellido', 'nombre', 'dni')


@admin.register(Camion)
class CamionAdmin(admin.ModelAdmin):
    list_display = ('patente', 'marca', 'modelo')
    search_fields = ('patente', 'marca', 'modelo')


@admin.register(Remito)
class RemitoAdmin(admin.ModelAdmin):
    list_display = ('codigo_interno', 'cliente', 'numero_cliente', 'cantidad_bultos', 'destino_localidad')
    list_filter = ('cliente',)
    search_fields = ('codigo_interno', 'numero_cliente')


class DetalleInline(admin.TabularInline):
    model = HojaRutaDetalle
    extra = 1


@admin.register(HojaRuta)
class HojaRutaAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'fecha', 'chofer', 'camion')
    list_filter = ('fecha',)
    inlines = [DetalleInline]
