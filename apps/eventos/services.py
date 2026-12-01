import uuid
from datetime import timedelta
from PIL import Image
from pyzbar.pyzbar import decode as decode_qr
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.html import escape

from apps.miembros.models import Miembro
from apps.eventos.models import Asistencia, RecordatorioEvento, EnvioRecordatorio


def obtener_resumen_asistencia_evento(evento):
    """
    Calcula las métricas de asistencia de un evento:
    - El porcentaje y los totales de presentes, tardanzas, justificados, ausentes y pendientes
      corresponden a la base de miembros activos de la filial organizadora.
    - PRESENTE y TARDE cuentan como asistencia efectiva; JUSTIFICADO se contabiliza aparte.
    - Miembros de otras filiales y visitantes no registrados se contabilizan por separado.
    """
    miembros_convocados = Miembro.objects.filter(
        filial=evento.filial,
        estado='ACTIVO',
    ).count()

    qs_evento = Asistencia.objects.filter(evento=evento)
    qs_locales = qs_evento.filter(tipo_asistente='MIEMBRO_LOCAL')

    presentes = qs_locales.filter(estado='PRESENTE').count()
    tardes = qs_locales.filter(estado='TARDE').count()
    justificados = qs_locales.filter(estado='JUSTIFICADO').count()
    ausentes = qs_locales.filter(estado='AUSENTE').count()
    pendientes_explicitos = qs_locales.filter(estado='PENDIENTE').count()

    activos_locales_con_fila = qs_locales.filter(miembro__estado='ACTIVO').count()
    sin_registro = max(0, miembros_convocados - activos_locales_con_fila)
    pendientes = pendientes_explicitos + sin_registro

    base_calculo = max(miembros_convocados, qs_locales.count())
    asistentes_efectivos = presentes + tardes
    porcentaje_asistencia = (
        round((asistentes_efectivos / base_calculo) * 100, 1)
        if base_calculo > 0
        else 0.0
    )

    locales_count = qs_locales.count()
    otras_filiales_count = qs_evento.filter(tipo_asistente='OTRA_FILIAL').count()
    visitantes_count = qs_evento.filter(tipo_asistente='VISITANTE').count()
    total_registrados = locales_count + otras_filiales_count + visitantes_count

    return {
        'miembros_convocados': miembros_convocados,
        'base_calculo': base_calculo,
        'total_registrados': total_registrados,
        'presentes': presentes,
        'ausentes': ausentes,
        'tardes': tardes,
        'justificados': justificados,
        'pendientes': pendientes,
        'locales_count': locales_count,
        'otras_filiales_count': otras_filiales_count,
        'visitantes_count': visitantes_count,
        'asistentes_efectivos': asistentes_efectivos,
        'sin_registrar': sin_registro,
        'porcentaje_asistencia': porcentaje_asistencia,
    }


def finalizar_asistencia_evento(evento, usuario_operador):
    """
    Cierra la toma de asistencia convirtiendo en AUSENTE todos los registros
    PENDIENTES (y miembros activos sin registro aún) de la filial organizadora.
    No afecta a miembros de otras filiales ni a visitantes.
    """
    with transaction.atomic():
        pendientes_qs = Asistencia.objects.filter(
            evento=evento,
            tipo_asistente='MIEMBRO_LOCAL',
            estado='PENDIENTE',
        )
        actualizados = pendientes_qs.update(
            estado='AUSENTE',
            metodo_registro='MANUAL',
            registrado_por=usuario_operador,
            fecha_actualizacion=timezone.now(),
        )

        registrados_ids = Asistencia.objects.filter(
            evento=evento,
            miembro__isnull=False,
        ).values_list('miembro_id', flat=True)

        miembros_sin_fila = list(
            Miembro.objects.filter(filial=evento.filial, estado='ACTIVO')
            .exclude(id__in=registrados_ids)
        )
        nuevos = [
            Asistencia(
                evento=evento,
                miembro=m,
                filial_origen=evento.filial,
                tipo_asistente='MIEMBRO_LOCAL',
                estado='AUSENTE',
                metodo_registro='MANUAL',
                registrado_por=usuario_operador,
            )
            for m in miembros_sin_fila
        ]
        if nuevos:
            Asistencia.objects.bulk_create(nuevos)

    return actualizados + len(nuevos)


