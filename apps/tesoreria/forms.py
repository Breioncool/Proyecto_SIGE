from django import forms
from apps.tesoreria.models import ReciboIngreso, Egreso

class ReciboIngresoForm(forms.ModelForm):
    class Meta:
        model = ReciboIngreso
        fields = ['filial', 'miembro', 'concepto', 'monto', 'fecha_emision']
        widgets = {
            'filial': forms.Select(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2'}),
            'miembro': forms.Select(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2'}),
            'concepto': forms.Select(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2'}),
            'monto': forms.NumberInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 text-right', 'step': '0.01'}),
            'fecha_emision': forms.DateInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2', 'type': 'date'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        filial = cleaned_data.get('filial')
        miembro = cleaned_data.get('miembro')

        if miembro:
            if miembro.estado != 'ACTIVO':
                self.add_error('miembro', 'No se puede asociar un recibo a un miembro que no esté ACTIVO.')
            if filial and miembro.filial != filial:
                self.add_error('miembro', 'El miembro debe pertenecer a la misma filial del recibo.')

        return cleaned_data

class EgresoForm(forms.ModelForm):
    class Meta:
        model = Egreso
        fields = ['filial', 'categoria', 'descripcion', 'monto', 'fecha_gasto', 'numero_comprobante']
        widgets = {
            'filial': forms.Select(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2'}),
            'categoria': forms.Select(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2'}),
            'descripcion': forms.TextInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2'}),
            'monto': forms.NumberInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 text-right', 'step': '0.01'}),
            'fecha_gasto': forms.DateInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2', 'type': 'date'}),
            'numero_comprobante': forms.TextInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2'}),
        }

class AnularMovimientoForm(forms.Form):
    motivo_anulacion = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2', 'rows': 3}),
        required=True,
        label='Motivo de anulación'
    )
