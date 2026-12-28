from collections import defaultdict
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.forms import Form
from django.db.models import Count, F, ProtectedError, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.formats import date_format
from django.utils.decorators import method_decorator
from django.utils.text import capfirst
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.generic import (CreateView, DeleteView, DetailView, ListView,
                                  TemplateView, UpdateView)

from .forms import (CamionForm, ChoferForm, ClienteForm, DetalleFormSet,
                    HojaRutaForm, RemitoForm)
from .models import Camion, Chofer, Cliente, HojaRuta, HojaRutaDetalle, Remito


def health(request):
    """Healthcheck sin login para CPlus Platform: comprueba la conexión a la base."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')
    return JsonResponse({'status': 'ok'})


# ---------------------------------------------------------------------------
# Mixins genéricos para los ABM
# ---------------------------------------------------------------------------
class ABMMixin(LoginRequiredMixin):
    """Datos comunes que usan las plantillas genéricas."""
    titulo = ''
    url_base = ''  # prefijo de los nombres de URL, ej: 'cliente'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['titulo'] = self.titulo
        ctx['url_base'] = self.url_base
        ctx['nombre_modelo'] = self.model._meta.verbose_name
        return ctx


class ListadoView(ABMMixin, ListView):
    template_name = 'logistica_app/listado.html'
    paginate_by = 20
    campos_busqueda = []
    columnas = []  # [(etiqueta, atributo)]

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get('q', '').strip()
        if q and self.campos_busqueda:
            filtro = Q()
            for campo in self.campos_busqueda:
                filtro |= Q(**{f'{campo}__icontains': q})
            qs = qs.filter(filtro)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['columnas'] = self.columnas
        ctx['q'] = self.request.GET.get('q', '')
        return ctx


class AltaView(ABMMixin, CreateView):
    template_name = 'logistica_app/formulario.html'

    def form_valid(self, form):
        messages.success(self.request, f'{self.model._meta.verbose_name.capitalize()} creado correctamente.')
        return super().form_valid(form)


class ModificacionView(ABMMixin, UpdateView):
    template_name = 'logistica_app/formulario.html'

    def form_valid(self, form):
        messages.success(self.request, f'{self.model._meta.verbose_name.capitalize()} modificado correctamente.')
        return super().form_valid(form)


class BajaView(ABMMixin, DeleteView):
    template_name = 'logistica_app/confirmar_baja.html'

    def get_form_class(self):
        # La confirmación de baja no tiene campos (evita heredar el form del ABM)
        return Form

    def form_valid(self, form):
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, 'No se puede eliminar: el registro está siendo usado por otros datos.')
            return redirect(self.success_url)
        messages.success(self.request, 'Registro eliminado.')
        return response


class InicioView(LoginRequiredMixin, TemplateView):
    template_name = 'logistica_app/inicio.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['totales'] = [
            ('Clientes', Cliente.objects.count(), reverse('cliente_lista')),
            ('Choferes', Chofer.objects.count(), reverse('chofer_lista')),
            ('Camiones', Camion.objects.count(), reverse('camion_lista')),
            ('Remitos', Remito.objects.count(), reverse('remito_lista')),
            ('Remitos sin asignar', Remito.objects.filter(detalle_hoja__isnull=True).count(),
             reverse('remito_lista') + '?sin_asignar=1'),
            ('Hojas de ruta', HojaRuta.objects.count(), reverse('hoja_ruta_lista')),
        ]
        hojas = HojaRuta.objects.select_related('chofer', 'camion')
        ctx['ultimas_hojas'] = hojas[:5]
        ctx['hojas_del_dia'] = hojas.filter(fecha=timezone.localdate())
        return ctx


class StatusView(LoginRequiredMixin, TemplateView):
    """Cuadrícula semanal: una fila por camión, una columna por día y sus hojas de ruta."""
    template_name = 'logistica_app/status.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        hoy = timezone.localdate()
        try:
            fecha = parse_date(self.request.GET.get('semana', '')) or hoy
        except ValueError:
            fecha = hoy
        lunes = fecha - timedelta(days=fecha.weekday())
        dias = [lunes + timedelta(days=i) for i in range(7)]

        hojas = defaultdict(list)
        for hoja in (HojaRuta.objects.filter(fecha__range=(dias[0], dias[-1]))
                     .select_related('chofer').order_by('codigo')):
            hojas[hoja.camion_id, hoja.fecha].append(hoja)

        ctx.update(
            hoy=hoy, dias=dias,
            semana_anterior=lunes - timedelta(days=7), semana_siguiente=lunes + timedelta(days=7),
            filas=[(camion, [hojas[camion.pk, dia] for dia in dias])
                   for camion in Camion.objects.order_by('codigo_interno')])
        return ctx


class EstadisticasView(LoginRequiredMixin, TemplateView):
    """Resúmenes de hojas de ruta, remitos, bultos y km. Cada uno es (título, columnas, [(etiqueta, valores)])."""
    template_name = 'logistica_app/estadisticas.html'
    meses = 6  # columnas de las hojas mensuales

    def resumen(self, criterio, etiqueta=str, orden='-bultos', limite=10):
        """Remitos y bultos cargados en hojas de ruta."""
        filas = (HojaRutaDetalle.objects.values(clave=criterio)
                 .annotate(hojas=Count('hoja_ruta', distinct=True), remitos=Count('pk'),
                           bultos=Sum('remito__cantidad_bultos'))
                 .order_by(orden)[:limite])
        return (['Hojas de ruta', 'Remitos', 'Bultos'],
                [(etiqueta(f['clave']), [f['hojas'], f['remitos'], f['bultos']]) for f in filas])

    def kilometros(self, criterio, etiqueta, limite=10):
        """Km recorridos según lo cargado en cada hoja; las hojas sin km no cuentan."""
        filas = (HojaRuta.objects.filter(km_recorridos__isnull=False).values(clave=criterio)
                 .annotate(hojas=Count('pk'), km=Sum('km_recorridos')).order_by('-km')[:limite])
        return ['Hojas de ruta', 'Km'], [(etiqueta(f['clave']), [f['hojas'], f['km']]) for f in filas]

    def hojas_mensuales(self, criterio, etiqueta):
        """Hojas de ruta por mes (los últimos meses, incluido el actual), de mayor a menor total."""
        mes = timezone.localdate().replace(day=1)
        meses = [mes]
        for _ in range(self.meses - 1):
            meses.insert(0, (meses[0] - timedelta(days=1)).replace(day=1))
        siguiente = (mes + timedelta(days=31)).replace(day=1)
        cantidades = defaultdict(dict)
        for f in (HojaRuta.objects.filter(fecha__gte=meses[0], fecha__lt=siguiente)
                  .values(clave=criterio, mes=TruncMonth('fecha')).annotate(hojas=Count('pk'))):
            cantidades[f['clave']][f['mes']] = f['hojas']
        filas = sorted(cantidades.items(), key=lambda item: -sum(item[1].values()))
        return ([capfirst(date_format(m, 'M Y')) for m in meses],
                [(etiqueta(clave), [por_mes.get(m, 0) for m in meses]) for clave, por_mes in filas])

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        clientes, choferes, camiones = Cliente.objects.in_bulk(), Chofer.objects.in_bulk(), Camion.objects.in_bulk()
        por_estado = HojaRuta.objects.values('estado').annotate(hojas=Count('pk')).order_by('estado')
        ctx['resumenes'] = [
            ('Por mes (últimos 12)', *self.resumen(TruncMonth('hoja_ruta__fecha'), orden='-clave', limite=12,
                                                   etiqueta=lambda mes: capfirst(date_format(mes, 'F Y')))),
            ('Clientes con más remitos', *self.resumen(F('cliente'), clientes.get, orden='-remitos')),
            ('Clientes con más bultos', *self.resumen(F('cliente'), clientes.get)),
            ('Km recorridos por camión', *self.kilometros(F('camion'), camiones.get)),
            ('Km recorridos por chofer', *self.kilometros(F('chofer'), choferes.get)),
            ('Hojas de ruta mensuales por camión', *self.hojas_mensuales(F('camion'), camiones.get)),
            ('Hojas de ruta mensuales por chofer', *self.hojas_mensuales(F('chofer'), choferes.get)),
            ('Choferes con más bultos', *self.resumen(F('hoja_ruta__chofer'), choferes.get)),
            ('Camiones con más bultos', *self.resumen(F('hoja_ruta__camion'), camiones.get)),
            ('Localidades de destino con más bultos', *self.resumen(F('remito__destino_localidad'))),
            ('Hojas de ruta por estado', ['Hojas de ruta'],
             [(HojaRuta.Estado(f['estado']).label, [f['hojas']]) for f in por_estado]),
        ]
        return ctx


# ---------------------------------------------------------------------------
# Clientes
# ---------------------------------------------------------------------------
class ClienteConfig:
    model = Cliente
    form_class = ClienteForm
    titulo = 'Clientes'
    url_base = 'cliente'
    success_url = reverse_lazy('cliente_lista')


class ClienteLista(ClienteConfig, ListadoView):
    campos_busqueda = ['codigo', 'descripcion']
    columnas = [('Código', 'codigo'), ('Descripción', 'descripcion')]


class ClienteAlta(ClienteConfig, AltaView): pass
class ClienteModificacion(ClienteConfig, ModificacionView): pass
class ClienteBaja(ClienteConfig, BajaView): pass


# ---------------------------------------------------------------------------
# Choferes
# ---------------------------------------------------------------------------
class ChoferConfig:
    model = Chofer
    form_class = ChoferForm
    titulo = 'Choferes'
    url_base = 'chofer'
    success_url = reverse_lazy('chofer_lista')


class ChoferLista(ChoferConfig, ListadoView):
    campos_busqueda = ['codigo', 'nombre', 'apellido', 'dni', 'cuit']
    columnas = [('Código', 'codigo'), ('Apellido', 'apellido'), ('Nombre', 'nombre'),
                ('DNI', 'dni'), ('CUIT', 'cuit'), ('Fecha nac.', 'fecha_nacimiento')]


class ChoferAlta(ChoferConfig, AltaView): pass
class ChoferModificacion(ChoferConfig, ModificacionView): pass
class ChoferBaja(ChoferConfig, BajaView): pass


# ---------------------------------------------------------------------------
# Camiones
# ---------------------------------------------------------------------------
class CamionConfig:
    model = Camion
    form_class = CamionForm
    titulo = 'Camiones'
    url_base = 'camion'
    success_url = reverse_lazy('camion_lista')


class CamionLista(CamionConfig, ListadoView):
    campos_busqueda = ['codigo_interno', 'marca', 'modelo', 'patente']
    columnas = [('Cód. interno', 'codigo_interno'), ('Patente', 'patente'), ('Marca', 'marca'), ('Modelo', 'modelo')]


class CamionAlta(CamionConfig, AltaView): pass
class CamionModificacion(CamionConfig, ModificacionView): pass
class CamionBaja(CamionConfig, BajaView): pass


# ---------------------------------------------------------------------------
# Remitos
# ---------------------------------------------------------------------------
class RemitoConfig:
    model = Remito
    form_class = RemitoForm
    titulo = 'Remitos'
    url_base = 'remito'
    success_url = reverse_lazy('remito_lista')


class RemitoLista(RemitoConfig, ListadoView):
    template_name = 'logistica_app/remito_lista.html'
    campos_busqueda = ['codigo_interno', 'numero_cliente', 'cliente__codigo',
                       'cliente__descripcion', 'destino_localidad']

    def get_queryset(self):
        qs = super().get_queryset().select_related('cliente', 'detalle_hoja__hoja_ruta')
        if self.request.GET.get('sin_asignar'):
            qs = qs.filter(detalle_hoja__isnull=True)
        return qs


class RemitoAlta(RemitoConfig, AltaView): pass


class RemitoModificacion(RemitoConfig, ModificacionView):
    def get(self, request, *args, **kwargs):
        # El POST lo valida Remito.clean(); acá se evita abrir el formulario de un remito bloqueado
        try:
            self.get_object().validar_editable()
        except ValidationError as e:
            messages.error(request, e.message)
            return redirect(self.success_url)
        return super().get(request, *args, **kwargs)


class RemitoBaja(RemitoConfig, BajaView): pass


# ---------------------------------------------------------------------------
# Hojas de ruta (cabecera + detalle con formset)
# ---------------------------------------------------------------------------
class HojaRutaLista(ABMMixin, ListView):
    model = HojaRuta
    template_name = 'logistica_app/hoja_ruta_lista.html'
    titulo = 'Hojas de ruta'
    url_base = 'hoja_ruta'
    paginate_by = 20
    # Columnas que se ordenan con ?orden=<clave> (o -<clave>, descendente)
    ordenes = {
        'codigo': ('Código', ['codigo']),
        'fecha': ('Fecha', ['fecha', 'codigo']),
        'chofer': ('Chofer', ['chofer__apellido', 'chofer__nombre', 'codigo']),
        'camion': ('Camión', ['camion__patente', 'codigo']),
        'estado': ('Estado', ['estado', 'codigo']),
    }

    def get_queryset(self):
        qs = HojaRuta.objects.select_related('chofer', 'camion').prefetch_related('detalles__remito')
        q = self.request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(Q(codigo__icontains=q) | Q(chofer__apellido__icontains=q) |
                           Q(camion__patente__icontains=q)).distinct()
        desde, hasta = self.request.GET.get('desde'), self.request.GET.get('hasta')
        if desde:
            qs = qs.filter(fecha__gte=desde)
        if hasta:
            qs = qs.filter(fecha__lte=hasta)
        orden = self.request.GET.get('orden', '')
        clave = orden.removeprefix('-')
        if clave in self.ordenes:
            signo = '-' if orden.startswith('-') else ''
            qs = qs.order_by(*[signo + campo for campo in self.ordenes[clave][1]])
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(q=self.request.GET.get('q', ''), desde=self.request.GET.get('desde', ''),
                   hasta=self.request.GET.get('hasta', ''))
        # Encabezados: (etiqueta, orden al hacer clic, flecha del orden actual)
        orden = self.request.GET.get('orden', '')
        ctx['encabezados'] = [
            (etiqueta, f'-{clave}' if orden == clave else clave,
             {clave: 'bi-caret-up-fill', f'-{clave}': 'bi-caret-down-fill'}.get(orden, ''))
            for clave, (etiqueta, _) in self.ordenes.items()]
        return ctx


class HojaRutaFormMixin(ABMMixin):
    model = HojaRuta
    form_class = HojaRutaForm
    template_name = 'logistica_app/hoja_ruta_form.html'
    titulo = 'Hoja de ruta'
    url_base = 'hoja_ruta'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if 'formset' not in ctx:
            ctx['formset'] = DetalleFormSet(instance=self.object)
        # Mapa remito -> cliente para filtrar el combo de remitos en el navegador
        ctx['remito_cliente'] = {r.pk: r.cliente_id for r in Remito.objects.only('id', 'cliente_id')}
        return ctx

    def post(self, request, *args, **kwargs):
        self.object = self.get_object() if kwargs.get('pk') else None
        form = self.get_form()
        formset = DetalleFormSet(request.POST, instance=self.object)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                self.object = form.save()
                formset.instance = self.object
                formset.save()
            messages.success(request, f'Hoja de ruta {self.object.codigo} guardada.')
            return redirect('hoja_ruta_detalle', pk=self.object.pk)
        return self.render_to_response(self.get_context_data(form=form, formset=formset))


class HojaRutaAlta(HojaRutaFormMixin, CreateView):
    pass


class HojaRutaModificacion(HojaRutaFormMixin, UpdateView):
    pass


# El listado imprime el detalle cargándolo en un iframe oculto
@method_decorator(xframe_options_sameorigin, name='dispatch')
class HojaRutaDetalleView(LoginRequiredMixin, DetailView):
    model = HojaRuta
    template_name = 'logistica_app/hoja_ruta_detalle.html'

    def get_queryset(self):
        return HojaRuta.objects.select_related('chofer', 'camion')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['detalles'] = self.object.detalles.select_related('cliente', 'remito')
        return ctx


class HojaRutaBaja(BajaView):
    model = HojaRuta
    titulo = 'Hojas de ruta'
    url_base = 'hoja_ruta'
    success_url = reverse_lazy('hoja_ruta_lista')
