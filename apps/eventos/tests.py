from datetime import timedelta
from io import BytesIO
from smtplib import SMTPException
from unittest.mock import patch

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.core.models import Filial, Rol, Usuario
from apps.miembros.models import Miembro
from apps.miembros.services import generar_qr_miembro
from apps.eventos.models import Asistencia, EnvioRecordatorio, Evento, RecordatorioEvento


class EventosBaseTestCase(TestCase):
    def setUp(self):
        self.filial_central = Filial.objects.create(
            nombre='Filial Central',
            direccion='Av. Rivadavia 1000',
            correo_electronico='central@sige.org',
        )
        self.filial_norte = Filial.objects.create(
            nombre='Filial Norte',
            direccion='Av. Maipú 500',
            correo_electronico='norte@sige.org',
        )

        self.rol_admin = Rol.objects.create(nombre='ADMINISTRADOR')
        self.rol_sec = Rol.objects.create(nombre='SECRETARIO')
        self.rol_pas = Rol.objects.create(nombre='PASTOR')
        self.rol_tes = Rol.objects.create(nombre='TESORERO')

        self.admin_user = Usuario.objects.create_user(
            username='admin_ev', password='123', rol=self.rol_admin
        )
        self.secretario = Usuario.objects.create_user(
            username='sec_ev', password='123', rol=self.rol_sec, filial=self.filial_central
        )
        self.pastor = Usuario.objects.create_user(
            username='pas_ev', password='123', rol=self.rol_pas, filial=self.filial_central
        )
        self.tesorero = Usuario.objects.create_user(
            username='tes_ev', password='123', rol=self.rol_tes, filial=self.filial_central
        )

        self.miembro_1 = Miembro.objects.create(
            filial=self.filial_central,
            dni='30111222',
            nombres='Ana',
            apellidos='Gómez',
            correo_electronico='ana.gomez@correo.org',
            estado='ACTIVO',
        )
        self.miembro_2 = Miembro.objects.create(
            filial=self.filial_central,
            dni='30333444',
            nombres='Bruno',
            apellidos='Pérez',
            correo_electronico='',  # Sin correo registrado
            estado='ACTIVO',
        )
        self.miembro_3 = Miembro.objects.create(
            filial=self.filial_central,
            dni='30555666',
            nombres='Carla',
            apellidos='Ruiz',
            correo_electronico='carla.ruiz@correo.org',
            estado='ACTIVO',
        )
        self.miembro_otra_filial = Miembro.objects.create(
            filial=self.filial_norte,
            dni='30777888',
            nombres='Diego',
            apellidos='Norte',
            correo_electronico='diego@correo.org',
            estado='ACTIVO',
        )


class GestionEventosTests(EventosBaseTestCase):
    def test_crear_editar_cancelar_y_consultar_eventos_anteriores(self):
        self.client.force_login(self.secretario)
        inicio = timezone.localtime(timezone.now() + timedelta(days=3)).replace(second=0, microsecond=0)
        fin = inicio + timedelta(hours=2)

        # 1. Crear evento asociado a filial
        res_crear = self.client.post('/eventos/crear/', {
            'nombre': 'Asamblea General Anual',
            'descripcion': 'Revisión de memoria institucional.',
            'fecha_inicio': inicio.strftime('%Y-%m-%dT%H:%M'),
            'fecha_fin': fin.strftime('%Y-%m-%dT%H:%M'),
            'filial': self.filial_central.id,
            'responsable': self.secretario.id,
            'estado': 'PROGRAMADO',
        })
        self.assertEqual(res_crear.status_code, 302)
        evento = Evento.objects.get(nombre='Asamblea General Anual')
        self.assertEqual(evento.filial, self.filial_central)
        self.assertEqual(evento.estado, 'PROGRAMADO')

        # 2. Editar evento
        res_editar = self.client.post(f'/eventos/{evento.id}/editar/', {
            'nombre': 'Asamblea General Ordinaria',
            'descripcion': 'Temario actualizado.',
            'fecha_inicio': inicio.strftime('%Y-%m-%dT%H:%M'),
            'fecha_fin': fin.strftime('%Y-%m-%dT%H:%M'),
            'filial': self.filial_central.id,
            'responsable': self.secretario.id,
            'estado': 'PROGRAMADO',
        })
        self.assertEqual(res_editar.status_code, 302)
        evento.refresh_from_db()
        self.assertEqual(evento.nombre, 'Asamblea General Ordinaria')

        # 3. Cancelar evento (y verificar que recordatorios pendientes se cancelen)
        rec = RecordatorioEvento.objects.create(
            evento=evento,
            tipo_recordatorio='HORAS_24',
            fecha_programada=inicio - timedelta(hours=24),
            creado_por=self.secretario,
        )
        res_cancelar = self.client.post(f'/eventos/{evento.id}/cancelar/', {
            'motivo_cancelacion': 'Reprogramación por condiciones climáticas.',
        }, follow=True)
        self.assertEqual(res_cancelar.status_code, 200)
        evento.refresh_from_db()
        rec.refresh_from_db()
        self.assertEqual(evento.estado, 'CANCELADO')
        self.assertEqual(rec.estado, 'CANCELADO')

        # 4. Consultar eventos anteriores
        evento_pasado = Evento.objects.create(
            nombre='Culto del Mes Pasado',
            fecha_inicio=timezone.now() - timedelta(days=20),
            filial=self.filial_central,
            responsable=self.secretario,
            estado='REALIZADO',
        )
        res_ant = self.client.get('/eventos/?vista=anteriores')
        self.assertEqual(res_ant.status_code, 200)
        self.assertContains(res_ant, evento_pasado.nombre)
        self.assertNotContains(res_ant, 'Asamblea General Ordinaria')
        self.assertEqual(list(res_ant.context['eventos']), [evento_pasado])


