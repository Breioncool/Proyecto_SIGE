from django.core.management.base import BaseCommand
from apps.core.models import Rol

class Command(BaseCommand):
    help = 'Carga los roles iniciales del sistema (ADMINISTRADOR, SECRETARIO, TESORERO, PASTOR)'

    def handle(self, *args, **kwargs):
        roles_iniciales = [
            'ADMINISTRADOR',
            'SECRETARIO',
            'TESORERO',
            'PASTOR'
        ]

        creados = 0
        for nombre in roles_iniciales:
            rol, created = Rol.objects.get_or_create(nombre=nombre)
            if created:
                creados += 1
                self.stdout.write(self.style.SUCCESS(f'Rol creado: {nombre}'))
            else:
                self.stdout.write(f'Rol ya existente: {nombre}')

        self.stdout.write(self.style.SUCCESS(f'Proceso completado. {creados} roles nuevos creados.'))
