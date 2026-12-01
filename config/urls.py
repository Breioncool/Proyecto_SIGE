from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views
from apps.core.views import (
    dashboard_general,
    mi_perfil,
    panel_administracion,
    crear_filial,
    editar_filial,
    crear_usuario,
    editar_usuario,
)

urlpatterns = [
    path('', dashboard_general, name='dashboard_general'),
    path('perfil/', mi_perfil, name='mi_perfil'),
    path('administracion/', panel_administracion, name='panel_administracion'),
    path('administracion/filiales/crear/', crear_filial, name='crear_filial'),
    path('administracion/filiales/<int:id>/editar/', editar_filial, name='editar_filial'),
    path('administracion/usuarios/crear/', crear_usuario, name='crear_usuario'),
    path('administracion/usuarios/<int:id>/editar/', editar_usuario, name='editar_usuario'),
    path('login/', auth_views.LoginView.as_view(template_name='core/login.html', redirect_authenticated_user=True), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),
    path('admin/', admin.site.urls),
    path('miembros/', include('apps.miembros.urls')),
    path('tesoreria/', include('apps.tesoreria.urls')),
    path('eventos/', include('apps.eventos.urls')),
]
