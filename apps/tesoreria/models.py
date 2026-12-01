from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError

class ReciboIngreso(models.Model):
    CONCEPTO_CHOICES = [
        ('DIEZMO', 'Diezmo'),
        ('OFRENDA', 'Ofrenda'),
        ('DONACION', 'Donación'),
        ('OTRO', 'Otro'),
    ]
    ESTADO_CHOICES = [
        ('EMITIDO', 'Emitido'),
        ('ANULADO', 'Anulado'),
    ]

    filial = models.ForeignKey('core.Filial', on_delete=models.PROTECT)
    numero_recibo = models.IntegerField()
    miembro = models.ForeignKey('miembros.Miembro', on_delete=models.PROTECT, null=True, blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    concepto = models.CharField(max_length=20, choices=CONCEPTO_CHOICES)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    fecha_emision = models.DateField()
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='EMITIDO')
    motivo_anulacion = models.TextField(null=True, blank=True)
    fecha_anulacion = models.DateField(null=True, blank=True)

    def delete(self, *args, **kwargs):
        raise ValidationError("Prohibido el borrado físico de los recibos de ingreso. Proceda con anulación.")

    class Meta:
        db_table = 'recibos_ingreso'
        verbose_name = 'Recibo de Ingreso'
        verbose_name_plural = 'Recibos de Ingreso'
        constraints = [
            models.UniqueConstraint(fields=['filial', 'numero_recibo'], name='unique_numero_recibo_por_filial')
        ]

class Egreso(models.Model):
    CATEGORIA_CHOICES = [
        ('SERVICIOS', 'Servicios'),
        ('MANTENIMIENTO', 'Mantenimiento'),
        ('AYUDA_SOCIAL', 'Ayuda Social'),
        ('ADMINISTRACION', 'Administración'),
        ('OTRO', 'Otro'),
    ]
    ESTADO_CHOICES = [
        ('REGISTRADO', 'Registrado'),
        ('ANULADO', 'Anulado'),
    ]

    filial = models.ForeignKey('core.Filial', on_delete=models.PROTECT)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    categoria = models.CharField(max_length=20, choices=CATEGORIA_CHOICES)
    descripcion = models.CharField(max_length=255)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    fecha_gasto = models.DateField()
    numero_comprobante = models.CharField(max_length=100, null=True, blank=True)
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='REGISTRADO')
    motivo_anulacion = models.TextField(null=True, blank=True)
    fecha_anulacion = models.DateField(null=True, blank=True)

    def delete(self, *args, **kwargs):
        raise ValidationError("Prohibido el borrado físico de los egresos. Proceda con anulación.")

    class Meta:
        db_table = 'egresos'
        verbose_name = 'Egreso'
        verbose_name_plural = 'Egresos'
