from datetime import date
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Sum, Count, Q
from apps.core.models import Filial, Usuario
from apps.tesoreria.models import ReciboIngreso, Egreso
from apps.tesoreria.forms import ReciboIngresoForm, EgresoForm, AnularMovimientoForm
from apps.tesoreria.services import obtener_siguiente_numero_recibo, calcular_saldo_operativo
from apps.core.permissions import acceso_lectura_tesoreria, acceso_escritura_tesoreria

@acceso_lectura_tesoreria
def dashboard_tesoreria(request):
    filial_id = request.GET.get('filial')
    if filial_id:
        filial = Filial.objects.filter(id=filial_id).first()
    else:
        filial = getattr(request.user, 'filial', None) or Filial.objects.first()

    if not filial:
        return render(request, 'tesoreria/dashboard.html', {'error': 'No hay filiales registradas'})

    filiales = Filial.objects.filter(activa=True).order_by('nombre')
    saldo = calcular_saldo_operativo(filial)

    # Métricas adicionales de tesorería
    qs_ingresos_filial = ReciboIngreso.objects.filter(filial=filial)
    qs_egresos_filial = Egreso.objects.filter(filial=filial)

    total_ingresos_emitidos = qs_ingresos_filial.filter(estado='EMITIDO').aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
    total_egresos_registrados = qs_egresos_filial.filter(estado='REGISTRADO').aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
    cantidad_ingresos_emitidos = qs_ingresos_filial.filter(estado='EMITIDO').count()
    cantidad_egresos_registrados = qs_egresos_filial.filter(estado='REGISTRADO').count()
    cantidad_anulados = qs_ingresos_filial.filter(estado='ANULADO').count() + qs_egresos_filial.filter(estado='ANULADO').count()
    
    # Últimos 10 ingresos y egresos
    ingresos = qs_ingresos_filial.select_related('miembro').order_by('-fecha_emision', '-id')[:10]
    egresos = qs_egresos_filial.order_by('-fecha_gasto', '-id')[:10]
    
    return render(request, 'tesoreria/dashboard.html', {
        'filial': filial,
        'filiales': filiales,
        'saldo': saldo,
        'total_ingresos_emitidos': total_ingresos_emitidos,
        'total_egresos_registrados': total_egresos_registrados,
        'cantidad_ingresos_emitidos': cantidad_ingresos_emitidos,
        'cantidad_egresos_registrados': cantidad_egresos_registrados,
        'cantidad_anulados': cantidad_anulados,
        'ingresos': ingresos,
        'egresos': egresos,
    })

@acceso_escritura_tesoreria
def emitir_recibo(request):
    if request.method == 'POST':
        form = ReciboIngresoForm(request.POST)
        if form.is_valid():
            recibo = form.save(commit=False)
            recibo.numero_recibo = obtener_siguiente_numero_recibo(recibo.filial)
            recibo.usuario = request.user if request.user.is_authenticated else Usuario.objects.first()
            recibo.save()
            messages.success(request, f'Recibo #{recibo.numero_recibo} emitido correctamente.')
            return redirect('imprimir_recibo', id=recibo.id)
    else:
        form = ReciboIngresoForm()
    
    return render(request, 'tesoreria/emitir_recibo.html', {'form': form})

@acceso_escritura_tesoreria
def registrar_egreso(request):
    if request.method == 'POST':
        form = EgresoForm(request.POST)
        if form.is_valid():
            egreso = form.save(commit=False)
            egreso.usuario = request.user if request.user.is_authenticated else Usuario.objects.first()
            egreso.save()
            messages.success(request, 'Egreso registrado correctamente.')
            return redirect('dashboard_tesoreria')
    else:
        form = EgresoForm()
    
    return render(request, 'tesoreria/registrar_egreso.html', {'form': form})

@acceso_escritura_tesoreria
def anular_ingreso(request, id):
    recibo = get_object_or_404(ReciboIngreso, id=id)
    if recibo.estado == 'ANULADO':
        messages.warning(request, f'El recibo #{recibo.numero_recibo} ya se encuentra anulado.')
        return redirect('dashboard_tesoreria')
    if request.method == 'POST':
        form = AnularMovimientoForm(request.POST)
        if form.is_valid():
            recibo.estado = 'ANULADO'
            recibo.motivo_anulacion = form.cleaned_data['motivo_anulacion']
            recibo.fecha_anulacion = date.today()
            recibo.save()
            messages.success(request, f'Recibo #{recibo.numero_recibo} anulado correctamente.')
            return redirect('dashboard_tesoreria')
    else:
        form = AnularMovimientoForm()
    
    return render(request, 'tesoreria/anular.html', {'form': form, 'tipo': 'Ingreso', 'obj': recibo})