class ControlAsistenciaTests(EventosBaseTestCase):
    def setUp(self):
        super().setUp()
        self.evento = Evento.objects.create(
            nombre='Reunión de Jóvenes',
            descripcion='Encuentro mensual',
            fecha_inicio=timezone.now() + timedelta(hours=2),
            filial=self.filial_central,
            responsable=self.secretario,
            estado='PROGRAMADO',
        )

    def test_registro_y_modificacion_manual_asistencia_y_resumen(self):
        self.client.force_login(self.secretario)

        # Guardar asistencia inicial
        res_post = self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'guardar_planilla',
            f'estado_{self.miembro_1.id}': 'PRESENTE',
            f'observacion_{self.miembro_1.id}': '',
            f'estado_{self.miembro_2.id}': 'TARDE',
            f'observacion_{self.miembro_2.id}': 'Llegó 15 min después',
            f'estado_{self.miembro_3.id}': 'AUSENTE',
            f'observacion_{self.miembro_3.id}': '',
        })
        self.assertEqual(res_post.status_code, 302)
        self.assertEqual(Asistencia.objects.filter(evento=self.evento).count(), 3)

        # Modificar registro existente (de AUSENTE a JUSTIFICADO) sin duplicar filas
        self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'guardar_planilla',
            f'estado_{self.miembro_1.id}': 'PRESENTE',
            f'estado_{self.miembro_2.id}': 'TARDE',
            f'estado_{self.miembro_3.id}': 'JUSTIFICADO',
            f'observacion_{self.miembro_3.id}': 'Certificado médico',
        })
        self.assertEqual(Asistencia.objects.filter(evento=self.evento).count(), 3)
        a3 = Asistencia.objects.get(evento=self.evento, miembro=self.miembro_3)
        self.assertEqual(a3.estado, 'JUSTIFICADO')

        # Verificar resumen en detalle (2 efectivos de 3 = 66.7%, 0 pendientes)
        res_det = self.client.get(f'/eventos/{self.evento.id}/')
        self.assertEqual(res_det.status_code, 200)
        self.assertEqual(res_det.context['resumen']['presentes'], 1)
        self.assertEqual(res_det.context['resumen']['tardes'], 1)
        self.assertEqual(res_det.context['resumen']['justificados'], 1)
        self.assertEqual(res_det.context['resumen']['ausentes'], 0)
        self.assertEqual(res_det.context['resumen']['pendientes'], 0)
        self.assertEqual(res_det.context['resumen']['porcentaje_asistencia'], 66.7)

    def test_base_filial_pendiente_finalizar_y_separacion_externos(self):
        self.client.force_login(self.secretario)

        # 1. Al inicio hay 3 miembros activos en Filial Central sin revisar -> 3 pendientes, 0.0%
        res_ini = self.client.get(f'/eventos/{self.evento.id}/')
        self.assertEqual(res_ini.context['resumen']['pendientes'], 3)
        self.assertEqual(res_ini.context['resumen']['porcentaje_asistencia'], 0.0)

        # 2. Se marca 1 miembro local como PRESENTE, 1 de otra filial y 1 visitante
        #    El porcentaje de la filial debe ser 1/3 = 33.3% (NO 100%, y sin mezclar externos/visitantes)
        self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'guardar_planilla',
            f'estado_{self.miembro_1.id}': 'PRESENTE',
            f'estado_{self.miembro_2.id}': 'PENDIENTE',
        })
        self.client.post(f'/eventos/{self.evento.id}/asistencia/qr/', {
            'codigo_qr': str(self.miembro_otra_filial.uuid),
        })
        self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'registrar_visitante',
            'visitante_nombres': 'Elena',
            'visitante_apellidos': 'Visita',
            'estado': 'PRESENTE',
        })

        res_mid = self.client.get(f'/eventos/{self.evento.id}/')
        resumen = res_mid.context['resumen']
        self.assertEqual(resumen['presentes'], 1)
        self.assertEqual(resumen['pendientes'], 2)
        self.assertEqual(resumen['otras_filiales_count'], 1)
        self.assertEqual(resumen['visitantes_count'], 1)
        self.assertEqual(resumen['porcentaje_asistencia'], 33.3)

        # 3. Finalizar asistencia: convierte PENDIENTES de la filial organizadora en AUSENTE
        #    y mantiene intactos a miembros de otras filiales y visitantes
        res_fin = self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'finalizar_asistencia',
            f'estado_{self.miembro_1.id}': 'PRESENTE',
        })
        self.assertEqual(res_fin.status_code, 302)

        res_post_fin = self.client.get(f'/eventos/{self.evento.id}/')
        resumen_fin = res_post_fin.context['resumen']
        self.assertEqual(resumen_fin['presentes'], 1)
        self.assertEqual(resumen_fin['ausentes'], 2)
        self.assertEqual(resumen_fin['pendientes'], 0)
        self.assertEqual(resumen_fin['otras_filiales_count'], 1)
        self.assertEqual(resumen_fin['visitantes_count'], 1)
        self.assertEqual(resumen_fin['porcentaje_asistencia'], 33.3)

        # 4. Después de finalizar aún se puede corregir un registro (ej: pasar miembro_2 a JUSTIFICADO)
        #    y JUSTIFICADO no debe contar como asistencia efectiva (sigue 1/3 = 33.3%)
        self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'guardar_planilla',
            f'estado_{self.miembro_1.id}': 'PRESENTE',
            f'estado_{self.miembro_2.id}': 'JUSTIFICADO',
            f'estado_{self.miembro_3.id}': 'AUSENTE',
        })
        res_corr = self.client.get(f'/eventos/{self.evento.id}/')
        self.assertEqual(res_corr.context['resumen']['justificados'], 1)
        self.assertEqual(res_corr.context['resumen']['ausentes'], 1)
        self.assertEqual(res_corr.context['resumen']['porcentaje_asistencia'], 33.3)
        self.assertEqual(Asistencia.objects.filter(evento=self.evento, miembro=self.miembro_2).count(), 1)

    def test_buscador_miembros_otras_filiales_y_visitantes_no_registrados(self):
        self.client.force_login(self.secretario)
        total_miembros_inicial = Miembro.objects.count()

        # 1. Endpoint JSON de búsqueda mientras se escribe por nombre y apellido
        res_json = self.client.get(
            f'/eventos/{self.evento.id}/asistencia/buscar-miembros/?q=Diego Norte'
        )
        self.assertEqual(res_json.status_code, 200)
        datos = res_json.json()['resultados']
        self.assertEqual(len(datos), 1)
        self.assertEqual(datos[0]['id'], self.miembro_otra_filial.id)
        self.assertEqual(datos[0]['filial_nombre'], 'Filial Norte')
        self.assertFalse(datos[0]['es_filial_evento'])
        self.assertFalse(datos[0]['ya_registrado'])

        # 2. Seleccionar y registrar manualmente al miembro de otra filial
        res_reg_otra = self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'registrar_miembro_individual',
            'miembro_id': self.miembro_otra_filial.id,
            'estado': 'PRESENTE',
        }, follow=True)
        self.assertEqual(res_reg_otra.status_code, 200)
        asist_otra = Asistencia.objects.get(evento=self.evento, miembro=self.miembro_otra_filial)
        self.assertEqual(asist_otra.tipo_asistente, 'OTRA_FILIAL')
        self.assertEqual(asist_otra.filial_origen, self.filial_norte)

        # Intentar registrar nuevamente desde el buscador previene duplicados
        self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'registrar_miembro_individual',
            'miembro_id': self.miembro_otra_filial.id,
            'estado': 'PRESENTE',
        })
        self.assertEqual(
            Asistencia.objects.filter(evento=self.evento, miembro=self.miembro_otra_filial).count(),
            1,
        )

        # 3. Registrar dos visitantes no empadronados sin crear registros en Miembro
        res_vis1 = self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'registrar_visitante',
            'visitante_nombres': 'Lucía',
            'visitante_apellidos': 'Méndez',
            'estado': 'PRESENTE',
            'observacion': 'Primera visita',
        }, follow=True)
        self.assertEqual(res_vis1.status_code, 200)

        res_vis2 = self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', {
            'accion': 'registrar_visitante',
            'visitante_nombres': 'Roberto',
            'visitante_apellidos': 'Acosta',
            'estado': 'TARDE',
            'observacion': 'Invitado familiar',
        }, follow=True)
        self.assertEqual(res_vis2.status_code, 200)

        # Verificar que NO se crearon miembros nuevos y que ambos visitantes están asociados al evento
        self.assertEqual(Miembro.objects.count(), total_miembros_inicial)
        self.assertEqual(
            Asistencia.objects.filter(evento=self.evento, tipo_asistente='VISITANTE').count(),
            2,
        )

        # Verificar visualización de las 3 categorías en la pantalla de asistencia manual y en detalle
        res_pantalla = self.client.get(f'/eventos/{self.evento.id}/asistencia/manual/')
        self.assertContains(res_pantalla, '1. Miembros de la filial')
        self.assertContains(res_pantalla, '2. Miembros de otras filiales')
        self.assertContains(res_pantalla, '3. Visitantes no registrados')
        self.assertContains(res_pantalla, 'Filial Norte')
        self.assertContains(res_pantalla, 'Méndez, Lucía')

        res_detalle = self.client.get(f'/eventos/{self.evento.id}/')
        self.assertEqual(res_detalle.status_code, 200)
        self.assertEqual(res_detalle.context['resumen']['otras_filiales_count'], 1)
        self.assertEqual(res_detalle.context['resumen']['visitantes_count'], 2)
        self.assertContains(res_detalle, 'VISITANTE')

    def test_registro_qr_miembro_local_y_otra_filial_duplicados_y_bloqueo_get(self):
        self.client.force_login(self.secretario)
        url_qr = f'/eventos/{self.evento.id}/asistencia/qr/'

        # 1. Abrir enlace GET con UUID NO debe registrar asistencia
        res_get = self.client.get(f'{url_qr}?uuid={self.miembro_1.uuid}&codigo_qr={self.miembro_1.uuid}')
        self.assertEqual(res_get.status_code, 200)
        self.assertFalse(Asistencia.objects.filter(evento=self.evento, miembro=self.miembro_1).exists())

        # 2. Escaneo QR válido de miembro local mediante imagen PNG
        img_qr = generar_qr_miembro(self.miembro_1.uuid)
        buf = BytesIO()
        img_qr.save(buf, format='PNG')
        buf.seek(0)
        archivo_qr = SimpleUploadedFile('credencial_ana.png', buf.read(), content_type='image/png')

        res_qr_ok = self.client.post(url_qr, {'imagen_qr': archivo_qr})
        self.assertEqual(res_qr_ok.status_code, 200)
        self.assertContains(res_qr_ok, 'ASISTENCIA REGISTRADA — PRESENTE')
        self.assertContains(res_qr_ok, 'MIEMBRO DE LA FILIAL')
        asistencia = Asistencia.objects.get(evento=self.evento, miembro=self.miembro_1)
        self.assertEqual(asistencia.tipo_asistente, 'MIEMBRO_LOCAL')
        self.assertEqual(asistencia.filial_origen, self.filial_central)

        # 3. Escaneo QR de miembro perteneciente a OTRA FILIAL: se acepta y distingue su filial
        res_otra = self.client.post(url_qr, {'codigo_qr': str(self.miembro_otra_filial.uuid)})
        self.assertEqual(res_otra.status_code, 200)
        self.assertContains(res_otra, 'ASISTENCIA REGISTRADA — PRESENTE')
        self.assertContains(res_otra, 'MIEMBRO DE OTRA FILIAL')
        self.assertContains(res_otra, 'Filial Norte')
        asist_ext = Asistencia.objects.get(evento=self.evento, miembro=self.miembro_otra_filial)
        self.assertEqual(asist_ext.tipo_asistente, 'OTRA_FILIAL')
        self.assertEqual(asist_ext.filial_origen, self.filial_norte)

        # 4. Intento duplicado por QR evita duplicados
        res_dup = self.client.post(url_qr, {'codigo_qr': str(self.miembro_otra_filial.uuid)})
        self.assertEqual(res_dup.status_code, 200)
        self.assertContains(res_dup, 'ASISTENCIA YA REGISTRADA PREVIAMENTE')
        self.assertEqual(
            Asistencia.objects.filter(evento=self.evento, miembro=self.miembro_otra_filial).count(),
            1,
        )

        # 5. Restricción de base de datos contra duplicados de miembro en mismo evento
        with self.assertRaises(IntegrityError):
            Asistencia.objects.create(
                evento=self.evento,
                miembro=self.miembro_1,
                estado='AUSENTE',
                registrado_por=self.secretario,
            )

    def test_historial_por_miembro_y_reportes_con_visitantes(self):
        ev2 = Evento.objects.create(
            nombre='Culto Dominical',
            fecha_inicio=timezone.now() - timedelta(days=5),
            filial=self.filial_central,
            responsable=self.secretario,
            estado='REALIZADO',
        )
        Asistencia.objects.create(
            evento=self.evento, miembro=self.miembro_1, estado='PRESENTE', registrado_por=self.secretario
        )
        Asistencia.objects.create(
            evento=ev2, miembro=self.miembro_1, estado='AUSENTE', registrado_por=self.secretario
        )
        Asistencia.objects.create(
            evento=self.evento,
            miembro=None,
            visitante_nombres='Carlos',
            visitante_apellidos='Visitante',
            estado='PRESENTE',
            registrado_por=self.secretario,
        )

        self.client.force_login(self.pastor)

        # Historial general incluye visitantes sin fallar
        res_hist = self.client.get('/eventos/historial/?categoria=VISITANTE')
        self.assertEqual(res_hist.status_code, 200)
        self.assertContains(res_hist, 'Visitante, Carlos')

        # Historial individual del miembro (1 presente de 2 = 50.0%)
        res_hist_m = self.client.get(f'/eventos/historial/miembro/{self.miembro_1.uuid}/')
        self.assertEqual(res_hist_m.status_code, 200)
        self.assertEqual(res_hist_m.context['porcentaje'], 50.0)

        # Reportes filtrados por miembro y detalle de evento con visitantes
        res_rep = self.client.get(f'/eventos/reportes/?tipo=por_miembro&filial={self.filial_central.id}')
        self.assertEqual(res_rep.status_code, 200)
        self.assertContains(res_rep, self.miembro_1.dni)
        self.assertContains(res_rep, '50,0%')

        res_rep_ev = self.client.get(f'/eventos/reportes/?tipo=detalle_evento&evento={self.evento.id}')
        self.assertEqual(res_rep_ev.status_code, 200)
        self.assertContains(res_rep_ev, 'Visitante, Carlos')


