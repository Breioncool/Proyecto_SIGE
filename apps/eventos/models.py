from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Evento(models.Model):
    ESTADO_CHOICES = [
        ('PROGRAMADO', 'Programado'),
        ('REALIZADO', 'Realizado'),
        ('CANCELADO', 'Cancelado'),
    ]

    nombre = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True)
    fecha_inicio = models.DateTimeField()
    fecha_fin = models.DateTimeField(null=True, blank=True)
    filial = models.ForeignKey(
        'core.Filial',
        on_delete=models.PROTECT,
        related_name='eventos',
    )
    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='eventos_responsable',
    )
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default='PROGRAMADO',
    )
    motivo_cancelacion = models.TextField(blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        if self.fecha_inicio and self.fecha_fin and self.fecha_fin < self.fecha_inicio:
            raise ValidationError({
                'fecha_fin': 'La fecha y hora de finalización no puede ser anterior al inicio del evento.'
            })

    def delete(self, *args, **kwargs):
        raise ValidationError(
            'No se permite eliminar físicamente un evento. Utilice la opción de cancelación.'
        )

    def __str__(self):
        return f"{self.nombre} ({self.filial.nombre})"

    class Meta:
        db_table = 'eventos'
        ordering = ['-fecha_inicio', '-id']
        verbose_name = 'Evento'
        verbose_name_plural = 'Eventos'


class Asistencia(models.Model):
    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente'),
        ('PRESENTE', 'Presente'),
        ('AUSENTE', 'Ausente'),
        ('TARDE', 'Tarde'),
        ('JUSTIFICADO', 'Justificado'),
    ]
    METODO_CHOICES = [
        ('MANUAL', 'Manual'),
        ('QR', 'Código QR'),
    ]
    TIPO_ASISTENTE_CHOICES = [
        ('MIEMBRO_LOCAL', 'Miembro de la filial'),
        ('OTRA_FILIAL', 'Miembro de otra filial'),
        ('VISITANTE', 'Visitante'),
    ]

    evento = models.ForeignKey(
        Evento,
        on_delete=models.PROTECT,
        related_name='asistencias',
    )
    miembro = models.ForeignKey(
        'miembros.Miembro',
        on_delete=models.PROTECT,
        related_name='asistencias',
        null=True,
        blank=True,
    )
    filial_origen = models.ForeignKey(
        'core.Filial',
        on_delete=models.PROTECT,
        related_name='asistencias_origen',
        null=True,
        blank=True,
    )
    tipo_asistente = models.CharField(
        max_length=20,
        choices=TIPO_ASISTENTE_CHOICES,
        default='MIEMBRO_LOCAL',
    )
    visitante_nombres = models.CharField(max_length=150, blank=True)
    visitante_apellidos = models.CharField(max_length=150, blank=True)
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default='PRESENTE',
    )
    metodo_registro = models.CharField(
        max_length=15,
        choices=METODO_CHOICES,
        default='MANUAL',
    )
    observacion = models.CharField(max_length=255, blank=True)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='asistencias_registradas',
    )
    fecha_registro = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    @property
    def nombre_completo(self):
        if self.miembro_id:
            return f"{self.miembro.apellidos}, {self.miembro.nombres}"
        return f"{self.visitante_apellidos}, {self.visitante_nombres}".strip(', ')

    @property
    def identificacion_display(self):
        if self.miembro_id:
            return self.miembro.dni
        return 'VISITANTE'

    @property
    def filial_display(self):
        if self.filial_origen_id:
            return self.filial_origen.nombre
        if self.miembro_id and self.miembro.filial_id:
            return self.miembro.filial.nombre
        return 'Visitante no registrado'

    def clean(self):
        super().clean()
        if self.miembro_id:
            self.filial_origen = self.miembro.filial
            if self.evento_id and self.miembro.filial_id != self.evento.filial_id:
                self.tipo_asistente = 'OTRA_FILIAL'
            else:
                self.tipo_asistente = 'MIEMBRO_LOCAL'
            self.visitante_nombres = ''
            self.visitante_apellidos = ''
        else:
            self.tipo_asistente = 'VISITANTE'
            self.filial_origen = None
            if not (self.visitante_nombres or '').strip() or not (self.visitante_apellidos or '').strip():
                raise ValidationError(
                    'Para registrar un visitante no empadronado se requiere nombre y apellido.'
                )

    def save(self, *args, **kwargs):
        if self.miembro_id:
            self.filial_origen_id = self.miembro.filial_id
            if self.evento_id and self.miembro.filial_id != self.evento.filial_id:
                self.tipo_asistente = 'OTRA_FILIAL'
            else:
                self.tipo_asistente = 'MIEMBRO_LOCAL'
            self.visitante_nombres = ''
            self.visitante_apellidos = ''
        else:
            self.tipo_asistente = 'VISITANTE'
            self.filial_origen = None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nombre_completo} - {self.evento.nombre} ({self.estado})"

    class Meta:
        db_table = 'asistencias'
        verbose_name = 'Asistencia'
        verbose_name_plural = 'Asistencias'
        constraints = [
            models.UniqueConstraint(
                fields=['evento', 'miembro'],
                condition=models.Q(miembro__isnull=False),
                name='unico_miembro_por_evento',
            )
        ]