@acceso_escritura_tesoreria
def anular_egreso(request, id):
    egreso = get_object_or_404(Egreso, id=id)
    if egreso.estado == 'ANULADO':
        messages.warning(request, 'Este egreso ya se encuentra anulado.')
        return redirect('dashboard_tesoreria')
    if request.method == 'POST':
        form = AnularMovimientoForm(request.POST)
        if form.is_valid():
            egreso.estado = 'ANULADO'
            egreso.motivo_anulacion = form.cleaned_data['motivo_anulacion']
            egreso.fecha_anulacion = date.today()
            egreso.save()
            messages.success(request, 'Egreso anulado correctamente.')
            return redirect('dashboard_tesoreria')
    else:
        form = AnularMovimientoForm()
    
    return render(request, 'tesoreria/anular.html', {'form': form, 'tipo': 'Egreso', 'obj': egreso})

@acceso_lectura_tesoreria
def imprimir_recibo(request, id):
    recibo = get_object_or_404(ReciboIngreso, id=id)
    return render(request, 'tesoreria/imprimir_recibo.html', {'recibo': recibo})

@acceso_lectura_tesoreria
def reportes_tesoreria(request):
    tipo_reporte = request.GET.get('tipo', 'balance')
    filiales = Filial.objects.all().order_by('nombre')
    filial_id = request.GET.get('filial', '')
    fecha_desde = request.GET.get('desde', '')
    fecha_hasta = request.GET.get('hasta', '')
    concepto_filtro = request.GET.get('concepto', '')
    categoria_filtro = request.GET.get('categoria', '')

    filial_seleccionada = Filial.objects.filter(id=filial_id).first() if filial_id else None

    qs_ingresos = ReciboIngreso.objects.select_related('filial', 'miembro', 'usuario').all()
    qs_egresos = Egreso.objects.select_related('filial', 'usuario').all()

    if filial_id:
        qs_ingresos = qs_ingresos.filter(filial_id=filial_id)
        qs_egresos = qs_egresos.filter(filial_id=filial_id)

    if fecha_desde:
        qs_ingresos = qs_ingresos.filter(fecha_emision__gte=fecha_desde)
        qs_egresos = qs_egresos.filter(fecha_gasto__gte=fecha_desde)

    if fecha_hasta:
        qs_ingresos = qs_ingresos.filter(fecha_emision__lte=fecha_hasta)
        qs_egresos = qs_egresos.filter(fecha_gasto__lte=fecha_hasta)

    # Totales de ingresos válidos vs anulados
    ingresos_validos = qs_ingresos.filter(estado='EMITIDO')
    total_ingresos = ingresos_validos.aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
    cant_ingresos = ingresos_validos.count()

    ingresos_anulados = qs_ingresos.filter(estado='ANULADO')
    total_ingresos_anulados = ingresos_anulados.aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
    cant_ingresos_anulados = ingresos_anulados.count()

    # Totales de egresos válidos vs anulados
    egresos_validos = qs_egresos.filter(estado='REGISTRADO')
    total_egresos = egresos_validos.aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
    cant_egresos = egresos_validos.count()

    egresos_anulados = qs_egresos.filter(estado='ANULADO')
    total_egresos_anulados = egresos_anulados.aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
    cant_egresos_anulados = egresos_anulados.count()

    saldo_periodo = total_ingresos - total_egresos

    # Título y Subtítulo dinámico
    sede_txt = f" - {filial_seleccionada.nombre.upper()}" if filial_seleccionada else " - CONSOLIDADO GENERAL"
    if tipo_reporte == 'ingresos':
        con_txt = f" ({dict(ReciboIngreso.CONCEPTO_CHOICES).get(concepto_filtro, concepto_filtro)})" if concepto_filtro else ""
        titulo_reporte = f"REPORTE DE INGRESOS{con_txt}{sede_txt}"
        subtitulo_reporte = "Detalle y resumen de aportes recaudados según el concepto y rango de fechas seleccionado."
    elif tipo_reporte == 'egresos':
        cat_txt = f" ({dict(Egreso.CATEGORIA_CHOICES).get(categoria_filtro, categoria_filtro)})" if categoria_filtro else ""
        titulo_reporte = f"REPORTE DE GASTOS Y EGRESOS{cat_txt}{sede_txt}"
        subtitulo_reporte = "Detalle y justificación de fondos utilizados según categoría y período seleccionado."
    elif tipo_reporte == 'top_aportantes':
        titulo_reporte = f"REPORTE DE MAYORES APORTES NOMINALES{sede_txt}"
        subtitulo_reporte = "Resumen de aportes identificados por miembro para auditoría y certificación contable."
    elif tipo_reporte == 'anulados':
        titulo_reporte = f"REPORTE DE MOVIMIENTOS ANULADOS{sede_txt}"
        subtitulo_reporte = "Detalle de recibos de ingreso y egresos anulados con su fecha y motivo de justificación."
    else:
        titulo_reporte = f"INFORME DE BALANCE CONTABLE Y FONDOS{sede_txt}"
        subtitulo_reporte = "Estado consolidado de ingresos, egresos y superávit operativo del período."

    # Datos específicos si se filtra por Ingresos
    if concepto_filtro:
        ingresos_especificos = ingresos_validos.filter(concepto=concepto_filtro).order_by('-fecha_emision', '-id')
    else:
        ingresos_especificos = ingresos_validos.order_by('-fecha_emision', '-id')

    total_ingresos_especificos = ingresos_especificos.aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
    cant_ingresos_especificos = ingresos_especificos.count()

    # Datos específicos si se filtra por Egresos
    if categoria_filtro:
        egresos_especificos = egresos_validos.filter(categoria=categoria_filtro).order_by('-fecha_gasto', '-id')
    else:
        egresos_especificos = egresos_validos.order_by('-fecha_gasto', '-id')

    total_egresos_especificos = egresos_especificos.aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
    cant_egresos_especificos = egresos_especificos.count()

    # Desgloses para el balance general
    desglose_ingresos = []
    for cod, label in ReciboIngreso.CONCEPTO_CHOICES:
        sub_qs = ingresos_validos.filter(concepto=cod)
        sub_total = sub_qs.aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
        sub_cant = sub_qs.count()
        porcentaje = (sub_total / total_ingresos * 100) if total_ingresos > 0 else Decimal('0.0')
        desglose_ingresos.append({
            'codigo': cod,
            'label': label,
            'total': sub_total,
            'cantidad': sub_cant,
            'porcentaje': round(porcentaje, 1),
        })

    desglose_egresos = []
    for cod, label in Egreso.CATEGORIA_CHOICES:
        sub_qs = egresos_validos.filter(categoria=cod)
        sub_total = sub_qs.aggregate(t=Sum('monto'))['t'] or Decimal('0.00')
        sub_cant = sub_qs.count()
        porcentaje = (sub_total / total_egresos * 100) if total_egresos > 0 else Decimal('0.0')
        desglose_egresos.append({
            'codigo': cod,
            'label': label,
            'total': sub_total,
            'cantidad': sub_cant,
            'porcentaje': round(porcentaje, 1),
        })

    # Top aportantes
    top_aportantes = (
        ingresos_validos.filter(miembro__isnull=False)
        .values('miembro__id', 'miembro__dni', 'miembro__nombres', 'miembro__apellidos', 'filial__nombre')
        .annotate(total_aportado=Sum('monto'), cantidad=Count('id'))
        .order_by('-total_aportado')[:10]
    )

    return render(request, 'tesoreria/reportes.html', {
        'tipo_reporte': tipo_reporte,
        'filiales': filiales,
        'filial_id': filial_id,
        'filial_seleccionada': filial_seleccionada,
        'fecha_desde': fecha_desde,
        'fecha_hasta': fecha_hasta,
        'concepto_filtro': concepto_filtro,
        'categoria_filtro': categoria_filtro,
        'conceptos_choices': ReciboIngreso.CONCEPTO_CHOICES,
        'categorias_choices': Egreso.CATEGORIA_CHOICES,
        'titulo_reporte': titulo_reporte,
        'subtitulo_reporte': subtitulo_reporte,
        'total_ingresos': total_ingresos,
        'cant_ingresos': cant_ingresos,
        'total_egresos': total_egresos,
        'cant_egresos': cant_egresos,
        'saldo_periodo': saldo_periodo,
        'total_ingresos_anulados': total_ingresos_anulados,
        'cant_ingresos_anulados': cant_ingresos_anulados,
        'total_egresos_anulados': total_egresos_anulados,
        'cant_egresos_anulados': cant_egresos_anulados,
        'ingresos_anulados': ingresos_anulados.order_by('-fecha_anulacion', '-id'),
        'egresos_anulados': egresos_anulados.order_by('-fecha_anulacion', '-id'),
        'desglose_ingresos': desglose_ingresos,
        'desglose_egresos': desglose_egresos,
        'top_aportantes': top_aportantes,
        'ingresos_especificos': ingresos_especificos,
        'total_ingresos_especificos': total_ingresos_especificos,
        'cant_ingresos_especificos': cant_ingresos_especificos,
        'egresos_especificos': egresos_especificos,
        'total_egresos_especificos': total_egresos_especificos,
        'cant_egresos_especificos': cant_egresos_especificos,
    })
