import os
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.core.models import Filial
from apps.core.permissions import acceso_escritura_eventos, acceso_lectura_eventos
from apps.miembros.models import Miembro
from apps.eventos.forms import (
    CancelarEventoForm,
    ConfigurarRecordatorioForm,
    EventoForm,
    RegistrarVisitanteForm,
)
from apps.eventos.models import Asistencia, EnvioRecordatorio, Evento, RecordatorioEvento
from apps.eventos.services import (
    decodificar_uuid_desde_imagen_qr,
    finalizar_asistencia_evento,
    obtener_correo_prueba,
    obtener_resumen_asistencia_evento,
    procesar_recordatorio_evento,
    registrar_asistencia_por_qr,
    smtp_esta_configurado,
)


def _puede_editar_eventos(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return bool(getattr(user, 'rol_id', None) and user.rol.nombre in ['ADMINISTRADOR', 'SECRETARIO'])


def _bloquear_si_no_programado(request, evento, accion):
    """
    Un evento REALIZADO o CANCELADO queda en solo lectura: no se editan sus datos,
    asistencias ni recordatorios. Devuelve un redirect si está bloqueado, o None.
    """
    if evento.estado == 'PROGRAMADO':
        return None
    messages.error(
        request,
        f'El evento está {evento.get_estado_display().upper()} y ya no admite {accion}. '
        f'Solo se permite su consulta.',
    )
    return redirect('detalle_evento', id=evento.id)


def _filtrar_miembros_activos_por_texto(texto):
    qs = Miembro.objects.select_related('filial').filter(estado='ACTIVO')
    terminos = [t.strip() for t in (texto or '').split() if t.strip()]
    for termino in terminos:
        qs = qs.filter(
            Q(nombres__icontains=termino)
            | Q(apellidos__icontains=termino)
            | Q(dni__icontains=termino)
        )
    return qs.order_by('apellidos', 'nombres')


@acceso_lectura_eventos
def lista_eventos(request):
    ahora = timezone.now()
    vista = request.GET.get('vista', 'todos').strip()
    query = request.GET.get('q', '').strip()
    filial_id = request.GET.get('filial', '').strip()
    estado_filtro = request.GET.get('estado', '').strip()
    desde_str = request.GET.get('desde', '').strip()
    hasta_str = request.GET.get('hasta', '').strip()

    qs = Evento.objects.select_related('filial', 'responsable').annotate(
        total_asistencias=Count('asistencias'),
        presentes_count=Count('asistencias', filter=Q(asistencias__estado='PRESENTE')),
        tardes_count=Count('asistencias', filter=Q(asistencias__estado='TARDE')),
        justificados_count=Count('asistencias', filter=Q(asistencias__estado='JUSTIFICADO')),
        ausentes_count=Count('asistencias', filter=Q(asistencias__estado='AUSENTE')),
    )

    if vista == 'proximos':
        qs = qs.filter(fecha_inicio__gte=ahora, estado='PROGRAMADO')
    elif vista == 'anteriores':
        qs = qs.filter(Q(fecha_inicio__lt=ahora) | Q(estado='REALIZADO'))

    if query:
        qs = qs.filter(Q(nombre__icontains=query) | Q(descripcion__icontains=query))

    if filial_id.isdigit():
        qs = qs.filter(filial_id=int(filial_id))

    if estado_filtro in {'PROGRAMADO', 'REALIZADO', 'CANCELADO'}:
        qs = qs.filter(estado=estado_filtro)

    fecha_desde = parse_date(desde_str) if desde_str else None
    fecha_hasta = parse_date(hasta_str) if hasta_str else None
    if fecha_desde:
        qs = qs.filter(fecha_inicio__date__gte=fecha_desde)
    if fecha_hasta:
        qs = qs.filter(fecha_inicio__date__lte=fecha_hasta)

    todos = Evento.objects.all()
    total_eventos = todos.count()
    programados_count = todos.filter(estado='PROGRAMADO').count()
    realizados_count = todos.filter(estado='REALIZADO').count()
    cancelados_count = todos.filter(estado='CANCELADO').count()
    anteriores_count = todos.filter(Q(fecha_inicio__lt=ahora) | Q(estado='REALIZADO')).count()

    filiales = Filial.objects.filter(activa=True).order_by('nombre')

    return render(request, 'eventos/listado.html', {
        'eventos': qs.order_by('-fecha_inicio', '-id'),
        'vista': vista,
        'query': query,
        'filial_id': filial_id,
        'estado_filtro': estado_filtro,
        'desde_str': desde_str,
        'hasta_str': hasta_str,
        'filiales': filiales,
        'total_eventos': total_eventos,
        'programados_count': programados_count,
        'realizados_count': realizados_count,
        'cancelados_count': cancelados_count,
        'anteriores_count': anteriores_count,
        'puede_editar': _puede_editar_eventos(request.user),
    })


@acceso_escritura_eventos
def crear_evento(request):
    if request.method == 'POST':
        form = EventoForm(request.POST)
        if form.is_valid():
            evento = form.save()
            messages.success(request, f'Evento "{evento.nombre}" creado correctamente.')
            return redirect('detalle_evento', id=evento.id)
    else:
        inicial = {'responsable': request.user}
        if getattr(request.user, 'filial_id', None):
            inicial['filial'] = request.user.filial_id
        form = EventoForm(initial=inicial)

    return render(request, 'eventos/evento_form.html', {
        'form': form,
        'titulo': 'Nuevo Evento Institucional',
        'subtitulo': 'Registra una reunión, culto, asamblea o actividad en una filial.',
        'es_edicion': False,
    })


@acceso_escritura_eventos
def editar_evento(request, id):
    evento = get_object_or_404(Evento.objects.select_related('filial', 'responsable'), id=id)
    bloqueo = _bloquear_si_no_programado(request, evento, 'modificaciones')
    if bloqueo:
        return bloqueo
    if request.method == 'POST':
        form = EventoForm(request.POST, instance=evento)
        if form.is_valid():
            evento = form.save()
            if evento.estado == 'CANCELADO':
                RecordatorioEvento.objects.filter(
                    evento=evento, estado='PENDIENTE'
                ).update(estado='CANCELADO')
            messages.success(request, f'Evento "{evento.nombre}" actualizado correctamente.')
            return redirect('detalle_evento', id=evento.id)
    else:
        form = EventoForm(instance=evento)

    return render(request, 'eventos/evento_form.html', {
        'form': form,
        'evento': evento,
        'titulo': f'Editar Evento: {evento.nombre}',
        'subtitulo': 'Modifica los datos de programación, horario, responsable o estado.',
        'es_edicion': True,
    })


@acceso_escritura_eventos
def cancelar_evento(request, id):
    evento = get_object_or_404(Evento.objects.select_related('filial'), id=id)
    if evento.estado == 'CANCELADO':
        messages.warning(request, 'Este evento ya se encuentra en estado CANCELADO.')
        return redirect('detalle_evento', id=evento.id)
    bloqueo = _bloquear_si_no_programado(request, evento, 'cancelación')
    if bloqueo:
        return bloqueo

    if request.method == 'POST':
        form = CancelarEventoForm(request.POST)
        if form.is_valid():
            evento.estado = 'CANCELADO'
            evento.motivo_cancelacion = form.cleaned_data['motivo_cancelacion']
            evento.save()
            RecordatorioEvento.objects.filter(
                evento=evento, estado='PENDIENTE'
            ).update(
                estado='CANCELADO',
                detalle_resultado='Cancelado automáticamente al cancelarse el evento.',
            )
            messages.success(request, f'El evento "{evento.nombre}" fue cancelado.')
            return redirect('detalle_evento', id=evento.id)
    else:
        form = CancelarEventoForm()

    return render(request, 'eventos/cancelar_evento.html', {
        'evento': evento,
        'form': form,
    })


@acceso_lectura_eventos
def detalle_evento(request, id):
    evento = get_object_or_404(Evento.objects.select_related('filial', 'responsable'), id=id)

    if request.method == 'POST':
        if not _puede_editar_eventos(request.user):
            raise PermissionDenied('No tienes permisos para cambiar el estado de un evento.')
        accion = request.POST.get('accion')
        if accion == 'marcar_realizado' and evento.estado == 'PROGRAMADO':
            evento.estado = 'REALIZADO'
            evento.save()
            messages.success(request, f'El evento "{evento.nombre}" fue marcado como REALIZADO.')
            return redirect('detalle_evento', id=evento.id)
        if accion == 'finalizar_asistencia' and evento.estado == 'PROGRAMADO':
            convertidos = finalizar_asistencia_evento(evento, request.user)
            messages.success(
                request,
                f'Asistencia finalizada: {convertidos} miembro(s) pendiente(s) de {evento.filial.nombre} pasaron a AUSENTE.',
            )
            return redirect('detalle_evento', id=evento.id)

    estado_asistencia = request.GET.get('estado_asistencia', '').strip()
    categoria_filtro = request.GET.get('categoria', '').strip()

    qs_asistencias = (
        Asistencia.objects.select_related('miembro', 'filial_origen', 'registrado_por')
        .filter(evento=evento)
        .annotate(
            orden_apellido=Coalesce('miembro__apellidos', 'visitante_apellidos'),
            orden_nombre=Coalesce('miembro__nombres', 'visitante_nombres'),
        )
    )
    if estado_asistencia in {'PENDIENTE', 'PRESENTE', 'AUSENTE', 'TARDE', 'JUSTIFICADO'}:
        qs_asistencias = qs_asistencias.filter(estado=estado_asistencia)
    if categoria_filtro in {'MIEMBRO_LOCAL', 'OTRA_FILIAL', 'VISITANTE'}:
        qs_asistencias = qs_asistencias.filter(tipo_asistente=categoria_filtro)

    resumen = obtener_resumen_asistencia_evento(evento)
    recordatorios = evento.recordatorios.all()

    return render(request, 'eventos/detalle.html', {
        'evento': evento,
        'resumen': resumen,
        'asistencias': qs_asistencias.order_by('orden_apellido', 'orden_nombre'),
        'estado_asistencia': estado_asistencia,
        'categoria_filtro': categoria_filtro,
        'recordatorios': recordatorios,
        'puede_editar': _puede_editar_eventos(request.user),
    })


@acceso_escritura_eventos
def buscar_miembros_asistencia(request, id):
    """
    Endpoint JSON para buscador en vivo por nombre, apellido o DNI durante
    el registro manual de asistencia, identificando la filial de cada miembro.
    """
    evento = get_object_or_404(Evento.objects.select_related('filial'), id=id)
    if evento.estado != 'PROGRAMADO':
        return JsonResponse({'resultados': []}, status=403)
    query = request.GET.get('q', '').strip()
    if len(query) < 1:
        return JsonResponse({'resultados': []})

    existentes_map = {
        a.miembro_id: a
        for a in Asistencia.objects.filter(evento=evento, miembro__isnull=False)
    }

    miembros = _filtrar_miembros_activos_por_texto(query)[:15]
    resultados = []
    for m in miembros:
        prev = existentes_map.get(m.id)
        ya_revisado = prev is not None and prev.estado != 'PENDIENTE'
        resultados.append({
            'id': m.id,
            'dni': m.dni,
            'nombres': m.nombres,
            'apellidos': m.apellidos,
            'filial_id': m.filial_id,
            'filial_nombre': m.filial.nombre,
            'es_filial_evento': m.filial_id == evento.filial_id,
            'ya_registrado': ya_revisado,
            'estado_actual': prev.estado if prev else 'PENDIENTE',
            'estado_display': prev.get_estado_display() if prev else 'Pendiente',
        })
    return JsonResponse({'resultados': resultados})


@acceso_escritura_eventos
def asistencia_manual(request, id):
    evento = get_object_or_404(Evento.objects.select_related('filial'), id=id)
    bloqueo = _bloquear_si_no_programado(request, evento, 'registrar ni modificar asistencia')
    if bloqueo:
        return bloqueo

    estados_validos = {'PENDIENTE', 'PRESENTE', 'AUSENTE', 'TARDE', 'JUSTIFICADO'}
    visitante_form = RegistrarVisitanteForm()
    buscar_texto = request.GET.get('buscar', '').strip()

    miembros_locales = list(
        Miembro.objects.select_related('filial').filter(
            Q(filial=evento.filial, estado='ACTIVO')
            | Q(asistencias__evento=evento, asistencias__tipo_asistente='MIEMBRO_LOCAL')
        ).distinct().order_by('apellidos', 'nombres')
    )

    existentes_miembros_map = {
        a.miembro_id: a
        for a in Asistencia.objects.select_related('miembro', 'filial_origen').filter(
            evento=evento, miembro__isnull=False
        )
    }

    if request.method == 'POST':
        accion = request.POST.get('accion', 'guardar_planilla').strip()

        # 1. Registro directo de un miembro encontrado en el buscador (propio o de otra filial)
        if accion == 'registrar_miembro_individual':
            miembro_id_str = request.POST.get('miembro_id', '').strip()
            estado_sel = request.POST.get('estado', 'PRESENTE').strip()
            obs_sel = request.POST.get('observacion', '').strip()[:255]
            if estado_sel not in estados_validos:
                estado_sel = 'PRESENTE'

            miembro = (
                Miembro.objects.select_related('filial')
                .filter(id=int(miembro_id_str), estado='ACTIVO')
                .first()
                if miembro_id_str.isdigit()
                else None
            )
            if not miembro:
                messages.error(request, 'No se encontró un miembro activo válido para registrar.')
                return redirect('asistencia_manual', id=evento.id)

            existente = existentes_miembros_map.get(miembro.id)
            if existente and existente.estado != 'PENDIENTE':
                messages.warning(
                    request,
                    f'{miembro.nombres} {miembro.apellidos} ({miembro.filial.nombre}) '
                    f'ya tiene asistencia registrada en este evento ({existente.get_estado_display()}). '
                    f'Si desea cambiar su estado, puede actualizarlo en su listado correspondiente.',
                )
                return redirect('asistencia_manual', id=evento.id)

            es_otra = miembro.filial_id != evento.filial_id
            if existente:
                existente.estado = estado_sel
                existente.observacion = obs_sel
                existente.metodo_registro = 'MANUAL'
                existente.registrado_por = request.user
                existente.save()
            else:
                Asistencia.objects.create(
                    evento=evento,
                    miembro=miembro,
                    filial_origen=miembro.filial,
                    tipo_asistente='OTRA_FILIAL' if es_otra else 'MIEMBRO_LOCAL',
                    estado=estado_sel,
                    observacion=obs_sel,
                    metodo_registro='MANUAL',
                    registrado_por=request.user,
                )
            etiqueta_filial = (
                f' [Otra filial: {miembro.filial.nombre}]' if es_otra else f' [{miembro.filial.nombre}]'
            )
            messages.success(
                request,
                f'Asistencia registrada ({estado_sel}) para {miembro.nombres} {miembro.apellidos}{etiqueta_filial}.',
            )
            return redirect('asistencia_manual', id=evento.id)

        # 2. Registro de visitante no empadronado
        if accion == 'registrar_visitante':
            visitante_form = RegistrarVisitanteForm(request.POST)
            if visitante_form.is_valid():
                v_nom = visitante_form.cleaned_data['visitante_nombres']
                v_ape = visitante_form.cleaned_data['visitante_apellidos']
                v_est = visitante_form.cleaned_data['estado']
                v_obs = (visitante_form.cleaned_data.get('observacion') or '').strip()[:255]

                duplicado_visitante = Asistencia.objects.filter(
                    evento=evento,
                    tipo_asistente='VISITANTE',
                    visitante_nombres__iexact=v_nom,
                    visitante_apellidos__iexact=v_ape,
                ).exists()
                if duplicado_visitante:
                    messages.warning(
                        request,
                        f'El visitante {v_nom} {v_ape} ya figura registrado en este evento.',
                    )
                    return redirect('asistencia_manual', id=evento.id)

                Asistencia.objects.create(
                    evento=evento,
                    miembro=None,
                    filial_origen=None,
                    tipo_asistente='VISITANTE',
                    visitante_nombres=v_nom,
                    visitante_apellidos=v_ape,
                    estado=v_est,
                    observacion=v_obs,
                    metodo_registro='MANUAL',
                    registrado_por=request.user,
                )
                messages.success(
                    request,
                    f'Visitante "{v_ape}, {v_nom}" registrado correctamente como {v_est}.',
                )
                return redirect('asistencia_manual', id=evento.id)
        else:
            # 3. Guardado masivo / actualización de planilla (locales, otras filiales y visitantes)
            guardados = 0
            with transaction.atomic():
                for miembro in miembros_locales:
                    estado_sel = request.POST.get(f'estado_{miembro.id}', '').strip()
                    obs_sel = request.POST.get(f'observacion_{miembro.id}', '').strip()[:255]
                    if estado_sel in estados_validos:
                        previo = existentes_miembros_map.get(miembro.id)
                        if previo:
                            if previo.estado != estado_sel or previo.observacion != obs_sel:
                                previo.estado = estado_sel
                                previo.observacion = obs_sel
                                previo.metodo_registro = 'MANUAL'
                                previo.registrado_por = request.user
                                previo.save()
                            guardados += 1
                        else:
                            Asistencia.objects.create(
                                evento=evento,
                                miembro=miembro,
                                filial_origen=miembro.filial,
                                tipo_asistente='MIEMBRO_LOCAL',
                                estado=estado_sel,
                                observacion=obs_sel,
                                metodo_registro='MANUAL',
                                registrado_por=request.user,
                            )
                            guardados += 1

                # Permitir modificar estado u observación de miembros de otras filiales y visitantes ya cargados
                externos_y_visitantes = Asistencia.objects.filter(
                    evento=evento,
                    tipo_asistente__in=['OTRA_FILIAL', 'VISITANTE'],
                )
                for reg_ext in externos_y_visitantes:
                    est_ext = request.POST.get(f'estado_asistencia_{reg_ext.id}', '').strip()
                    obs_ext = request.POST.get(f'observacion_asistencia_{reg_ext.id}', '').strip()[:255]
                    if est_ext in estados_validos:
                        if reg_ext.estado != est_ext or reg_ext.observacion != obs_ext:
                            reg_ext.estado = est_ext
                            reg_ext.observacion = obs_ext
                            reg_ext.metodo_registro = 'MANUAL'
                            reg_ext.registrado_por = request.user
                            reg_ext.save()
                        guardados += 1

            if accion == 'finalizar_asistencia':
                convertidos = finalizar_asistencia_evento(evento, request.user)
                messages.success(
                    request,
                    f'Asistencia finalizada: {convertidos} miembro(s) pendiente(s) de {evento.filial.nombre} '
                    f'fueron marcados como AUSENTE. Los registros siguen habilitados para revisión.',
                )
            else:
                messages.success(
                    request,
                    f'Planilla de asistencia guardada correctamente ({guardados} registro(s) procesados).',
                )
            return redirect('asistencia_manual', id=evento.id)

    filas_miembros = [
        {
            'miembro': m,
            'asistencia': existentes_miembros_map.get(m.id),
            'estado_actual': existentes_miembros_map[m.id].estado if m.id in existentes_miembros_map else 'PENDIENTE',
            'observacion_actual': existentes_miembros_map[m.id].observacion if m.id in existentes_miembros_map else '',
        }
        for m in miembros_locales
    ]

    asistencias_otras_filiales = (
        Asistencia.objects.select_related('miembro', 'filial_origen', 'registrado_por')
        .filter(evento=evento, tipo_asistente='OTRA_FILIAL')
        .order_by('miembro__apellidos', 'miembro__nombres')
    )
    asistencias_visitantes = (
        Asistencia.objects.select_related('registrado_por')
        .filter(evento=evento, tipo_asistente='VISITANTE')
        .order_by('visitante_apellidos', 'visitante_nombres')
    )

    resultados_busqueda = []
    if buscar_texto:
        for m in _filtrar_miembros_activos_por_texto(buscar_texto)[:15]:
            prev = existentes_miembros_map.get(m.id)
            resultados_busqueda.append({
                'miembro': m,
                'es_filial_evento': m.filial_id == evento.filial_id,
                'asistencia': prev,
            })

    resumen = obtener_resumen_asistencia_evento(evento)

    return render(request, 'eventos/asistencia_manual.html', {
        'evento': evento,
        'filas_miembros': filas_miembros,
        'asistencias_otras_filiales': asistencias_otras_filiales,
        'asistencias_visitantes': asistencias_visitantes,
        'visitante_form': visitante_form,
        'buscar_texto': buscar_texto,
        'resultados_busqueda': resultados_busqueda,
        'resumen': resumen,
        'estados_choices': Asistencia.ESTADO_CHOICES,
    })


@acceso_escritura_eventos
def asistencia_qr(request, id):
    """
    Registro de asistencia mediante código QR exclusivamente desde esta interfaz
    autorizada y únicamente mediante peticiones POST con CSRF válido.
    Las peticiones GET solo muestran la pantalla y jamás registran asistencia.
    """
    evento = get_object_or_404(Evento.objects.select_related('filial'), id=id)
    bloqueo = _bloquear_si_no_programado(request, evento, 'registrar asistencia')
    if bloqueo:
        return bloqueo
    resultado_qr = None

    if request.method == 'POST':
        imagen_qr = request.FILES.get('imagen_qr')
        codigo_qr = request.POST.get('codigo_qr', '').strip()

        if imagen_qr:
            uuid_extraido, error_img = decodificar_uuid_desde_imagen_qr(imagen_qr)
            if error_img:
                resultado_qr = {
                    'exito': False,
                    'ya_registrado': False,
                    'es_otra_filial': False,
                    'mensaje': error_img,
                    'miembro': None,
                    'asistencia': None,
                }
            else:
                resultado_qr = registrar_asistencia_por_qr(evento, uuid_extraido, request.user)
        else:
            resultado_qr = registrar_asistencia_por_qr(evento, codigo_qr, request.user)

    resumen = obtener_resumen_asistencia_evento(evento)
    ultimos_registros_qr = (
        Asistencia.objects.select_related('miembro', 'filial_origen', 'registrado_por')
        .filter(evento=evento, metodo_registro='QR')
        .order_by('-fecha_registro', '-id')[:15]
    )

    return render(request, 'eventos/asistencia_qr.html', {
        'evento': evento,
        'resultado_qr': resultado_qr,
        'resumen': resumen,
        'ultimos_registros_qr': ultimos_registros_qr,
    })


@acceso_lectura_eventos
def recordatorios_evento(request, id):
    evento = get_object_or_404(Evento.objects.select_related('filial'), id=id)
    puede_editar = _puede_editar_eventos(request.user)
    resultado_envio = None

    if request.method == 'POST':
        if not puede_editar:
            raise PermissionDenied('No tienes permisos para configurar ni enviar recordatorios.')
        if evento.estado != 'PROGRAMADO':
            messages.error(
                request,
                f'El evento está {evento.get_estado_display().upper()}: ya no admite recordatorios.',
            )
            return redirect('recordatorios_evento', id=evento.id)

        accion = request.POST.get('accion', 'configurar')
        if accion == 'procesar_existente':
            rec_id = request.POST.get('recordatorio_id', '')
            rec = get_object_or_404(RecordatorioEvento, id=rec_id, evento=evento)
            resultado_envio = procesar_recordatorio_evento(rec)
            if resultado_envio['errores'] == 0 and resultado_envio['procesado']:
                messages.success(request, resultado_envio['mensaje'])
            else:
                messages.warning(
                    request,
                    f"Resultado del envío: {resultado_envio['enviados_nuevos']} enviado(s), "
                    f"{resultado_envio['errores']} error(es). {resultado_envio['mensaje']}",
                )
            return redirect('recordatorios_evento', id=evento.id)

        form = ConfigurarRecordatorioForm(request.POST, evento=evento)
        if evento.estado != 'PROGRAMADO':
            messages.error(request, 'Solo se pueden configurar recordatorios para eventos en estado PROGRAMADO.')
            return redirect('recordatorios_evento', id=evento.id)

        if form.is_valid():
            rec = form.save(commit=False)
            rec.evento = evento
            rec.fecha_programada = form.cleaned_data['fecha_programada']
            rec.creado_por = request.user
            rec.save()

            if form.cleaned_data.get('enviar_ahora'):
                resultado_envio = procesar_recordatorio_evento(rec)
                if resultado_envio['errores'] == 0 and resultado_envio['procesado']:
                    messages.success(request, resultado_envio['mensaje'])
                else:
                    messages.warning(
                        request,
                        f"Recordatorio creado, pero el envío registró observaciones: "
                        f"{resultado_envio['enviados_nuevos']} enviado(s), {resultado_envio['errores']} error(es). "
                        f"{resultado_envio['mensaje']}",
                    )
            else:
                messages.success(
                    request,
                    f'Recordatorio "{rec.get_tipo_recordatorio_display()}" programado correctamente.',
                )
            return redirect('recordatorios_evento', id=evento.id)
    else:
        form = ConfigurarRecordatorioForm(evento=evento)

    miembros_activos = Miembro.objects.filter(filial=evento.filial, estado='ACTIVO')
    con_correo_count = (
        miembros_activos.exclude(correo_electronico__isnull=True)
        .exclude(correo_electronico__exact='')
        .count()
    )
    sin_correo_count = miembros_activos.count() - con_correo_count
    correo_prueba = obtener_correo_prueba()

    recordatorios = evento.recordatorios.select_related('creado_por').all()
    envios_historial = (
        EnvioRecordatorio.objects.select_related('recordatorio', 'miembro')
        .filter(recordatorio__evento=evento)
        .order_by('-fecha_envio', '-id')[:50]
    )

    return render(request, 'eventos/recordatorios.html', {
        'evento': evento,
        'form': form,
        'puede_editar': puede_editar,
        'smtp_activo': smtp_esta_configurado(),
        'email_host_actual': os.environ.get('EMAIL_HOST', ''),
        'correo_prueba': correo_prueba,
        'modo_prueba': bool(correo_prueba),
        'con_correo_count': con_correo_count,
        'sin_correo_count': sin_correo_count,
        'recordatorios': recordatorios,
        'envios_historial': envios_historial,
    })


@acceso_lectura_eventos
def historial_asistencia(request):
    filial_id = request.GET.get('filial', '').strip()
    evento_id = request.GET.get('evento', '').strip()
    estado_filtro = request.GET.get('estado', '').strip()
    categoria_filtro = request.GET.get('categoria', '').strip()
    query_miembro = request.GET.get('q', '').strip()
    desde_str = request.GET.get('desde', '').strip()
    hasta_str = request.GET.get('hasta', '').strip()

    qs = Asistencia.objects.select_related(
        'evento', 'evento__filial', 'miembro', 'filial_origen', 'registrado_por'
    )

    if filial_id.isdigit():
        qs = qs.filter(evento__filial_id=int(filial_id))
    if evento_id.isdigit():
        qs = qs.filter(evento_id=int(evento_id))
    if estado_filtro in {'PRESENTE', 'AUSENTE', 'TARDE', 'JUSTIFICADO'}:
        qs = qs.filter(estado=estado_filtro)
    if categoria_filtro in {'MIEMBRO_LOCAL', 'OTRA_FILIAL', 'VISITANTE'}:
        qs = qs.filter(tipo_asistente=categoria_filtro)
    if query_miembro:
        qs = qs.filter(
            Q(miembro__dni__icontains=query_miembro)
            | Q(miembro__nombres__icontains=query_miembro)
            | Q(miembro__apellidos__icontains=query_miembro)
            | Q(visitante_nombres__icontains=query_miembro)
            | Q(visitante_apellidos__icontains=query_miembro)
        )

    fecha_desde = parse_date(desde_str) if desde_str else None
    fecha_hasta = parse_date(hasta_str) if hasta_str else None
    if fecha_desde:
        qs = qs.filter(evento__fecha_inicio__date__gte=fecha_desde)
    if fecha_hasta:
        qs = qs.filter(evento__fecha_inicio__date__lte=fecha_hasta)

    total_registros = qs.count()
    presentes = qs.filter(estado='PRESENTE').count()
    tardes = qs.filter(estado='TARDE').count()
    justificados = qs.filter(estado='JUSTIFICADO').count()
    ausentes = qs.filter(estado='AUSENTE').count()
    porcentaje = round(((presentes + tardes) / total_registros) * 100, 1) if total_registros > 0 else 0.0

    # Resumen agrupado por miembro registrado sobre el conjunto filtrado
    resumen_por_miembro = (
        qs.filter(miembro__isnull=False)
        .values(
            'miembro__uuid',
            'miembro__dni',
            'miembro__nombres',
            'miembro__apellidos',
            'miembro__filial__nombre',
        )
        .annotate(
            total=Count('id'),
            presentes=Count('id', filter=Q(estado='PRESENTE')),
            tardes=Count('id', filter=Q(estado='TARDE')),
            justificados=Count('id', filter=Q(estado='JUSTIFICADO')),
            ausentes=Count('id', filter=Q(estado='AUSENTE')),
        )
        .order_by('miembro__apellidos', 'miembro__nombres')[:50]
    )

    registros_ordenados = qs.annotate(
        orden_apellido=Coalesce('miembro__apellidos', 'visitante_apellidos')
    ).order_by('-evento__fecha_inicio', 'orden_apellido')[:150]

    filiales = Filial.objects.all().order_by('nombre')
    eventos_select = Evento.objects.select_related('filial').order_by('-fecha_inicio')[:100]

    return render(request, 'eventos/historial.html', {
        'registros': registros_ordenados,
        'resumen_por_miembro': resumen_por_miembro,
        'filiales': filiales,
        'eventos_select': eventos_select,
        'filial_id': filial_id,
        'evento_id': evento_id,
        'estado_filtro': estado_filtro,
        'categoria_filtro': categoria_filtro,
        'query_miembro': query_miembro,
        'desde_str': desde_str,
        'hasta_str': hasta_str,
        'total_registros': total_registros,
        'presentes': presentes,
        'tardes': tardes,
        'justificados': justificados,
        'ausentes': ausentes,
        'porcentaje': porcentaje,
    })


@acceso_lectura_eventos
def historial_miembro(request, uuid):
    miembro = get_object_or_404(Miembro.objects.select_related('filial'), uuid=uuid)
    desde_str = request.GET.get('desde', '').strip()
    hasta_str = request.GET.get('hasta', '').strip()

    qs = Asistencia.objects.select_related('evento', 'evento__filial', 'registrado_por').filter(
        miembro=miembro
    )
    fecha_desde = parse_date(desde_str) if desde_str else None
    fecha_hasta = parse_date(hasta_str) if hasta_str else None
    if fecha_desde:
        qs = qs.filter(evento__fecha_inicio__date__gte=fecha_desde)
    if fecha_hasta:
        qs = qs.filter(evento__fecha_inicio__date__lte=fecha_hasta)

    total = qs.count()
    presentes = qs.filter(estado='PRESENTE').count()
    tardes = qs.filter(estado='TARDE').count()
    justificados = qs.filter(estado='JUSTIFICADO').count()
    ausentes = qs.filter(estado='AUSENTE').count()
    porcentaje = round(((presentes + tardes) / total) * 100, 1) if total > 0 else 0.0

    return render(request, 'eventos/historial_miembro.html', {
        'miembro': miembro,
        'asistencias': qs.order_by('-evento__fecha_inicio', '-id'),
        'desde_str': desde_str,
        'hasta_str': hasta_str,
        'total': total,
        'presentes': presentes,
        'tardes': tardes,
        'justificados': justificados,
        'ausentes': ausentes,
        'porcentaje': porcentaje,
    })


@acceso_lectura_eventos
def reportes_eventos(request):
    tipo_reporte = request.GET.get('tipo', 'eventos').strip()
    filial_id = request.GET.get('filial', '').strip()
    evento_id = request.GET.get('evento', '').strip()
    desde_str = request.GET.get('desde', '').strip()
    hasta_str = request.GET.get('hasta', '').strip()

    filiales = Filial.objects.all().order_by('nombre')
    filial_seleccionada = Filial.objects.filter(id=int(filial_id)).first() if filial_id.isdigit() else None

    qs_eventos_select = Evento.objects.select_related('filial').all()
    if filial_seleccionada:
        qs_eventos_select = qs_eventos_select.filter(filial=filial_seleccionada)
    eventos_select = qs_eventos_select.order_by('-fecha_inicio')

    evento_seleccionado = (
        Evento.objects.select_related('filial', 'responsable').filter(id=int(evento_id)).first()
        if evento_id.isdigit()
        else None
    )

    fecha_desde = parse_date(desde_str) if desde_str else None
    fecha_hasta = parse_date(hasta_str) if hasta_str else None

    qs_eventos = Evento.objects.select_related('filial', 'responsable').all()
    qs_asistencias = Asistencia.objects.select_related(
        'evento', 'evento__filial', 'miembro', 'filial_origen'
    ).all()

    if filial_seleccionada:
        qs_eventos = qs_eventos.filter(filial=filial_seleccionada)
        qs_asistencias = qs_asistencias.filter(evento__filial=filial_seleccionada)

    if evento_seleccionado:
        qs_eventos = qs_eventos.filter(id=evento_seleccionado.id)
        qs_asistencias = qs_asistencias.filter(evento=evento_seleccionado)

    if fecha_desde:
        qs_eventos = qs_eventos.filter(fecha_inicio__date__gte=fecha_desde)
        qs_asistencias = qs_asistencias.filter(evento__fecha_inicio__date__gte=fecha_desde)

    if fecha_hasta:
        qs_eventos = qs_eventos.filter(fecha_inicio__date__lte=fecha_hasta)
        qs_asistencias = qs_asistencias.filter(evento__fecha_inicio__date__lte=fecha_hasta)

    sede_txt = f' - {filial_seleccionada.nombre.upper()}' if filial_seleccionada else ' - CONSOLIDADO GENERAL'
    if tipo_reporte == 'detalle_evento' and evento_seleccionado:
        titulo_reporte = f'NÓMINA DE ASISTENCIA: {evento_seleccionado.nombre.upper()}'
        subtitulo_reporte = (
            f'Detalle nominal de miembros de la filial, miembros de otras filiales y visitantes '
            f'({evento_seleccionado.filial.nombre}).'
        )
    elif tipo_reporte == 'por_miembro':
        titulo_reporte = f'INFORME DE ASISTENCIA ACUMULADA POR MIEMBRO{sede_txt}'
        subtitulo_reporte = 'Cantidad de asistencias, tardanzas, justificaciones, ausencias y porcentaje individual.'
    else:
        tipo_reporte = 'eventos'
        titulo_reporte = f'INFORME ESTADÍSTICO DE EVENTOS Y ASISTENCIA{sede_txt}'
        subtitulo_reporte = 'Resumen ejecutivo de participación y porcentajes de asistencia por evento.'

    eventos_con_metricas = []
    for ev in qs_eventos.order_by('-fecha_inicio', '-id'):
        res_ev = obtener_resumen_asistencia_evento(ev)
        ev.presentes = res_ev['presentes']
        ev.tardes = res_ev['tardes']
        ev.justificados = res_ev['justificados']
        ev.ausentes = res_ev['ausentes']
        ev.pendientes = res_ev['pendientes']
        ev.otras_filiales = res_ev['otras_filiales_count']
        ev.visitantes = res_ev['visitantes_count']
        ev.porcentaje_asistencia = res_ev['porcentaje_asistencia']
        eventos_con_metricas.append(ev)

    miembros_con_metricas = []
    for item in (
        qs_asistencias.filter(miembro__isnull=False)
        .values(
            'miembro__dni',
            'miembro__nombres',
            'miembro__apellidos',
            'miembro__filial__nombre',
        )
        .annotate(
            total=Count('id'),
            presentes=Count('id', filter=Q(estado='PRESENTE')),
            tardes=Count('id', filter=Q(estado='TARDE')),
            justificados=Count('id', filter=Q(estado='JUSTIFICADO')),
            ausentes=Count('id', filter=Q(estado='AUSENTE')),
        )
        .order_by('miembro__apellidos', 'miembro__nombres')
    ):
        item['porcentaje'] = (
            round(((item['presentes'] + item['tardes']) / item['total']) * 100, 1)
            if item['total'] > 0
            else 0.0
        )
        miembros_con_metricas.append(item)

    asistencias_detalle = qs_asistencias.annotate(
        orden_apellido=Coalesce('miembro__apellidos', 'visitante_apellidos'),
        orden_nombre=Coalesce('miembro__nombres', 'visitante_nombres'),
    ).order_by('tipo_asistente', 'orden_apellido', 'orden_nombre')

    total_reg = qs_asistencias.count()
    tot_presentes = qs_asistencias.filter(estado='PRESENTE').count()
    tot_tardes = qs_asistencias.filter(estado='TARDE').count()
    tot_justificados = qs_asistencias.filter(estado='JUSTIFICADO').count()
    tot_ausentes = qs_asistencias.filter(estado='AUSENTE').count()
    pct_global = round(((tot_presentes + tot_tardes) / total_reg) * 100, 1) if total_reg > 0 else 0.0

    return render(request, 'eventos/reportes.html', {
        'tipo_reporte': tipo_reporte,
        'titulo_reporte': titulo_reporte,
        'subtitulo_reporte': subtitulo_reporte,
        'filiales': filiales,
        'eventos_select': eventos_select,
        'filial_id': filial_id,
        'evento_id': evento_id,
        'filial_seleccionada': filial_seleccionada,
        'evento_seleccionado': evento_seleccionado,
        'desde_str': desde_str,
        'hasta_str': hasta_str,
        'eventos_reporte': eventos_con_metricas,
        'asistencias_detalle': asistencias_detalle,
        'miembros_reporte': miembros_con_metricas,
        'total_eventos_filtrados': len(eventos_con_metricas),
        'total_reg': total_reg,
        'tot_presentes': tot_presentes,
        'tot_tardes': tot_tardes,
        'tot_justificados': tot_justificados,
        'tot_ausentes': tot_ausentes,
        'pct_global': pct_global,
    })