class EventoRealizadoSoloLecturaTests(EventosBaseTestCase):
    def setUp(self):
        super().setUp()
        self.evento = Evento.objects.create(
            nombre='Culto Finalizado',
            fecha_inicio=timezone.now() - timedelta(days=2),
            filial=self.filial_central,
            responsable=self.secretario,
            estado='REALIZADO',
        )
        self.asistencia = Asistencia.objects.create(
            evento=self.evento, miembro=self.miembro_1, estado='PRESENTE',
            metodo_registro='QR', registrado_por=self.secretario,
        )
        self.client.force_login(self.secretario)

    def test_detalle_muestra_modalidad_y_oculta_acciones_de_escritura(self):
        res = self.client.get(f'/eventos/{self.evento.id}/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Código QR')
        self.assertNotContains(res, 'get_metodo_registro_display')
        self.assertNotContains(res, f'/eventos/{self.evento.id}/editar/')
        self.assertNotContains(res, f'/eventos/{self.evento.id}/asistencia/manual/')

    def test_evento_realizado_no_permite_modificar_datos_ni_asistencia(self):
        # Edición de datos
        res = self.client.post(f'/eventos/{self.evento.id}/editar/', {
            'nombre': 'Cambiado', 'fecha_inicio': '2026-01-01T10:00',
            'filial': self.filial_central.id, 'responsable': self.secretario.id,
            'estado': 'PROGRAMADO',
        })
        self.assertEqual(res.status_code, 302)
        self.evento.refresh_from_db()
        self.assertEqual(self.evento.nombre, 'Culto Finalizado')
        self.assertEqual(self.evento.estado, 'REALIZADO')

        # Planilla manual, visitante y registro individual
        for datos in (
            {'accion': 'guardar_planilla', f'estado_{self.miembro_1.id}': 'AUSENTE'},
            {'accion': 'registrar_visitante', 'visitante_nombres': 'A',
             'visitante_apellidos': 'B', 'estado': 'PRESENTE'},
            {'accion': 'registrar_miembro_individual',
             'miembro_id': self.miembro_3.id, 'estado': 'PRESENTE'},
        ):
            self.assertEqual(
                self.client.post(f'/eventos/{self.evento.id}/asistencia/manual/', datos).status_code, 302
            )
        self.asistencia.refresh_from_db()
        self.assertEqual(self.asistencia.estado, 'PRESENTE')
        self.assertEqual(Asistencia.objects.filter(evento=self.evento).count(), 1)

        # QR y cancelación
        self.client.post(f'/eventos/{self.evento.id}/asistencia/qr/',
                         {'codigo_qr': str(self.miembro_3.uuid)})
        self.assertEqual(Asistencia.objects.filter(evento=self.evento).count(), 1)
        self.client.post(f'/eventos/{self.evento.id}/cancelar/', {'motivo_cancelacion': 'x'})
        self.evento.refresh_from_db()
        self.assertEqual(self.evento.estado, 'REALIZADO')

        # Recordatorios
        self.client.post(f'/eventos/{self.evento.id}/recordatorios/',
                         {'accion': 'configurar', 'tipo_recordatorio': 'HORAS_24'})
        self.assertEqual(RecordatorioEvento.objects.filter(evento=self.evento).count(), 0)

        # La consulta sigue disponible
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/').status_code, 200)


