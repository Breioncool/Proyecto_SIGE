from django.contrib import admin
from apps.eventos.models import Evento, Asistencia, RecordatorioEvento, EnvioRecordatorio


@admin.register(Evento)
class EventoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'filial', 'fecha_inicio', 'fecha_fin', 'responsable', 'estado')
    list_filter = ('estado', 'filial', 'fecha_inicio')
    search_fields = ('nombre', 'descripcion')


@admin.register(Asistencia)
class AsistenciaAdmin(admin.ModelAdmin):
    list_display = (
        'evento',
        'nombre_completo',
        'tipo_asistente',
        'filial_origen',
        'estado',
        'metodo_registro',
        'registrado_por',
        'fecha_registro',
    )
    list_filter = ('tipo_asistente', 'estado', 'metodo_registro', 'evento__filial')
    search_fields = (
        'miembro__nombres',
        'miembro__apellidos',
        'miembro__dni',
        'visitante_nombres',
        'visitante_apellidos',
        'evento__nombre',
    )


@admin.register(RecordatorioEvento)
class RecordatorioEventoAdmin(admin.ModelAdmin):
    list_display = ('evento', 'tipo_recordatorio', 'fecha_programada', 'estado', 'enviados_exitosos', 'total_errores')
    list_filter = ('estado', 'tipo_recordatorio')


@admin.register(EnvioRecordatorio)
class EnvioRecordatorioAdmin(admin.ModelAdmin):
    list_display = ('recordatorio', 'miembro', 'correo_destino', 'estado', 'fecha_envio')
    list_filter = ('estado',)
