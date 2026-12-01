import base64
import uuid
from io import BytesIO
from PIL import Image
from pyzbar.pyzbar import decode as decode_qr
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Count, Q
from apps.core.models import Filial
from apps.miembros.models import Miembro
from apps.miembros.forms import MiembroForm
from apps.miembros.services import generar_qr_miembro
from apps.core.permissions import acceso_lectura_miembros, acceso_escritura_miembros

@acceso_lectura_miembros
def lista_miembros(request):
    query = request.GET.get('q', '').strip()
    filial_id = request.GET.get('filial', '')
    estado_filtro = request.GET.get('estado', '')

    qs = Miembro.objects.select_related('filial').all()

    if query:
        qs = qs.filter(
            Q(uuid__icontains=query) |
            Q(dni__icontains=query) |
            Q(nombres__icontains=query) |
            Q(apellidos__icontains=query)
        )
    if filial_id:
        qs = qs.filter(filial_id=filial_id)
    if estado_filtro:
        qs = qs.filter(estado=estado_filtro)

    # Conteo general de métricas
    todos_miembros = Miembro.objects.all()
    total_general = todos_miembros.count()
    activos_count = todos_miembros.filter(estado='ACTIVO').count()
    inactivos_count = todos_miembros.filter(estado='INACTIVO').count()
    fallecidos_count = todos_miembros.filter(estado='FALLECIDO').count()
    comision_count = todos_miembros.filter(estado='ACTIVO', es_comision_directiva=True).count()

    filiales = Filial.objects.filter(activa=True).order_by('nombre')

    return render(request, 'miembros/listado.html', {
        'miembros': qs.order_by('-fecha_alta', '-id'),
        'query': query,
        'filial_id': filial_id,
        'estado_filtro': estado_filtro,
        'filiales': filiales,
        'total_general': total_general,
        'activos_count': activos_count,
        'inactivos_count': inactivos_count,
        'fallecidos_count': fallecidos_count,
        'comision_count': comision_count,
    })

@acceso_escritura_miembros
def alta_miembro(request):
    if request.method == 'POST':
        form = MiembroForm(request.POST, user=request.user)
        if form.is_valid():
            miembro = form.save()
            messages.success(request, f'Miembro {miembro.nombres} {miembro.apellidos} registrado exitosamente.')
            if 'imprimir' in request.POST:
                return redirect('credencial_miembro', uuid=miembro.uuid)
            return redirect('lista_miembros')
    else:
        form = MiembroForm(user=request.user)
    
    return render(request, 'miembros/alta.html', {'form': form})

@acceso_escritura_miembros
def modificar_miembro(request, uuid):
    miembro = get_object_or_404(Miembro, uuid=uuid)
    if request.method == 'POST':
        form = MiembroForm(request.POST, instance=miembro, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f'Ficha de {miembro.nombres} {miembro.apellidos} actualizada exitosamente.')
            return redirect('lista_miembros')
    else:
        form = MiembroForm(instance=miembro, user=request.user)
    
    return render(request, 'miembros/modificar.html', {'form': form, 'miembro': miembro})

@acceso_lectura_miembros
def credencial_miembro(request, uuid):
    miembro = get_object_or_404(Miembro, uuid=uuid)
    
    # Generar QR
    imagen_qr = generar_qr_miembro(miembro.uuid)
    
    # Convertir la imagen PIL a Base64 para incluirla en el HTML
    buffer = BytesIO()
    imagen_qr.save(buffer, format="PNG")
    imagen_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
    qr_data_uri = f"data:image/png;base64,{imagen_base64}"
    
    return render(request, 'miembros/credencial.html', {
        'miembro': miembro,
        'qr_data_uri': qr_data_uri
    })