class PermisosPorRolEventosTests(EventosBaseTestCase):
    def setUp(self):
        super().setUp()
        self.evento = Evento.objects.create(
            nombre='Evento Control Permisos',
            fecha_inicio=timezone.now() + timedelta(days=1),
            filial=self.filial_central,
            responsable=self.secretario,
        )

    def test_pastor_solo_consulta_sin_modificacion(self):
        self.client.force_login(self.pastor)
        self.assertEqual(self.client.get('/eventos/').status_code, 200)
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/').status_code, 200)
        self.assertEqual(self.client.get('/eventos/historial/').status_code, 200)
        self.assertEqual(self.client.get('/eventos/reportes/').status_code, 200)
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/recordatorios/').status_code, 200)

        self.assertEqual(self.client.get('/eventos/crear/').status_code, 403)
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/editar/').status_code, 403)
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/cancelar/').status_code, 403)
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/asistencia/manual/').status_code, 403)
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/asistencia/buscar-miembros/?q=a').status_code, 403)
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/asistencia/qr/').status_code, 403)
        self.assertEqual(
            self.client.post(f'/eventos/{self.evento.id}/recordatorios/', {'accion': 'configurar'}).status_code,
            403,
        )

    def test_tesorero_sin_permisos_en_modulo_eventos(self):
        self.client.force_login(self.tesorero)
        self.assertEqual(self.client.get('/eventos/').status_code, 403)
        self.assertEqual(self.client.get('/eventos/crear/').status_code, 403)
        self.assertEqual(self.client.post(f'/eventos/{self.evento.id}/asistencia/qr/').status_code, 403)

    def test_administrador_acceso_completo(self):
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get('/eventos/').status_code, 200)
        self.assertEqual(self.client.get('/eventos/crear/').status_code, 200)
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/asistencia/manual/').status_code, 200)
        self.assertEqual(self.client.get(f'/eventos/{self.evento.id}/asistencia/qr/').status_code, 200)


