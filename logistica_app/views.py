from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.forms import Form
from django.db.models import ProtectedError, Q
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import (CreateView, DeleteView, DetailView, ListView,
                                  TemplateView, UpdateView)

from .forms import (CamionForm, ChoferForm, ClienteForm, DetalleFormSet,
                    HojaRutaForm, RemitoForm)
from .models import Camion, Chofer, Cliente, HojaRuta, Remito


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
        ctx['totales'] = {
            'Clientes': Cliente.objects.count(),
            'Choferes': Chofer.objects.count(),
            'Camiones': Camion.objects.count(),
            'Remitos': Remito.objects.count(),
            'Remitos sin asignar': Remito.objects.filter(detalle_hoja__isnull=True).count(),
            'Hojas de ruta': HojaRuta.objects.count(),
        }
        ctx['ultimas_hojas'] = HojaRuta.objects.select_related('chofer', 'camion')[:5]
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
        return super().get_queryset().select_related('cliente', 'detalle_hoja__hoja_ruta')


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
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(q=self.request.GET.get('q', ''), desde=self.request.GET.get('desde', ''),
                   hasta=self.request.GET.get('hasta', ''))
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
