from decimal import Decimal
from django.db.models import Max, Sum
from apps.tesoreria.models import ReciboIngreso, Egreso

def obtener_siguiente_numero_recibo(filial):
    """
    Busca el número máximo de recibo existente para una filial.
    Si no hay recibos, retorna 1.
    Si hay, retorna el máximo + 1.
    Garantiza que no se reutilicen los números de recibos anulados.
    """
    resultado = ReciboIngreso.objects.filter(filial=filial).aggregate(Max('numero_recibo'))
    max_numero = resultado['numero_recibo__max']
    
    if max_numero is None:
        return 1
    return max_numero + 1

def calcular_saldo_operativo(filial):
    """
    Calcula el saldo de caja sumando recibos 'EMITIDO' y restando egresos 'REGISTRADO'.
    Ignora cualquier movimiento en estado 'ANULADO'.
    """
    ingresos = ReciboIngreso.objects.filter(
        filial=filial, estado='EMITIDO'
    ).aggregate(Sum('monto'))['monto__sum'] or Decimal('0.00')
    
    egresos = Egreso.objects.filter(
        filial=filial, estado='REGISTRADO'
    ).aggregate(Sum('monto'))['monto__sum'] or Decimal('0.00')
    
    return ingresos - egresos
