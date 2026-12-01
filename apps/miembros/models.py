import uuid
from django.db import models
from django.core.exceptions import ValidationError

class Miembro(models.Model):
    ESTADO_CHOICES = [
        ('ACTIVO', 'Activo'),
        ('INACTIVO', 'Inactivo'),
        ('FALLECIDO', 'Fallecido'),
    ]

    uuid = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    filial = models.ForeignKey('core.Filial', on_delete=models.PROTECT)
    dni = models.CharField(max_length=20, unique=True)
    nombres = models.CharField(max_length=255)
    apellidos = models.CharField(max_length=255)
    correo_electronico = models.EmailField(null=True, blank=True)
    telefono = models.CharField(max_length=255, null=True, blank=True)
    direccion = models.CharField(max_length=255, null=True, blank=True)
    es_comision_directiva = models.BooleanField(default=False)
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='ACTIVO')
    fecha_alta = models.DateField(auto_now_add=True)
    fecha_baja = models.DateField(null=True, blank=True)

    def delete(self, *args, **kwargs):
        raise ValidationError("No se puede eliminar físicamente un miembro. Modifique su estado a INACTIVO o FALLECIDO.")

    def __str__(self):
        return f"{self.nombres} {self.apellidos} ({self.dni})"

    class Meta:
        db_table = 'miembros'
        verbose_name = 'Miembro'
        verbose_name_plural = 'Miembros'
