from django import forms
from apps.miembros.models import Miembro

class MiembroForm(forms.ModelForm):
    class Meta:
        model = Miembro
        fields = ['filial', 'dni', 'nombres', 'apellidos', 'correo_electronico', 'telefono', 'direccion', 'es_comision_directiva', 'estado']
        widgets = {
            'filial': forms.Select(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none'}),
            'dni': forms.TextInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none'}),
            'nombres': forms.TextInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none'}),
            'apellidos': forms.TextInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none'}),
            'correo_electronico': forms.EmailInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none'}),
            'telefono': forms.TextInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none'}),
            'direccion': forms.TextInput(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none'}),
            'es_comision_directiva': forms.CheckboxInput(attrs={'class': 'h-4 w-4 text-zinc-900 focus:ring-zinc-900 border-zinc-300 rounded'}),
            'estado': forms.Select(attrs={'class': 'w-full border border-zinc-200 rounded-lg p-2 focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none'}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        # Si ya es fallecido y no es administrador, bloqueamos todos los campos
        if self.instance and self.instance.pk and self.instance.estado == 'FALLECIDO':
            if not self.user or self.user.rol.nombre != 'ADMINISTRADOR':
                for field in self.fields:
                    self.fields[field].disabled = True
            else:
                # Si es administrador, deshabilitamos todo MENOS el estado
                for field in self.fields:
                    if field != 'estado':
                        self.fields[field].disabled = True

    def clean(self):
        cleaned_data = super().clean()
        estado = cleaned_data.get('estado')
        es_comision = cleaned_data.get('es_comision_directiva')

        if es_comision and estado != 'ACTIVO':
            self.add_error('es_comision_directiva', 'Solo un miembro ACTIVO puede pertenecer a la Comisión Directiva.')

        # Validación RN-004: Solo administrador puede revertir estado FALLECIDO
        if self.instance and self.instance.pk and self.instance.estado == 'FALLECIDO':
            if estado != 'FALLECIDO':
                if not self.user or self.user.rol.nombre != 'ADMINISTRADOR':
                    self.add_error('estado', 'Solo un ADMINISTRADOR puede revertir el estado de un miembro FALLECIDO.')
                    
        return cleaned_data
