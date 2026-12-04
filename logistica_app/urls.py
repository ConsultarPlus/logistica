from django.urls import path

from . import views

urlpatterns = [
    path('', views.InicioView.as_view(), name='inicio'),
    path('status/', views.StatusView.as_view(), name='status'),
    path('estadisticas/', views.EstadisticasView.as_view(), name='estadisticas'),
]

# Rutas ABM estándar: lista / nuevo / editar / eliminar
ABMS = {
    'cliente': (views.ClienteLista, views.ClienteAlta, views.ClienteModificacion, views.ClienteBaja, 'clientes'),
    'chofer': (views.ChoferLista, views.ChoferAlta, views.ChoferModificacion, views.ChoferBaja, 'choferes'),
    'camion': (views.CamionLista, views.CamionAlta, views.CamionModificacion, views.CamionBaja, 'camiones'),
    'remito': (views.RemitoLista, views.RemitoAlta, views.RemitoModificacion, views.RemitoBaja, 'remitos'),
    'hoja_ruta': (views.HojaRutaLista, views.HojaRutaAlta, views.HojaRutaModificacion, views.HojaRutaBaja, 'hojas-ruta'),
}

for nombre, (lista, alta, modif, baja, prefijo) in ABMS.items():
    urlpatterns += [
        path(f'{prefijo}/', lista.as_view(), name=f'{nombre}_lista'),
        path(f'{prefijo}/nuevo/', alta.as_view(), name=f'{nombre}_alta'),
        path(f'{prefijo}/<int:pk>/editar/', modif.as_view(), name=f'{nombre}_modificacion'),
        path(f'{prefijo}/<int:pk>/eliminar/', baja.as_view(), name=f'{nombre}_baja'),
    ]

urlpatterns += [
    path('hojas-ruta/<int:pk>/', views.HojaRutaDetalleView.as_view(), name='hoja_ruta_detalle'),
]
