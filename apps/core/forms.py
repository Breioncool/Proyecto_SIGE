from django import forms
from django.contrib.auth.forms import PasswordChangeForm
from apps.core.models import Usuario, Filial, Rol

INPUT_CLASSES = 'w-full border border-zinc-200 rounded-lg p-2 text-sm focus:ring-1 focus:ring-zinc-900 focus:border-zinc-900 outline-none'
CHECKBOX_CLASSES = 'h-4 w-4 text-zinc-900 focus:ring-zinc-900 border-zinc-300 rounded'


class PerfilUsuarioForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ['username', 'first_name', 'last_name', 'email']
        labels = {
            'username': 'Nombre de usuario',
            'first_name': 'Nombres',
            'last_name': 'Apellidos',
            'email': 'Correo electrónico',
        }
        widgets = {
            'username': forms.TextInput(attrs={'class': INPUT_CLASSES}),
            'first_name': forms.TextInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'Ej: Juan'}),
            'last_name': forms.TextInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'Ej: Pérez'}),
            'email': forms.EmailInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'correo@ejemplo.com'}),
        }


class CambiarPasswordForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['old_password'].label = 'Contraseña actual'
        self.fields['new_password1'].label = 'Nueva contraseña'
        self.fields['new_password2'].label = 'Confirmar nueva contraseña'
        for field in self.fields.values():
            field.widget.attrs.update({'class': INPUT_CLASSES})


class FilialForm(forms.ModelForm):
    class Meta:
        model = Filial
        fields = ['nombre', 'direccion', 'telefono', 'correo_electronico', 'activa']
        labels = {
            'nombre': 'Nombre de la Filial',
            'direccion': 'Dirección física',
            'telefono': 'Teléfono de contacto',
            'correo_electronico': 'Correo electrónico institucional',
            'activa': 'Filial activa y operativa',
        }
        widgets = {
            'nombre': forms.TextInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'Ej: Filial Central'}),
            'direccion': forms.TextInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'Ej: Av. San Martín 1234'}),
            'telefono': forms.TextInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'Ej: +54 11 4444-5555'}),
            'correo_electronico': forms.EmailInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'filial@sige.org'}),
            'activa': forms.CheckboxInput(attrs={'class': CHECKBOX_CLASSES}),
        }


class UsuarioAdminForm(forms.ModelForm):
    password = forms.CharField(
        label='Contraseña',
        required=False,
        widget=forms.PasswordInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'Ingresar contraseña'}),
        help_text='Obligatoria al crear un usuario. Al editar, déjala en blanco para conservar la actual.'
    )

    class Meta:
        model = Usuario
        fields = ['username', 'first_name', 'last_name', 'email', 'rol', 'filial', 'is_active']
        labels = {
            'username': 'Nombre de usuario',
            'first_name': 'Nombres',
            'last_name': 'Apellidos',
            'email': 'Correo electrónico',
            'rol': 'Rol en el sistema',
            'filial': 'Filial asignada',
            'is_active': 'Usuario activo (puede iniciar sesión)',
        }
        widgets = {
            'username': forms.TextInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'Ej: juan_secretario'}),
            'first_name': forms.TextInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'Nombres'}),
            'last_name': forms.TextInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'Apellidos'}),
            'email': forms.EmailInput(attrs={'class': INPUT_CLASSES, 'placeholder': 'usuario@sige.org'}),
            'rol': forms.Select(attrs={'class': INPUT_CLASSES}),
            'filial': forms.Select(attrs={'class': INPUT_CLASSES}),
            'is_active': forms.CheckboxInput(attrs={'class': CHECKBOX_CLASSES}),
        }

    def clean_password(self):
        password = self.cleaned_data.get('password')
        if not self.instance.pk and not password:
            raise forms.ValidationError('Debes asignar una contraseña para el nuevo usuario.')
        return password

    def save(self, commit=True):
        usuario = super().save(commit=False)
        password = self.cleaned_data.get('password')
        if password:
            usuario.set_password(password)
        # Sincronizar permisos staff si el rol es ADMINISTRADOR
        if usuario.rol and usuario.rol.nombre == 'ADMINISTRADOR':
            usuario.is_staff = True
        else:
            if not usuario.is_superuser:
                usuario.is_staff = False
        if commit:
            usuario.save()
        return usuario
