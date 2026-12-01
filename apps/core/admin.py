from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from apps.core.models import Filial, Rol, Usuario

@admin.register(Filial)
class FilialAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'direccion', 'telefono', 'activa', 'fecha_creacion')
    list_filter = ('activa', 'fecha_creacion')
    search_fields = ('nombre', 'direccion')

@admin.register(Rol)
class RolAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'descripcion')
    search_fields = ('nombre',)

@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'rol', 'filial', 'is_staff')
    list_filter = ('is_staff', 'is_superuser', 'is_active', 'rol', 'filial')
    search_fields = ('username', 'first_name', 'last_name', 'email')
    
    # Añadir los campos personalizados al fieldset del admin de usuario
    fieldsets = UserAdmin.fieldsets + (
        ('Información Institucional', {'fields': ('rol', 'filial')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Información Institucional', {'fields': ('rol', 'filial')}),
    )