class RecordatoriosCorreoTests(EventosBaseTestCase):
    def setUp(self):
        super().setUp()
        self.evento = Evento.objects.create(
            nombre='Conferencia Anual',
            descripcion='Actividad central con todas las comisiones.',
            fecha_inicio=timezone.now() + timedelta(hours=12),
            filial=self.filial_central,
            responsable=self.secretario,
            estado='PROGRAMADO',
        )

    @override_settings(TEST_EMAIL_ADDRESS='')
    def test_configurar_procesar_recordatorio_omite_sin_correo_y_evita_duplicados(self):
        self.client.force_login(self.secretario)

        res = self.client.post(f'/eventos/{self.evento.id}/recordatorios/', {
            'accion': 'configurar',
            'tipo_recordatorio': 'HORAS_24',
            'mensaje_adicional': 'Traer credencial.',
            'enviar_ahora': True,
        })
        self.assertEqual(res.status_code, 302)
        self.assertEqual(len(mail.outbox), 2)

        destinatarios = {m.to[0] for m in mail.outbox}
        self.assertEqual(destinatarios, {'ana.gomez@correo.org', 'carla.ruiz@correo.org'})
        cuerpo = mail.outbox[0].body
        self.assertIn('Conferencia Anual', cuerpo)
        self.assertIn('Filial Central', cuerpo)
        self.assertIn('Actividad central con todas las comisiones.', cuerpo)
        self.assertEqual(len(mail.outbox[0].alternatives), 1)
        html_cuerpo, mime_tipo = mail.outbox[0].alternatives[0]
        self.assertEqual(mime_tipo, 'text/html')
        self.assertIn('<strong>Conferencia Anual</strong>', html_cuerpo)
        self.assertIn('font-size: 24px', html_cuerpo)
        self.assertIn('<strong>Descripción del evento</strong>', html_cuerpo)

        rec = RecordatorioEvento.objects.get(evento=self.evento, tipo_recordatorio='HORAS_24')
        self.assertEqual(rec.enviados_exitosos, 2)
        self.assertEqual(rec.omitidos_sin_correo, 1)
        self.assertEqual(rec.total_errores, 0)
        self.assertEqual(rec.estado, 'ENVIADO')

        # Reprocesar el mismo recordatorio NO debe volver a enviar correos duplicados
        self.client.post(f'/eventos/{self.evento.id}/recordatorios/', {
            'accion': 'procesar_existente',
            'recordatorio_id': rec.id,
        })
        self.assertEqual(len(mail.outbox), 2)

    @override_settings(TEST_EMAIL_ADDRESS='casilla.prueba@institucion.org')
    def test_modo_prueba_test_email_address_envia_solo_a_direccion_fija(self):
        self.client.force_login(self.secretario)

        # Verificar que no se muestre el aviso de modo prueba en la interfaz
        res_get = self.client.get(f'/eventos/{self.evento.id}/recordatorios/')
        self.assertNotContains(res_get, 'Modo de prueba activo (TEST_EMAIL_ADDRESS)')

        # Procesar recordatorio: debe enviar exclusivamente 1 correo a TEST_EMAIL_ADDRESS y 0 a miembros
        res_post = self.client.post(f'/eventos/{self.evento.id}/recordatorios/', {
            'accion': 'configurar',
            'tipo_recordatorio': 'CONVOCATORIA',
            'mensaje_adicional': 'Prueba real de despacho SMTP.',
            'enviar_ahora': True,
        })
        self.assertEqual(res_post.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        mensaje = mail.outbox[0]
        self.assertEqual(mensaje.to, ['casilla.prueba@institucion.org'])
        self.assertIn('[SIGE] Recordatorio:', mensaje.subject)
        self.assertNotIn('[PRUEBA - SIGE]', mensaje.subject)
        self.assertIn('Conferencia Anual', mensaje.body)
        self.assertIn('Filial Central', mensaje.body)
        self.assertIn('Actividad central con todas las comisiones.', mensaje.body)
        self.assertEqual(len(mensaje.alternatives), 1)
        html_prueba, mime_prueba = mensaje.alternatives[0]
        self.assertEqual(mime_prueba, 'text/html')
        self.assertIn('<strong>Conferencia Anual</strong>', html_prueba)
        self.assertIn('<strong>Información adicional</strong>', html_prueba)
        self.assertEqual(EnvioRecordatorio.objects.count(), 0)

    @override_settings(
        TEST_EMAIL_ADDRESS='casilla.prueba@institucion.org',
        EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',
        EMAIL_HOST='',
        DEFAULT_FROM_EMAIL='',
        EMAIL_HOST_USER='',
    )
    def test_modo_prueba_sin_smtp_no_simula_envio_exitoso(self):
        rec = RecordatorioEvento.objects.create(
            evento=self.evento,
            tipo_recordatorio='DIA_EVENTO',
            fecha_programada=timezone.now() - timedelta(minutes=1),
            creado_por=self.secretario,
            estado='PENDIENTE',
        )
        call_command('enviar_recordatorios')
        rec.refresh_from_db()
        self.assertEqual(rec.estado, 'CON_ERRORES')
        self.assertEqual(rec.enviados_exitosos, 0)
        self.assertEqual(rec.total_errores, 1)

    @override_settings(TEST_EMAIL_ADDRESS='')
    def test_comando_enviar_recordatorios_automatico(self):
        rec = RecordatorioEvento.objects.create(
            evento=self.evento,
            tipo_recordatorio='CONVOCATORIA',
            fecha_programada=timezone.now() - timedelta(minutes=5),
            creado_por=self.secretario,
            estado='PENDIENTE',
        )
        call_command('enviar_recordatorios')
        rec.refresh_from_db()
        self.assertEqual(rec.estado, 'ENVIADO')
        self.assertEqual(rec.enviados_exitosos, 2)
        self.assertEqual(rec.omitidos_sin_correo, 1)
        self.assertEqual(len(mail.outbox), 2)

    @override_settings(
        TEST_EMAIL_ADDRESS='',
        EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',
        EMAIL_HOST='',
        DEFAULT_FROM_EMAIL='',
        EMAIL_HOST_USER='',
    )
    def test_sin_credenciales_smtp_no_simula_envio_exitoso(self):
        rec = RecordatorioEvento.objects.create(
            evento=self.evento,
            tipo_recordatorio='DIA_EVENTO',
            fecha_programada=timezone.now() - timedelta(minutes=1),
            creado_por=self.secretario,
            estado='PENDIENTE',
        )
        call_command('enviar_recordatorios')
        rec.refresh_from_db()
        self.assertEqual(rec.estado, 'CON_ERRORES')
        self.assertEqual(rec.enviados_exitosos, 0)
        self.assertEqual(rec.total_errores, 2)

    @override_settings(TEST_EMAIL_ADDRESS='')
    def test_manejo_errores_smtp_y_reintento_sin_duplicar(self):
        rec = RecordatorioEvento.objects.create(
            evento=self.evento,
            tipo_recordatorio='HORAS_48',
            fecha_programada=timezone.now() - timedelta(minutes=1),
            creado_por=self.secretario,
            estado='PENDIENTE',
        )

        with patch(
            'apps.eventos.services.send_mail',
            side_effect=[1, SMTPException('Timeout de conexión SMTP')],
        ):
            call_command('enviar_recordatorios')

        rec.refresh_from_db()
        self.assertEqual(rec.estado, 'CON_ERRORES')
        self.assertEqual(rec.enviados_exitosos, 1)
        self.assertEqual(rec.total_errores, 1)
        self.assertEqual(EnvioRecordatorio.objects.filter(recordatorio=rec, estado='ENVIADO').count(), 1)
        self.assertEqual(EnvioRecordatorio.objects.filter(recordatorio=rec, estado='ERROR').count(), 1)

        call_command('enviar_recordatorios', '--reintentar-errores')
        rec.refresh_from_db()
        self.assertEqual(rec.estado, 'ENVIADO')
        self.assertEqual(rec.enviados_exitosos, 2)
        self.assertEqual(rec.total_errores, 0)
        self.assertEqual(len(mail.outbox), 1)