class RecordatorioEvento(models.Model):
    TIPO_CHOICES = [
        ('CONVOCATORIA', 'Aviso general de convocatoria'),
        ('HORAS_48', 'Recordatorio 48 horas antes'),
        ('HORAS_24', 'Recordatorio 24 horas antes'),
        ('DIA_EVENTO', 'Recordatorio del día del evento'),
    ]
    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente'),
        ('ENVIADO', 'Enviado'),
        ('CON_ERRORES', 'Procesado con errores'),
        ('CANCELADO', 'Cancelado'),
    ]

    evento = models.ForeignKey(
        Evento,
        on_delete=models.PROTECT,
        related_name='recordatorios',
    )
    tipo_recordatorio = models.CharField(max_length=30, choices=TIPO_CHOICES)
    fecha_programada = models.DateTimeField()
    mensaje_adicional = models.TextField(blank=True)
    estado = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default='PENDIENTE',
    )
    total_destinatarios = models.PositiveIntegerField(default=0)
    enviados_exitosos = models.PositiveIntegerField(default=0)
    total_errores = models.PositiveIntegerField(default=0)
    omitidos_sin_correo = models.PositiveIntegerField(default=0)
    detalle_resultado = models.TextField(blank=True)
    fecha_procesamiento = models.DateTimeField(null=True, blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='recordatorios_creados',
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_tipo_recordatorio_display()} - {self.evento.nombre}"

    class Meta:
        db_table = 'recordatorios_evento'
        ordering = ['fecha_programada', '-id']
        verbose_name = 'Recordatorio de Evento'
        verbose_name_plural = 'Recordatorios de Eventos'
        constraints = [
            models.UniqueConstraint(
                fields=['evento', 'tipo_recordatorio'],
                name='unico_tipo_recordatorio_por_evento',
            )
        ]


class EnvioRecordatorio(models.Model):
    ESTADO_CHOICES = [
        ('ENVIADO', 'Enviado'),
        ('ERROR', 'Error'),
    ]

    recordatorio = models.ForeignKey(
        RecordatorioEvento,
        on_delete=models.CASCADE,
        related_name='envios',
    )
    miembro = models.ForeignKey(
        'miembros.Miembro',
        on_delete=models.PROTECT,
        related_name='envios_recordatorio',
    )
    correo_destino = models.EmailField()
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES)
    detalle_error = models.TextField(blank=True)
    fecha_envio = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.correo_destino} ({self.estado})"

    class Meta:
        db_table = 'envios_recordatorio'
        verbose_name = 'Envío de Recordatorio'
        verbose_name_plural = 'Envíos de Recordatorios'
        constraints = [
            models.UniqueConstraint(
                fields=['recordatorio', 'miembro'],
                name='unico_envio_por_recordatorio_y_miembro',
            )
        ]
