from decimal import Decimal
from django.db.models import Sum, Count
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from apps.core.models import Filial, Usuario, Rol
from apps.core.forms import PerfilUsuarioForm, CambiarPasswordForm, FilialForm, UsuarioAdminForm
from apps.miembros.models import Miembro
from apps.tesoreria.models import ReciboIngreso, Egreso
from apps.tesoreria.services import calcular_saldo_operativo
from apps.core.permissions import acceso_dashboard_global, acceso_administrador


@acceso_dashboard_global
def dashboard_general(request):
    filial = getattr(request.user, 'filial', None) or Filial.objects.first()

    if not filial:
        return render(request, 'core/dashboard.html', {
            'error': 'No hay filiales configuradas.',
            'rol': request.user.rol.nombre if getattr(request.user, 'rol_id', None) else 'ADMINISTRADOR'
        })

    rol_nombre = request.user.rol.nombre if getattr(request.user, 'rol_id', None) else (
        'ADMINISTRADOR' if request.user.is_superuser else 'NINGUNO'
    )

    # Métricas de Membresía
    qs_miembros = Miembro.objects.filter(filial=filial)
    miembros_activos = qs_miembros.filter(estado='ACTIVO').count()
    miembros_inactivos = qs_miembros.filter(estado='INACTIVO').count()
    miembros_fallecidos = qs_miembros.filter(estado='FALLECIDO').count()
    total_miembros = qs_miembros.count()
    miembros_comision = qs_miembros.filter(estado='ACTIVO', es_comision_directiva=True).count()
    ultimos_miembros = qs_miembros.order_by('-fecha_alta', '-id')[:5]

    # Métricas de Tesorería
    saldo_operativo = calcular_saldo_operativo(filial)
    qs_ingresos_emitidos = ReciboIngreso.objects.filter(filial=filial, estado='EMITIDO')
    qs_egresos_registrados = Egreso.objects.filter(filial=filial, estado='REGISTRADO')

    total_ingresos = qs_ingresos_emitidos.aggregate(total=Sum('monto'))['total'] or Decimal('0.00')
    cantidad_ingresos = qs_ingresos_emitidos.count()
    total_egresos = qs_egresos_registrados.aggregate(total=Sum('monto'))['total'] or Decimal('0.00')
    cantidad_egresos = qs_egresos_registrados.count()

    ultimos_ingresos = ReciboIngreso.objects.filter(filial=filial).order_by('-fecha_emision', '-id')[:5]
    ultimos_egresos = Egreso.objects.filter(filial=filial).order_by('-fecha_gasto', '-id')[:5]

    # Métricas de Administración
    total_filiales = Filial.objects.count()
    filiales_activas = Filial.objects.filter(activa=True).count()
    total_usuarios = Usuario.objects.count()
    usuarios_activos = Usuario.objects.filter(is_active=True).count()

    context = {
        'filial': filial,
        'rol': rol_nombre,
        # Membresía
        'miembros_activos': miembros_activos,
        'miembros_inactivos': miembros_inactivos,
        'miembros_fallecidos': miembros_fallecidos,
        'total_miembros': total_miembros,
        'miembros_comision': miembros_comision,
        'ultimos_miembros': ultimos_miembros,
        # Tesorería
        'saldo_operativo': saldo_operativo,
        'total_ingresos': total_ingresos,
        'cantidad_ingresos': cantidad_ingresos,
        'total_egresos': total_egresos,
        'cantidad_egresos': cantidad_egresos,
        'ultimos_ingresos': ultimos_ingresos,
        'ultimos_egresos': ultimos_egresos,
        # Administración
        'total_filiales': total_filiales,
        'filiales_activas': filiales_activas,
        'total_usuarios': total_usuarios,
        'usuarios_activos': usuarios_activos,
    }

    return render(request, 'core/dashboard.html', context)


