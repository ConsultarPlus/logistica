from django import forms
from django.db.models import Q
from django.forms import inlineformset_factory
from django.utils.text import capfirst

from .models import Camion, Chofer, Cliente, HojaRuta, HojaRutaDetalle, Remito


class BootstrapMixin:
    """Agrega las clases de Bootstrap a todos los widgets."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            if isinstance(field.widget, forms.CheckboxInput):
                css = 'form-check-input'
            field.widget.attrs.setdefault('class', css)


class CodigoAutomaticoMixin:
    """Muestra el código automático como primer campo, sin permitir modificarlo."""
    campo_codigo = 'codigo'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        nombre = self.campo_codigo
        self.fields[nombre] = forms.CharField(
            label=capfirst(self._meta.model._meta.get_field(nombre).verbose_name),
            initial=getattr(self.instance, nombre) if self.instance.pk else 'Automático',
            disabled=True, required=False)
        self.order_fields([nombre])


class ClienteForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ['codigo', 'descripcion']


class ChoferForm(BootstrapMixin, CodigoAutomaticoMixin, forms.ModelForm):
    class Meta:
        model = Chofer
        fields = ['nombre', 'apellido', 'fecha_nacimiento', 'dni',
                  'domicilio', 'cuit', 'observaciones']
        widgets = {
            'fecha_nacimiento': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'observaciones': forms.Textarea(attrs={'rows': 3}),
        }


class CamionForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Camion
        fields = ['codigo_interno', 'marca', 'modelo', 'patente', 'observaciones']
        widgets = {'observaciones': forms.Textarea(attrs={'rows': 3})}


class RemitoForm(BootstrapMixin, CodigoAutomaticoMixin, forms.ModelForm):
    campo_codigo = 'codigo_interno'

    class Meta:
        model = Remito
        fields = ['cliente', 'numero_cliente', 'cantidad_bultos',
                  'origen', 'destino_localidad', 'destino_domicilio']


class HojaRutaForm(BootstrapMixin, CodigoAutomaticoMixin, forms.ModelForm):
    class Meta:
        model = HojaRuta
        fields = ['chofer', 'camion', 'fecha', 'estado', 'km_recorridos']
        widgets = {'fecha': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}


class HojaRutaDetalleForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = HojaRutaDetalle
        fields = ['cliente', 'remito']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Sólo remitos que todavía no están en ninguna hoja (más el propio, si se está editando)
        filtro = Q(detalle_hoja__isnull=True)
        if self.instance.pk:
            filtro |= Q(pk=self.instance.remito_id)
        self.fields['remito'].queryset = Remito.objects.select_related('cliente').filter(filtro)
        self.fields['cliente'].widget.attrs['class'] += ' js-cliente'
        self.fields['remito'].widget.attrs['class'] += ' js-remito'


class BaseDetalleFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        remitos = []
        for form in self.forms:
            if not hasattr(form, 'cleaned_data') or form.cleaned_data.get('DELETE'):
                continue
            remito = form.cleaned_data.get('remito')
            if remito:
                if remito in remitos:
                    raise forms.ValidationError(f'El remito {remito.codigo_interno} está cargado más de una vez.')
                remitos.append(remito)


DetalleFormSet = inlineformset_factory(
    HojaRuta, HojaRutaDetalle,
    form=HojaRutaDetalleForm, formset=BaseDetalleFormSet,
    extra=1, can_delete=True,
)
