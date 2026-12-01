from django.core.exceptions import PermissionDenied
from functools import wraps

def rol_requerido(roles_permitidos):
    """
    Decorador genérico para validar que el usuario tenga uno de los roles permitidos.
    Si no lo tiene, lanza PermissionDenied (403) que renderiza templates/403.html con la alerta.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                from django.contrib.auth.views import redirect_to_login
                return redirect_to_login(request.get_full_path())
            
            # Si es superuser de Django, lo dejamos pasar siempre como admin supremo
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)
                
            if not request.user.rol or request.user.rol.nombre not in roles_permitidos:
                raise PermissionDenied("No tienes permisos con tu rol actual para acceder a este módulo o realizar esta acción.")
                
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator


class AdminRoleRestrictionMiddleware:
    """
    Bloquea el acceso a /admin/ con alerta 403 si un usuario autenticado no tiene el rol ADMINISTRADOR.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith('/admin/') and request.user.is_authenticated:
            es_admin = request.user.is_superuser or (
                getattr(request.user, 'rol_id', None) and request.user.rol.nombre == 'ADMINISTRADOR'
            )
            if not es_admin:
                raise PermissionDenied("Solo los usuarios con rol ADMINISTRADOR pueden acceder al panel de administración.")
        return self.get_response(request)


def acceso_lectura_miembros(view_func):
    return rol_requerido(['ADMINISTRADOR', 'SECRETARIO', 'PASTOR'])(view_func)

def acceso_escritura_miembros(view_func):
    return rol_requerido(['ADMINISTRADOR', 'SECRETARIO'])(view_func)

def acceso_lectura_tesoreria(view_func):
    return rol_requerido(['ADMINISTRADOR', 'TESORERO', 'PASTOR'])(view_func)

def acceso_escritura_tesoreria(view_func):
    return rol_requerido(['ADMINISTRADOR', 'TESORERO'])(view_func)

def acceso_dashboard_global(view_func):
    return rol_requerido(['ADMINISTRADOR', 'SECRETARIO', 'TESORERO', 'PASTOR'])(view_func)

def acceso_administrador(view_func):
    return rol_requerido(['ADMINISTRADOR'])(view_func)

def acceso_lectura_eventos(view_func):
    return rol_requerido(['ADMINISTRADOR', 'SECRETARIO', 'PASTOR'])(view_func)

def acceso_escritura_eventos(view_func):
    return rol_requerido(['ADMINISTRADOR', 'SECRETARIO'])(view_func)
