from django import forms
from django.db.models import Q
from apps.core.models import Filial, Usuario
from apps.eventos.models import Asistencia, Evento, RecordatorioEvento
from apps.eventos.services import calcular_fecha_sugerida_recordatorio

INPUT_CLASSES = (
    'w-full border border-zinc-200 rounded-lg p-2 text-sm '
    'focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none bg-white'
)
CHECKBOX_CLASSES = 'h-4 w-4 text-zinc-900 focus:ring-zinc-900 border-zinc-300 rounded'
DATETIME_FORMATS = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']


class EventoForm(forms.ModelForm):
    fecha_inicio = forms.DateTimeField(
        label='Fecha y hora de inicio',
        input_formats=DATETIME_FORMATS,
        widget=forms.DateTimeInput(
            format='%Y-%m-%dT%H:%M',
            attrs={'type': 'datetime-local', 'class': INPUT_CLASSES},
        ),
    )
    fecha_fin = forms.DateTimeField(
        label='Fecha y hora de finalización (opcional)',
        required=False,
        input_formats=DATETIME_FORMATS,
        widget=forms.DateTimeInput(
            format='%Y-%m-%dT%H:%M',
            attrs={'type': 'datetime-local', 'class': INPUT_CLASSES},
        ),
    )

    class Meta:
        model = Evento
        fields = [
            'nombre',
            'descripcion',
            'fecha_inicio',
            'fecha_fin',
            'filial',
            'responsable',
            'estado',
        ]
        labels = {
            'nombre': 'Nombre del evento',
            'descripcion': 'Descripción',
            'filial': 'Filial asociada',
            'responsable': 'Responsable',
            'estado': 'Estado del evento',
        }
        widgets = {
            'nombre': forms.TextInput(attrs={
                'class': INPUT_CLASSES,
                'placeholder': 'Ej: Asamblea Anual Ordinaria / Culto Especial',
            }),
            'descripcion': forms.Textarea(attrs={
                'class': INPUT_CLASSES,
                'rows': 3,
                'placeholder': 'Detalle relevante, temario o indicaciones para los asistentes...',
            }),
            'filial': forms.Select(attrs={'class': INPUT_CLASSES}),
            'responsable': forms.Select(attrs={'class': INPUT_CLASSES}),
            'estado': forms.Select(attrs={'class': INPUT_CLASSES}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['filial'].queryset = Filial.objects.filter(
                Q(activa=True) | Q(pk=self.instance.filial_id)
            ).order_by('nombre')
            self.fields['responsable'].queryset = Usuario.objects.filter(
                Q(is_active=True) | Q(pk=self.instance.responsable_id)
            ).order_by('username')
        else:
            self.fields['filial'].queryset = Filial.objects.filter(activa=True).order_by('nombre')
            self.fields['responsable'].queryset = Usuario.objects.filter(is_active=True).order_by('username')

    def clean(self):
        cleaned_data = super().clean()
        inicio = cleaned_data.get('fecha_inicio')
        fin = cleaned_data.get('fecha_fin')
        if inicio and fin and fin < inicio:
            self.add_error(
                'fecha_fin',
                'La fecha y hora de finalización no puede ser anterior al inicio del evento.',
            )
        return cleaned_data


class CancelarEventoForm(forms.Form):
    motivo_cancelacion = forms.CharField(
        label='Motivo de cancelación',
        required=True,
        widget=forms.Textarea(attrs={
            'class': INPUT_CLASSES,
            'rows': 3,
            'placeholder': 'Indique el motivo institucional de la cancelación...',
        }),
    )


class ConfigurarRecordatorioForm(forms.ModelForm):
    fecha_programada = forms.DateTimeField(
        label='Fecha y hora programada (opcional)',
        required=False,
        input_formats=DATETIME_FORMATS,
        widget=forms.DateTimeInput(
            format='%Y-%m-%dT%H:%M',
            attrs={'type': 'datetime-local', 'class': INPUT_CLASSES},
        ),
        help_text='Si se deja en blanco, se calculará automáticamente según el tipo de recordatorio.',
    )
    enviar_ahora = forms.BooleanField(
        label='Procesar y enviar inmediatamente al guardar',
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={'class': CHECKBOX_CLASSES}),
    )

    class Meta:
        model = RecordatorioEvento
        fields = ['tipo_recordatorio', 'fecha_programada', 'mensaje_adicional']
        labels = {
            'tipo_recordatorio': 'Tipo de recordatorio',
            'mensaje_adicional': 'Nota o indicación adicional (opcional)',
        }
        widgets = {
            'tipo_recordatorio': forms.Select(attrs={'class': INPUT_CLASSES}),
            'mensaje_adicional': forms.Textarea(attrs={
                'class': INPUT_CLASSES,
                'rows': 2,
                'placeholder': 'Ej: Se solicita puntualidad y concurrir con credencial.',
            }),
        }

    def __init__(self, *args, **kwargs):
        self.evento = kwargs.pop('evento', None)
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        tipo = cleaned_data.get('tipo_recordatorio')
        fecha_prog = cleaned_data.get('fecha_programada')

        if self.evento and tipo:
            if RecordatorioEvento.objects.filter(evento=self.evento, tipo_recordatorio=tipo).exists():
                self.add_error(
                    'tipo_recordatorio',
                    'Ya existe un recordatorio de este tipo configurado para este evento.',
                )
            if not fecha_prog:
                cleaned_data['fecha_programada'] = calcular_fecha_sugerida_recordatorio(
                    self.evento, tipo
                )
        return cleaned_data


class RegistrarVisitanteForm(forms.Form):
    visitante_nombres = forms.CharField(
        label='Nombre(s)',
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': INPUT_CLASSES,
            'placeholder': 'Ej: María Elena',
        }),
    )
    visitante_apellidos = forms.CharField(
        label='Apellido(s)',
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': INPUT_CLASSES,
            'placeholder': 'Ej: Fernández',
        }),
    )
    estado = forms.ChoiceField(
        label='Estado',
        choices=[('PRESENTE', 'Presente'), ('TARDE', 'Tarde')],
        initial='PRESENTE',
        widget=forms.Select(attrs={'class': INPUT_CLASSES}),
    )
    observacion = forms.CharField(
        label='Observación (opcional)',
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={
            'class': INPUT_CLASSES,
            'placeholder': 'Ej: Invitado/a de miembro, primera visita...',
        }),
    )

    def clean_visitante_nombres(self):
        val = (self.cleaned_data.get('visitante_nombres') or '').strip()
        if not val:
            raise forms.ValidationError('Ingrese el nombre del visitante.')
        return val

    def clean_visitante_apellidos(self):
        val = (self.cleaned_data.get('visitante_apellidos') or '').strip()
        if not val:
            raise forms.ValidationError('Ingrese el apellido del visitante.')
        return val