@acceso_lectura_miembros
def reportes_miembros(request):
    tipo_reporte = request.GET.get('tipo', 'padron')
    filial_id = request.GET.get('filial', '')
    estado_filtro = request.GET.get('estado', '')
    solo_directiva = request.GET.get('directiva', '') == '1'

    filiales = Filial.objects.all().order_by('nombre')
    filial_seleccionada = Filial.objects.filter(id=filial_id).first() if filial_id else None

    # Título y Subtítulo dinámico según los filtros elegidos
    if tipo_reporte == 'censo':
        sede_label = f" - {filial_seleccionada.nombre.upper()}" if filial_seleccionada else ""
        estado_label = f" ({estado_filtro})" if estado_filtro else ""
        titulo_reporte = f"CENSO ESTADÍSTICO Y COMPARATIVO POR FILIALES{sede_label}{estado_label}"
        subtitulo_reporte = "Distribución y porcentaje de miembros en las diferentes sedes de la organización."
    elif tipo_reporte == 'directiva' or solo_directiva:
        titulo_filial = f" - {filial_seleccionada.nombre.upper()}" if filial_seleccionada else " - ÁMBITO REGIONAL"
        titulo_reporte = f"NÓMINA OFICIAL DE COMISIÓN DIRECTIVA{titulo_filial}"
        subtitulo_reporte = "Integrantes activos habilitados formalmente con responsabilidades de gestión institucional."
    else:
        # Padrón con filtros específicos (ej: solo activos de tal filial)
        estado_label = f" ({estado_filtro})" if estado_filtro else ""
        if estado_filtro == 'ACTIVO':
            desc_estado = "MIEMBROS ACTIVOS"
        elif estado_filtro == 'INACTIVO':
            desc_estado = "MIEMBROS INACTIVOS"
        elif estado_filtro == 'FALLECIDO':
            desc_estado = "REGISTRO HISTÓRICO DE MIEMBROS FALLECIDOS"
        else:
            desc_estado = "PADRÓN GENERAL DE MIEMBROS"
        
        sede_label = f" - {filial_seleccionada.nombre.upper()}" if filial_seleccionada else " - CONSOLIDADO GENERAL"
        titulo_reporte = f"INFORME DE {desc_estado}{sede_label}"
        subtitulo_reporte = f"Listado oficial con acreditación y quórum institucional para el alcance seleccionado."

    # Datos para Censo comparativo (respetando los filtros de filial y estado)
    qs_censo = Filial.objects.all()
    if filial_id:
        qs_censo = qs_censo.filter(id=filial_id)

    if estado_filtro:
        censo_filiales = qs_censo.annotate(
            total=Count('miembro', filter=Q(miembro__estado=estado_filtro)),
            activos=Count('miembro', filter=Q(miembro__estado='ACTIVO')) if estado_filtro == 'ACTIVO' else Count('miembro', filter=Q(pk__isnull=True)),
            inactivos=Count('miembro', filter=Q(miembro__estado='INACTIVO')) if estado_filtro == 'INACTIVO' else Count('miembro', filter=Q(pk__isnull=True)),
            fallecidos=Count('miembro', filter=Q(miembro__estado='FALLECIDO')) if estado_filtro == 'FALLECIDO' else Count('miembro', filter=Q(pk__isnull=True)),
            directivos=Count('miembro', filter=Q(miembro__estado='ACTIVO', miembro__es_comision_directiva=True)) if estado_filtro == 'ACTIVO' else Count('miembro', filter=Q(pk__isnull=True)),
        ).order_by('nombre')
    else:
        censo_filiales = qs_censo.annotate(
            total=Count('miembro'),
            activos=Count('miembro', filter=Q(miembro__estado='ACTIVO')),
            inactivos=Count('miembro', filter=Q(miembro__estado='INACTIVO')),
            fallecidos=Count('miembro', filter=Q(miembro__estado='FALLECIDO')),
            directivos=Count('miembro', filter=Q(miembro__estado='ACTIVO', miembro__es_comision_directiva=True)),
        ).order_by('nombre')

    # Datos para Padrón Filtrado
    qs = Miembro.objects.select_related('filial').all()
    if filial_id:
        qs = qs.filter(filial_id=filial_id)
    if estado_filtro:
        qs = qs.filter(estado=estado_filtro)
    if tipo_reporte == 'directiva' or solo_directiva:
        qs = qs.filter(estado='ACTIVO', es_comision_directiva=True)

    miembros_reporte = qs.order_by('apellidos', 'nombres')

    # Métricas resumidas del reporte seleccionado
    total_filtrado = miembros_reporte.count()
    activos_filtrados = miembros_reporte.filter(estado='ACTIVO').count()
    inactivos_filtrados = miembros_reporte.filter(estado='INACTIVO').count()
    directivos_filtrados = miembros_reporte.filter(estado='ACTIVO', es_comision_directiva=True).count()
    fallecidos_filtrados = miembros_reporte.filter(estado='FALLECIDO').count()

    total_general = Miembro.objects.count()
    pct_sobre_general = round((total_filtrado / total_general * 100), 1) if total_general > 0 else 0

    return render(request, 'miembros/reportes.html', {
        'tipo_reporte': tipo_reporte,
        'filiales': filiales,
        'filial_id': filial_id,
        'filial_seleccionada': filial_seleccionada,
        'estado_filtro': estado_filtro,
        'solo_directiva': solo_directiva,
        'titulo_reporte': titulo_reporte,
        'subtitulo_reporte': subtitulo_reporte,
        'miembros_reporte': miembros_reporte,
        'censo_filiales': censo_filiales,
        'total_filtrado': total_filtrado,
        'activos_filtrados': activos_filtrados,
        'inactivos_filtrados': inactivos_filtrados,
        'directivos_filtrados': directivos_filtrados,
        'fallecidos_filtrados': fallecidos_filtrados,
        'pct_sobre_general': pct_sobre_general,
    })

@acceso_lectura_miembros
def verificar_qr_miembro(request):
    miembro_verificado = None
    uuid_consultado = ''
    error_verificacion = None

    if request.method == 'POST':
        imagen_file = request.FILES.get('imagen_qr')
        if imagen_file:
            try:
                imagen = Image.open(imagen_file)
                decoded = decode_qr(imagen)
                if decoded:
                    uuid_consultado = decoded[0].data.decode('utf-8').strip()
                else:
                    error_verificacion = "No se pudo detectar un código QR válido en la imagen subida."
            except Exception:
                error_verificacion = "No se pudo detectar un código QR válido en la imagen subida."
        else:
            error_verificacion = "No se pudo detectar un código QR válido en la imagen subida."
    elif request.method == 'GET' and 'uuid' in request.GET:
        uuid_consultado = request.GET.get('uuid', '').strip()

    if uuid_consultado and not error_verificacion:
        try:
            uuid_val = uuid.UUID(uuid_consultado)
            miembro_verificado = Miembro.objects.select_related('filial').filter(uuid=uuid_val).first()
            if not miembro_verificado:
                error_verificacion = "El código QR o UUID proporcionado no corresponde a ningún miembro registrado en el sistema."
        except (ValueError, TypeError):
            error_verificacion = "El código QR o UUID proporcionado no corresponde a ningún miembro registrado en el sistema."

    return render(request, 'miembros/verificar_qr.html', {
        'miembro_verificado': miembro_verificado,
        'uuid_consultado': uuid_consultado,
        'error_verificacion': error_verificacion,
    })
