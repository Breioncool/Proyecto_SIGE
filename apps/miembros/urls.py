from django.urls import path
from apps.miembros import views

urlpatterns = [
    path('', views.lista_miembros, name='lista_miembros'),
    path('crear/', views.alta_miembro, name='alta_miembro'),
    path('reportes/', views.reportes_miembros, name='reportes_miembros'),
    path('verificar-qr/', views.verificar_qr_miembro, name='verificar_qr_miembro'),
    path('<uuid:uuid>/modificar/', views.modificar_miembro, name='modificar_miembro'),
    path('credencial/<uuid:uuid>/', views.credencial_miembro, name='credencial_miembro'),
]
