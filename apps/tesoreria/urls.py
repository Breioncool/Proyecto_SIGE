from django.urls import path
from apps.tesoreria import views

urlpatterns = [
    path('', views.dashboard_tesoreria, name='dashboard_tesoreria'),
    path('reportes/', views.reportes_tesoreria, name='reportes_tesoreria'),
    path('ingresos/emitir/', views.emitir_recibo, name='emitir_recibo'),
    path('ingresos/<int:id>/anular/', views.anular_ingreso, name='anular_ingreso'),
    path('ingresos/<int:id>/imprimir/', views.imprimir_recibo, name='imprimir_recibo'),
    path('egresos/registrar/', views.registrar_egreso, name='registrar_egreso'),
    path('egresos/<int:id>/anular/', views.anular_egreso, name='anular_egreso'),
]
