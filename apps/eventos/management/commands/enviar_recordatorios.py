from django.core.management.base import BaseCommand
from apps.eventos.services import (
    obtener_correo_prueba,
    procesar_recordatorios_pendientes,
    smtp_esta_configurado,
)


class Command(BaseCommand):
    help = 'Procesa y envía por correo electrónico los recordatorios pendientes de eventos programados.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reintentar-errores',
            action='store_true',
            help='Reintenta también los recordatorios con errores previos (sin reenviar a quienes ya lo recibieron).',
        )

    def handle(self, *args, **options):
        incluir_errores = options.get('reintentar_errores', False)

        if not smtp_esta_configurado():
            self.stdout.write(self.style.WARNING(
                'Advertencia: La configuración SMTP en variables de entorno está incompleta '
                '(EMAIL_HOST / DEFAULT_FROM_EMAIL).'
            ))

        resumen = procesar_recordatorios_pendientes(incluir_con_errores=incluir_errores)
        procesados = resumen['recordatorios_procesados']

        if procesados == 0:
            self.stdout.write('No hay recordatorios pendientes vencidos para procesar.')
            return

        for rec, res in resumen['detalle']:
            linea = (
                f"[{rec.evento.nombre} - {rec.get_tipo_recordatorio_display()}] "
                f"Enviados: {res['enviados_nuevos']} | "
                f"Errores: {res['errores']} | "
                f"Omitidos sin correo: {res['omitidos_sin_correo']}"
            )
            if res['errores'] == 0:
                self.stdout.write(self.style.SUCCESS(linea))
            else:
                self.stdout.write(self.style.ERROR(linea))

        self.stdout.write(
            f"Resumen final: {procesados} recordatorio(s) procesado(s), "
            f"{resumen['total_enviados']} correo(s) enviado(s), "
            f"{resumen['total_errores']} error(es)."
        )
