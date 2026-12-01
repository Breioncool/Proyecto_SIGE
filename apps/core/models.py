from django.db import models
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.utils import timezone


class Rol(models.Model):
    nombre = models.CharField(max_length=50, unique=True)
    descripcion = models.TextField(blank=True)

    def __str__(self):
        return self.nombre

    class Meta:
        db_table = 'roles'
        verbose_name = 'Rol'
        verbose_name_plural = 'Roles'


class Filial(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    direccion = models.CharField(max_length=255, blank=True)
    telefono = models.CharField(max_length=50, blank=True)
    correo_electronico = models.EmailField(blank=True)
    activa = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.nombre

    class Meta:
        db_table = 'filiales'
        verbose_name = 'Filial'
        verbose_name_plural = 'Filiales'


class Usuario(AbstractUser):
    username_validator = UnicodeUsernameValidator()

    password = models.CharField('contraseña', max_length=128, db_column='contrasena')
    last_login = models.DateTimeField('último acceso', blank=True, null=True, db_column='ultimo_acceso')
    is_superuser = models.BooleanField(
        'es superusuario',
        default=False,
        db_column='es_superusuario',
        help_text='Indica que este usuario posee todos los permisos sin asignarlos explícitamente.',
    )
    username = models.CharField(
        'nombre de usuario',
        max_length=150,
        unique=True,
        db_column='nombre_usuario',
        help_text='Obligatorio. 150 caracteres o menos. Solo letras, dígitos y @/./+/-/_',
        validators=[username_validator],
        error_messages={'unique': 'Ya existe un usuario con ese nombre de usuario.'},
    )
    first_name = models.CharField('nombres', max_length=150, blank=True, db_column='nombres')
    last_name = models.CharField('apellidos', max_length=150, blank=True, db_column='apellidos')
    email = models.EmailField('correo electrónico', blank=True, db_column='correo_electronico')
    is_staff = models.BooleanField(
        'es personal',
        default=False,
        db_column='es_personal',
        help_text='Indica si el usuario puede acceder al sitio de administración.',
    )
    is_active = models.BooleanField(
        'activo',
        default=True,
        db_column='activo',
        help_text='Indica si este usuario debe ser tratado como activo.',
    )
    date_joined = models.DateTimeField('fecha de registro', default=timezone.now, db_column='fecha_registro')

    rol = models.ForeignKey(Rol, on_delete=models.PROTECT)
    filial = models.ForeignKey(Filial, on_delete=models.PROTECT, null=True, blank=True)

    def __str__(self):
        return self.username

    class Meta:
        db_table = 'usuarios'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'