@login_required
def mi_perfil(request):
    perfil_form = PerfilUsuarioForm(instance=request.user)
    password_form = CambiarPasswordForm(user=request.user)

    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'actualizar_datos':
            perfil_form = PerfilUsuarioForm(request.POST, instance=request.user)
            if perfil_form.is_valid():
                perfil_form.save()
                messages.success(request, 'Tus datos personales han sido actualizados correctamente.')
                return redirect('mi_perfil')
        elif accion == 'cambiar_password':
            password_form = CambiarPasswordForm(user=request.user, data=request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Tu contraseña ha sido actualizada exitosamente.')
                return redirect('mi_perfil')

    return render(request, 'core/perfil.html', {
        'perfil_form': perfil_form,
        'password_form': password_form,
    })


@acceso_administrador
def panel_administracion(request):
    filiales = Filial.objects.annotate(num_miembros=Count('miembro')).order_by('nombre')
    usuarios = Usuario.objects.select_related('rol', 'filial').order_by('username')
    roles = Rol.objects.annotate(num_usuarios=Count('usuario')).order_by('nombre')

    return render(request, 'core/administracion/panel.html', {
        'filiales': filiales,
        'usuarios': usuarios,
        'roles': roles,
        'total_filiales': filiales.count(),
        'filiales_activas': filiales.filter(activa=True).count(),
        'total_usuarios': usuarios.count(),
        'usuarios_activos': usuarios.filter(is_active=True).count(),
    })


@acceso_administrador
def crear_filial(request):
    if request.method == 'POST':
        form = FilialForm(request.POST)
        if form.is_valid():
            filial = form.save()
            messages.success(request, f'Filial "{filial.nombre}" creada exitosamente.')
            return redirect('panel_administracion')
    else:
        form = FilialForm()

    return render(request, 'core/administracion/filial_form.html', {
        'form': form,
        'titulo': 'Nueva Filial',
        'subtitulo': 'Registra un nuevo anexo o sede dentro de la organización.',
    })


@acceso_administrador
def editar_filial(request, id):
    filial = get_object_or_404(Filial, id=id)
    if request.method == 'POST':
        form = FilialForm(request.POST, instance=filial)
        if form.is_valid():
            form.save()
            messages.success(request, f'Filial "{filial.nombre}" actualizada correctamente.')
            return redirect('panel_administracion')
    else:
        form = FilialForm(instance=filial)

    return render(request, 'core/administracion/filial_form.html', {
        'form': form,
        'filial': filial,
        'titulo': f'Editar Filial: {filial.nombre}',
        'subtitulo': 'Modifica los datos de contacto o el estado operativo de la sede.',
    })


@acceso_administrador
def crear_usuario(request):
    if request.method == 'POST':
        form = UsuarioAdminForm(request.POST)
        if form.is_valid():
            usuario = form.save()
            messages.success(request, f'Usuario "@{usuario.username}" creado exitosamente.')
            return redirect('panel_administracion')
    else:
        form = UsuarioAdminForm()

    return render(request, 'core/administracion/usuario_form.html', {
        'form': form,
        'titulo': 'Nuevo Usuario del Sistema',
        'subtitulo': 'Crea una cuenta administrativa y asígnale su rol y filial.',
        'es_creacion': True,
    })


@acceso_administrador
def editar_usuario(request, id):
    usuario_obj = get_object_or_404(Usuario, id=id)
    if request.method == 'POST':
        form = UsuarioAdminForm(request.POST, instance=usuario_obj)
        if form.is_valid():
            form.save()
            messages.success(request, f'Usuario "@{usuario_obj.username}" actualizado correctamente.')
            return redirect('panel_administracion')
    else:
        form = UsuarioAdminForm(instance=usuario_obj)

    return render(request, 'core/administracion/usuario_form.html', {
        'form': form,
        'usuario_obj': usuario_obj,
        'titulo': f'Editar Usuario: @{usuario_obj.username}',
        'subtitulo': 'Modifica el rol, filial asignada, estado o restablece su contraseña.',
        'es_creacion': False,
    })