def decodificar_uuid_desde_imagen_qr(imagen_file):
    """
    Decodifica una imagen QR subida desde la interfaz autorizada reutilizando
    el formato UUID en texto plano de las credenciales existentes de SIGE.
    """
    if not imagen_file:
        return None, 'No se seleccionó ninguna imagen de código QR.'
    try:
        imagen = Image.open(imagen_file)
        resultados = decode_qr(imagen)
        if not resultados:
            return None, 'No se detectó un código QR válido en la imagen proporcionada.'
        texto = resultados[0].data.decode('utf-8').strip()
        return texto, None
    except Exception:
        return None, 'No se pudo procesar el archivo de imagen proporcionado.'


def registrar_asistencia_por_qr(evento, codigo_uuid, usuario_operador):
    """
    Identifica al miembro por su UUID existente y registra su asistencia como PRESENTE.
    Permite tanto miembros de la filial organizadora como miembros activos de otras filiales,
    guardando su filial de pertenencia y distinguiéndolos claramente, sin permitir duplicados.
    """
    if evento.estado != 'PROGRAMADO':
        return {
            'exito': False,
            'ya_registrado': False,
            'es_otra_filial': False,
            'mensaje': f'No se puede registrar asistencia porque el evento se encuentra {evento.estado}.',
            'miembro': None,
            'asistencia': None,
        }

    texto_limpio = (codigo_uuid or '').strip()
    if not texto_limpio:
        return {
            'exito': False,
            'ya_registrado': False,
            'es_otra_filial': False,
            'mensaje': 'Debe escanear o ingresar un código UUID válido.',
            'miembro': None,
            'asistencia': None,
        }

    try:
        uuid_valido = uuid.UUID(texto_limpio)
    except (ValueError, TypeError, AttributeError):
        return {
            'exito': False,
            'ya_registrado': False,
            'es_otra_filial': False,
            'mensaje': 'El código leído no corresponde a un identificador UUID válido de credencial SIGE.',
            'miembro': None,
            'asistencia': None,
        }

    miembro = Miembro.objects.select_related('filial').filter(uuid=uuid_valido).first()
    if not miembro:
        return {
            'exito': False,
            'ya_registrado': False,
            'es_otra_filial': False,
            'mensaje': 'El código QR escaneado no pertenece a ningún miembro registrado en el sistema.',
            'miembro': None,
            'asistencia': None,
        }

    es_otra_filial = miembro.filial_id != evento.filial_id

    if miembro.estado != 'ACTIVO':
        return {
            'exito': False,
            'ya_registrado': False,
            'es_otra_filial': es_otra_filial,
            'mensaje': (
                f'La credencial de {miembro.nombres} {miembro.apellidos} figura con estado {miembro.estado} '
                f'y no está habilitada para registrar asistencia.'
            ),
            'miembro': miembro,
            'asistencia': None,
        }

    with transaction.atomic():
        existente = (
            Asistencia.objects.select_related('registrado_por', 'filial_origen')
            .filter(evento=evento, miembro=miembro)
            .first()
        )
        if existente:
            if existente.estado == 'PENDIENTE':
                existente.estado = 'PRESENTE'
                existente.metodo_registro = 'QR'
                existente.registrado_por = usuario_operador
                existente.save()
                nueva_asistencia = existente
            else:
                nota_filial = f' (Otra filial: {miembro.filial.nombre})' if es_otra_filial else ''
                return {
                    'exito': False,
                    'ya_registrado': True,
                    'es_otra_filial': es_otra_filial,
                    'mensaje': (
                        f'{miembro.nombres} {miembro.apellidos}{nota_filial} ya posee asistencia registrada '
                        f'en este evento con estado {existente.get_estado_display()}.'
                    ),
                    'miembro': miembro,
                    'asistencia': existente,
                }
        else:
            nueva_asistencia = Asistencia.objects.create(
                evento=evento,
                miembro=miembro,
                filial_origen=miembro.filial,
                tipo_asistente='OTRA_FILIAL' if es_otra_filial else 'MIEMBRO_LOCAL',
                estado='PRESENTE',
                metodo_registro='QR',
                registrado_por=usuario_operador,
            )

    if es_otra_filial:
        mensaje_ok = (
            f'Asistencia registrada como PRESENTE para {miembro.nombres} {miembro.apellidos} '
            f'(Miembro perteneciente a otra filial: {miembro.filial.nombre}).'
        )
    else:
        mensaje_ok = f'Asistencia registrada como PRESENTE para {miembro.nombres} {miembro.apellidos}.'

    return {
        'exito': True,
        'ya_registrado': False,
        'es_otra_filial': es_otra_filial,
        'mensaje': mensaje_ok,
        'miembro': miembro,
        'asistencia': nueva_asistencia,
    }


