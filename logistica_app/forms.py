from django import forms
from django.db.models import Q
from django.forms import inlineformset_factory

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


class ClienteForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ['codigo', 'descripcion']


class ChoferForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Chofer
        fields = ['codigo', 'nombre', 'apellido', 'fecha_nacimiento', 'dni',
                  'domicilio', 'cuit', 'observaciones']
        widgets = {
            'fecha_nacimiento': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'observaciones': forms.Textarea(attrs={'rows': 3}),
        }


class CamionForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Camion
        fields = ['marca', 'modelo', 'patente', 'observaciones']
        widgets = {'observaciones': forms.Textarea(attrs={'rows': 3})}


class RemitoForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Remito
        fields = ['codigo_interno', 'cliente', 'numero_cliente', 'cantidad_bultos',
                  'origen', 'destino_localidad', 'destino_domicilio']


class HojaRutaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = HojaRuta
        fields = ['codigo', 'chofer', 'camion', 'fecha']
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
        activos = 0
        for form in self.forms:
            if not hasattr(form, 'cleaned_data') or form.cleaned_data.get('DELETE'):
                continue
            remito = form.cleaned_data.get('remito')
            if remito:
                activos += 1
                if remito in remitos:
                    raise forms.ValidationError(f'El remito {remito.codigo_interno} está cargado más de una vez.')
                remitos.append(remito)
        if activos == 0:
            raise forms.ValidationError('La hoja de ruta debe tener al menos un remito.')


DetalleFormSet = inlineformset_factory(
    HojaRuta, HojaRutaDetalle,
    form=HojaRutaDetalleForm, formset=BaseDetalleFormSet,
    extra=1, can_delete=True,
)
