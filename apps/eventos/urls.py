from django.urls import path
from apps.eventos import views

urlpatterns = [
    path('', views.lista_eventos, name='lista_eventos'),
    path('crear/', views.crear_evento, name='crear_evento'),
    path('historial/', views.historial_asistencia, name='historial_asistencia'),
    path('historial/miembro/<uuid:uuid>/', views.historial_miembro, name='historial_asistencia_miembro'),
    path('reportes/', views.reportes_eventos, name='reportes_eventos'),
    path('<int:id>/', views.detalle_evento, name='detalle_evento'),
    path('<int:id>/editar/', views.editar_evento, name='editar_evento'),
    path('<int:id>/cancelar/', views.cancelar_evento, name='cancelar_evento'),
    path('<int:id>/asistencia/manual/', views.asistencia_manual, name='asistencia_manual'),
    path('<int:id>/asistencia/buscar-miembros/', views.buscar_miembros_asistencia, name='buscar_miembros_asistencia'),
    path('<int:id>/asistencia/qr/', views.asistencia_qr, name='asistencia_qr'),
    path('<int:id>/recordatorios/', views.recordatorios_evento, name='recordatorios_evento'),
]