def calcular_fecha_sugerida_recordatorio(evento, tipo_recordatorio):
    """
    Sugiere la fecha y hora programada según el tipo de recordatorio elegido.
    """
    ahora = timezone.now()
    inicio = evento.fecha_inicio
    if tipo_recordatorio == 'HORAS_48':
        return inicio - timedelta(hours=48)
    if tipo_recordatorio == 'HORAS_24':
        return inicio - timedelta(hours=24)
    if tipo_recordatorio == 'DIA_EVENTO':
        inicio_local = timezone.localtime(inicio)
        sugerida = inicio_local.replace(hour=8, minute=0, second=0, microsecond=0)
        if sugerida >= inicio_local:
            return inicio - timedelta(hours=2)
        return sugerida
    return ahora


def obtener_correo_prueba():
    """
    Retorna la dirección configurada en TEST_EMAIL_ADDRESS si está activa, o cadena vacía.
    """
    return (getattr(settings, 'TEST_EMAIL_ADDRESS', '') or '').strip()


def smtp_esta_configurado():
    """
    Verifica si el sistema cuenta con parámetros reales para enviar correo.
    No simula envíos cuando el backend SMTP carece de servidor o remitente.
    """
    backend = getattr(settings, 'EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
    if backend == 'django.core.mail.backends.smtp.EmailBackend':
        host = (getattr(settings, 'EMAIL_HOST', '') or '').strip()
        remitente = (
            (getattr(settings, 'DEFAULT_FROM_EMAIL', '') or '').strip()
            or (getattr(settings, 'EMAIL_HOST_USER', '') or '').strip()
        )
        return bool(host and remitente)
    return True


def _formatear_texto_html(texto):
    """Escapa texto plano y convierte saltos de línea en <br> para correos HTML."""
    return escape(texto or '').replace('\r\n', '\n').replace('\n', '<br>')


def construir_cuerpo_correo_evento(recordatorio, miembro=None, es_prueba=False, correo_prueba=''):
    """
    Construye el asunto, el cuerpo en texto plano y la versión visual HTML
    incluyendo nombre del evento, fecha, hora, filial y descripción relevante.
    """
    evento = recordatorio.evento
    inicio_local = timezone.localtime(evento.fecha_inicio)
    fecha_str = inicio_local.strftime('%d/%m/%Y')
    hora_inicio_str = inicio_local.strftime('%H:%M')

    if evento.fecha_fin:
        fin_local = timezone.localtime(evento.fecha_fin)
        if fin_local.date() == inicio_local.date():
            horario_str = f'{fecha_str} de {hora_inicio_str} a {fin_local.strftime("%H:%M")} hs'
        else:
            horario_str = f'{fecha_str} {hora_inicio_str} hs hasta {fin_local.strftime("%d/%m/%Y %H:%M")} hs'
    else:
        horario_str = f'{fecha_str} a las {hora_inicio_str} hs'

    asunto = f'[SIGE] Recordatorio: {evento.nombre} ({fecha_str})'
    if miembro:
        saludo = f'Estimado/a {miembro.nombres} {miembro.apellidos},'
    else:
        saludo = 'Estimado/a miembro,'

    lineas = [
        saludo,
        '',
        'Le enviamos este recordatorio institucional de próximo evento:',
        '',
        f'- Evento: {evento.nombre}',
        f'- Fecha y horario: {horario_str}',
        f'- Filial: {evento.filial.nombre}',
    ]
    if evento.filial.direccion:
        lineas.append(f'- Dirección: {evento.filial.direccion}')
    if evento.descripcion:
        lineas.extend(['', 'Descripción del evento:', evento.descripcion])
    if recordatorio.mensaje_adicional:
        lineas.extend(['', 'Información adicional:', recordatorio.mensaje_adicional])

    lineas.extend([
        '',
        'Atentamente,',
        f'{evento.filial.nombre} - Sistema Integrado de Gestión Eclesiástica (SIGE)',
    ])
    cuerpo_texto = '\n'.join(lineas)

    # Construcción de versión HTML visual con títulos en negrita y tipografía más grande
    evento_html = escape(evento.nombre)
    horario_html = escape(horario_str)
    filial_html = escape(evento.filial.nombre)
    saludo_html = escape(saludo)

    fila_direccion_html = ''
    if evento.filial.direccion:
        fila_direccion_html = (
            f'<div style="margin-top: 8px;">'
            f'<strong style="color: #18181b;">Dirección:</strong> {escape(evento.filial.direccion)}'
            f'</div>'
        )

    bloque_descripcion_html = ''
    if evento.descripcion:
        bloque_descripcion_html = (
            f'<h2 style="font-size: 18px; font-weight: 700; color: #18181b; margin: 22px 0 8px 0;">'
            f'<strong>Descripción del evento</strong>'
            f'</h2>'
            f'<p style="font-size: 16px; line-height: 1.65; color: #27272a; margin: 0 0 18px 0;">'
            f'{_formatear_texto_html(evento.descripcion)}'
            f'</p>'
        )

    bloque_adicional_html = ''
    if recordatorio.mensaje_adicional:
        bloque_adicional_html = (
            f'<h2 style="font-size: 18px; font-weight: 700; color: #18181b; margin: 22px 0 8px 0;">'
            f'<strong>Información adicional</strong>'
            f'</h2>'
            f'<div style="background-color: #fafafa; border: 1px solid #e4e4e7; border-radius: 8px; '
            f'padding: 14px 18px; font-size: 16px; line-height: 1.65; color: #27272a; margin: 0 0 18px 0;">'
            f'{_formatear_texto_html(recordatorio.mensaje_adicional)}'
            f'</div>'
        )

    cuerpo_html = (
        f'<!DOCTYPE html>'
        f'<html lang="es"><body style="margin: 0; padding: 20px; background-color: #f4f4f5; '
        f'font-family: Arial, Helvetica, sans-serif; color: #18181b;">'
        f'<div style="max-width: 620px; margin: 0 auto; background-color: #ffffff; '
        f'border: 1px solid #e4e4e7; border-radius: 12px; overflow: hidden;">'
        f'<div style="background-color: #18181b; color: #ffffff; padding: 24px 28px;">'
        f'<div style="font-size: 12px; font-weight: 700; letter-spacing: 0.08em; '
        f'text-transform: uppercase; color: #a1a1aa; margin-bottom: 6px;">'
        f'Recordatorio Institucional · SIGE'
        f'</div>'
        f'<h1 style="font-size: 24px; font-weight: 700; line-height: 1.3; margin: 0; color: #ffffff;">'
        f'<strong>{evento_html}</strong>'
        f'</h1>'
        f'</div>'
        f'<div style="padding: 28px;">'
        f'<p style="font-size: 18px; font-weight: 700; line-height: 1.5; margin: 0 0 10px 0; color: #18181b;">'
        f'<strong>{saludo_html}</strong>'
        f'</p>'
        f'<p style="font-size: 16px; line-height: 1.6; margin: 0 0 22px 0; color: #3f3f46;">'
        f'Le enviamos este recordatorio institucional de próximo evento:'
        f'</p>'
        f'<h2 style="font-size: 18px; font-weight: 700; color: #18181b; margin: 0 0 10px 0;">'
        f'<strong>Datos principales</strong>'
        f'</h2>'
        f'<div style="background-color: #f4f4f5; border-left: 4px solid #18181b; border-radius: 6px; '
        f'padding: 16px 20px; font-size: 16px; line-height: 1.65; color: #27272a; margin-bottom: 20px;">'
        f'<div><strong style="color: #18181b;">Evento:</strong> {evento_html}</div>'
        f'<div style="margin-top: 8px;"><strong style="color: #18181b;">Fecha y horario:</strong> {horario_html}</div>'
        f'<div style="margin-top: 8px;"><strong style="color: #18181b;">Filial:</strong> {filial_html}</div>'
        f'{fila_direccion_html}'
        f'</div>'
        f'{bloque_descripcion_html}'
        f'{bloque_adicional_html}'
        f'<div style="border-top: 1px solid #e4e4e7; margin-top: 26px; padding-top: 16px; '
        f'font-size: 15px; line-height: 1.55; color: #52525b;">'
        f'Atentamente,<br>'
        f'<strong style="color: #18181b;">{filial_html}</strong> — '
        f'Sistema Integrado de Gestión Eclesiástica (SIGE)'
        f'</div>'
        f'</div>'
        f'</div>'
        f'</body></html>'
    )

    return asunto, cuerpo_texto, cuerpo_html


def procesar_recordatorio_evento(recordatorio):
    """
    Procesa el envío por correo electrónico de un RecordatorioEvento:
    - Si TEST_EMAIL_ADDRESS está configurado, envía un único correo real de prueba
      exclusivamente a esa dirección con asunto de prueba y sin enviar correos masivos a miembros.
    - En modo normal, envía únicamente a miembros activos de la filial con correo registrado,
      omitiendo miembros sin correo y evitando envíos duplicados.
    - Nunca simula envíos exitosos si SMTP no está configurado o devuelve error.
    """
    evento = recordatorio.evento
    correo_prueba = obtener_correo_prueba()
    modo_prueba = bool(correo_prueba)

    if evento.estado != 'PROGRAMADO':
        recordatorio.estado = 'CANCELADO'
        recordatorio.fecha_procesamiento = timezone.now()
        recordatorio.detalle_resultado = (
            f'No se enviaron correos porque el evento está en estado {evento.estado}.'
        )
        recordatorio.save()
        return {
            'procesado': False,
            'modo_prueba': modo_prueba,
            'correo_prueba': correo_prueba,
            'smtp_configurado': smtp_esta_configurado(),
            'enviados_nuevos': 0,
            'enviados_totales': recordatorio.enviados_exitosos,
            'errores': 0,
            'omitidos_sin_correo': 0,
            'mensaje': recordatorio.detalle_resultado,
        }

    miembros_activos = list(
        Miembro.objects.filter(filial=evento.filial, estado='ACTIVO').order_by('apellidos', 'nombres')
    )
    miembros_con_correo = [
        m for m in miembros_activos if m.correo_electronico and m.correo_electronico.strip()
    ]
    omitidos_sin_correo = len(miembros_activos) - len(miembros_con_correo)

    remitente = (
        (getattr(settings, 'DEFAULT_FROM_EMAIL', '') or '').strip()
        or (getattr(settings, 'EMAIL_HOST_USER', '') or '').strip()
        or 'no-reply@sige.local'
    )

    # --- MODO DE PRUEBA CON DIRECCIÓN FIJA (TEST_EMAIL_ADDRESS) ---
    if modo_prueba:
        if not smtp_esta_configurado():
            detalle_cfg = (
                f'[Modo prueba -> {correo_prueba}] Configuración SMTP no disponible. '
                f'Defina EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD y DEFAULT_FROM_EMAIL.'
            )
            recordatorio.total_destinatarios = 1
            recordatorio.enviados_exitosos = 0
            recordatorio.total_errores = 1
            recordatorio.omitidos_sin_correo = omitidos_sin_correo
            recordatorio.estado = 'CON_ERRORES'
            recordatorio.fecha_procesamiento = timezone.now()
            recordatorio.detalle_resultado = detalle_cfg
            recordatorio.save()
            return {
                'procesado': False,
                'modo_prueba': True,
                'correo_prueba': correo_prueba,
                'smtp_configurado': False,
                'enviados_nuevos': 0,
                'enviados_totales': 0,
                'errores': 1,
                'omitidos_sin_correo': omitidos_sin_correo,
                'mensaje': detalle_cfg,
            }

        asunto, cuerpo, cuerpo_html = construir_cuerpo_correo_evento(
            recordatorio,
            miembro=None,
            es_prueba=True,
            correo_prueba=correo_prueba,
        )
        try:
            cantidad = send_mail(
                subject=asunto,
                message=cuerpo,
                from_email=remitente,
                recipient_list=[correo_prueba],
                fail_silently=False,
                html_message=cuerpo_html,
            )
            if cantidad >= 1:
                recordatorio.total_destinatarios = 1
                recordatorio.enviados_exitosos = 1
                recordatorio.total_errores = 0
                recordatorio.omitidos_sin_correo = omitidos_sin_correo
                recordatorio.estado = 'ENVIADO'
                recordatorio.fecha_procesamiento = timezone.now()
                recordatorio.detalle_resultado = (
                    f'Proceso completado: 1 correo enviado a {correo_prueba}.'
                )
                recordatorio.save()
                return {
                    'procesado': True,
                    'modo_prueba': True,
                    'correo_prueba': correo_prueba,
                    'smtp_configurado': True,
                    'enviados_nuevos': 1,
                    'enviados_totales': 1,
                    'errores': 0,
                    'omitidos_sin_correo': omitidos_sin_correo,
                    'mensaje': recordatorio.detalle_resultado,
                }

            detalle_err = f'[MODO PRUEBA -> {correo_prueba}] El servidor SMTP no confirmó la entrega.'
            recordatorio.total_destinatarios = 1
            recordatorio.enviados_exitosos = 0
            recordatorio.total_errores = 1
            recordatorio.omitidos_sin_correo = omitidos_sin_correo
            recordatorio.estado = 'CON_ERRORES'
            recordatorio.fecha_procesamiento = timezone.now()
            recordatorio.detalle_resultado = detalle_err
            recordatorio.save()
            return {
                'procesado': False,
                'modo_prueba': True,
                'correo_prueba': correo_prueba,
                'smtp_configurado': True,
                'enviados_nuevos': 0,
                'enviados_totales': 0,
                'errores': 1,
                'omitidos_sin_correo': omitidos_sin_correo,
                'mensaje': detalle_err,
            }
        except Exception as exc:
            detalle_err = f'[MODO PRUEBA -> {correo_prueba}] Error SMTP: {exc}'
            recordatorio.total_destinatarios = 1
            recordatorio.enviados_exitosos = 0
            recordatorio.total_errores = 1
            recordatorio.omitidos_sin_correo = omitidos_sin_correo
            recordatorio.estado = 'CON_ERRORES'
            recordatorio.fecha_procesamiento = timezone.now()
            recordatorio.detalle_resultado = detalle_err
            recordatorio.save()
            return {
                'procesado': False,
                'modo_prueba': True,
                'correo_prueba': correo_prueba,
                'smtp_configurado': True,
                'enviados_nuevos': 0,
                'enviados_totales': 0,
                'errores': 1,
                'omitidos_sin_correo': omitidos_sin_correo,
                'mensaje': detalle_err,
            }

    # --- MODO NORMAL (ENVÍO A MIEMBROS CON CORREO DE LA FILIAL) ---
    ya_enviados_ids = set(
        EnvioRecordatorio.objects.filter(
            recordatorio=recordatorio,
            estado='ENVIADO',
        ).values_list('miembro_id', flat=True)
    )
    pendientes = [m for m in miembros_con_correo if m.id not in ya_enviados_ids]

    if not miembros_con_correo:
        recordatorio.total_destinatarios = 0
        recordatorio.enviados_exitosos = 0
        recordatorio.total_errores = 0
        recordatorio.omitidos_sin_correo = omitidos_sin_correo
        recordatorio.estado = 'ENVIADO'
        recordatorio.fecha_procesamiento = timezone.now()
        recordatorio.detalle_resultado = (
            'No existen miembros activos con correo electrónico registrado en la filial.'
        )
        recordatorio.save()
        return {
            'procesado': True,
            'modo_prueba': False,
            'correo_prueba': '',
            'smtp_configurado': smtp_esta_configurado(),
            'enviados_nuevos': 0,
            'enviados_totales': 0,
            'errores': 0,
            'omitidos_sin_correo': omitidos_sin_correo,
            'mensaje': recordatorio.detalle_resultado,
        }

    if not pendientes:
        recordatorio.total_destinatarios = len(miembros_con_correo)
        recordatorio.enviados_exitosos = len(ya_enviados_ids)
        recordatorio.total_errores = 0
        recordatorio.omitidos_sin_correo = omitidos_sin_correo
        recordatorio.estado = 'ENVIADO'
        recordatorio.fecha_procesamiento = timezone.now()
        recordatorio.detalle_resultado = (
            'Todos los destinatarios con correo ya habían recibido este recordatorio previamente.'
        )
        recordatorio.save()
        return {
            'procesado': True,
            'modo_prueba': False,
            'correo_prueba': '',
            'smtp_configurado': smtp_esta_configurado(),
            'enviados_nuevos': 0,
            'enviados_totales': len(ya_enviados_ids),
            'errores': 0,
            'omitidos_sin_correo': omitidos_sin_correo,
            'mensaje': recordatorio.detalle_resultado,
        }

    if not smtp_esta_configurado():
        detalle_cfg = (
            'Configuración SMTP no disponible. Defina EMAIL_HOST, EMAIL_PORT, '
            'EMAIL_HOST_USER, EMAIL_HOST_PASSWORD y DEFAULT_FROM_EMAIL en el entorno.'
        )
        for miembro in pendientes:
            EnvioRecordatorio.objects.update_or_create(
                recordatorio=recordatorio,
                miembro=miembro,
                defaults={
                    'correo_destino': miembro.correo_electronico.strip(),
                    'estado': 'ERROR',
                    'detalle_error': detalle_cfg,
                },
            )
        recordatorio.total_destinatarios = len(miembros_con_correo)
        recordatorio.enviados_exitosos = len(ya_enviados_ids)
        recordatorio.total_errores = len(pendientes)
        recordatorio.omitidos_sin_correo = omitidos_sin_correo
        recordatorio.estado = 'CON_ERRORES'
        recordatorio.fecha_procesamiento = timezone.now()
        recordatorio.detalle_resultado = detalle_cfg
        recordatorio.save()
        return {
            'procesado': False,
            'modo_prueba': False,
            'correo_prueba': '',
            'smtp_configurado': False,
            'enviados_nuevos': 0,
            'enviados_totales': len(ya_enviados_ids),
            'errores': len(pendientes),
            'omitidos_sin_correo': omitidos_sin_correo,
            'mensaje': detalle_cfg,
        }

    enviados_nuevos = 0
    errores = 0
    ultimo_error = ''

    for miembro in pendientes:
        correo = miembro.correo_electronico.strip()
        asunto, cuerpo, cuerpo_html = construir_cuerpo_correo_evento(recordatorio, miembro=miembro)
        try:
            cantidad = send_mail(
                subject=asunto,
                message=cuerpo,
                from_email=remitente,
                recipient_list=[correo],
                fail_silently=False,
                html_message=cuerpo_html,
            )
            if cantidad >= 1:
                EnvioRecordatorio.objects.update_or_create(
                    recordatorio=recordatorio,
                    miembro=miembro,
                    defaults={
                        'correo_destino': correo,
                        'estado': 'ENVIADO',
                        'detalle_error': '',
                    },
                )
                enviados_nuevos += 1
            else:
                errores += 1
                ultimo_error = 'El servidor de correo no confirmó la entrega del mensaje.'
                EnvioRecordatorio.objects.update_or_create(
                    recordatorio=recordatorio,
                    miembro=miembro,
                    defaults={
                        'correo_destino': correo,
                        'estado': 'ERROR',
                        'detalle_error': ultimo_error,
                    },
                )
        except Exception as exc:
            errores += 1
            ultimo_error = str(exc)
            EnvioRecordatorio.objects.update_or_create(
                recordatorio=recordatorio,
                miembro=miembro,
                defaults={
                    'correo_destino': correo,
                    'estado': 'ERROR',
                    'detalle_error': ultimo_error,
                },
            )

    enviados_totales = len(ya_enviados_ids) + enviados_nuevos
    recordatorio.total_destinatarios = len(miembros_con_correo)
    recordatorio.enviados_exitosos = enviados_totales
    recordatorio.total_errores = errores
    recordatorio.omitidos_sin_correo = omitidos_sin_correo
    recordatorio.fecha_procesamiento = timezone.now()

    if errores == 0:
        recordatorio.estado = 'ENVIADO'
        recordatorio.detalle_resultado = (
            f'Proceso completado: {enviados_nuevos} correos enviados, '
            f'{omitidos_sin_correo} miembros omitidos sin correo.'
        )
    else:
        recordatorio.estado = 'CON_ERRORES'
        recordatorio.detalle_resultado = (
            f'Proceso finalizado con observaciones: {enviados_nuevos} enviados, '
            f'{errores} errores ({ultimo_error}), {omitidos_sin_correo} omitidos sin correo.'
        )

    recordatorio.save()
    return {
        'procesado': True,
        'modo_prueba': False,
        'correo_prueba': '',
        'smtp_configurado': True,
        'enviados_nuevos': enviados_nuevos,
        'enviados_totales': enviados_totales,
        'errores': errores,
        'omitidos_sin_correo': omitidos_sin_correo,
        'mensaje': recordatorio.detalle_resultado,
    }


def procesar_recordatorios_pendientes(incluir_con_errores=False):
    """
    Procesa todos los recordatorios cuya fecha_programada ya se cumplió
    para eventos en estado PROGRAMADO.
    """
    ahora = timezone.now()
    estados = ['PENDIENTE', 'CON_ERRORES'] if incluir_con_errores else ['PENDIENTE']
    pendientes = RecordatorioEvento.objects.select_related('evento', 'evento__filial').filter(
        estado__in=estados,
        fecha_programada__lte=ahora,
        evento__estado='PROGRAMADO',
    )

    resultados = []
    total_enviados = 0
    total_errores = 0
    for rec in pendientes:
        res = procesar_recordatorio_evento(rec)
        total_enviados += res['enviados_nuevos']
        total_errores += res['errores']
        resultados.append((rec, res))

    return {
        'recordatorios_procesados': len(resultados),
        'total_enviados': total_enviados,
        'total_errores': total_errores,
        'detalle': resultados,
    }
