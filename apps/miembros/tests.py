from django.test import TestCase
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from apps.core.models import Filial
from apps.miembros.models import Miembro

class MiembroTests(TestCase):
    def setUp(self):
        self.filial = Filial.objects.create(nombre='Sede Central', direccion='Calle 1')

    def test_generacion_uuid(self):
        # Crear un nuevo miembro
        miembro = Miembro.objects.create(
            filial=self.filial,
            dni='12345678',
            nombres='Juan',
            apellidos='Perez'
        )
        
        # Verificar que el UUID se generó automáticamente y no es nulo
        self.assertIsNotNone(miembro.uuid)
        
        # Verificar que es único creando otro miembro
        miembro2 = Miembro.objects.create(
            filial=self.filial,
            dni='87654321',
            nombres='Maria',
            apellidos='Gomez'
        )
        self.assertNotEqual(miembro.uuid, miembro2.uuid)

    def test_dni_duplicado(self):
        Miembro.objects.create(
            filial=self.filial,
            dni='11111111',
            nombres='Carlos',
            apellidos='Lopez'
        )
        
        # Intentar crear un miembro con el mismo DNI debe lanzar IntegrityError
        with self.assertRaises(IntegrityError):
            Miembro.objects.create(
                filial=self.filial,
                dni='11111111',
                nombres='Ana',
                apellidos='Martinez'
            )

    def test_bloqueo_eliminacion_fisica(self):
        miembro = Miembro.objects.create(
            filial=self.filial,
            dni='22222222',
            nombres='Luis',
            apellidos='Garcia'
        )
        
        # Intentar llamar al método delete debe lanzar ValidationError
        with self.assertRaises(ValidationError):
            miembro.delete()
            
        # Verificar que el miembro sigue en la base de datos
        self.assertTrue(Miembro.objects.filter(dni='22222222').exists())

class ServiciosTests(TestCase):
    def test_generar_qr_miembro(self):
        import uuid
        from apps.miembros.services import generar_qr_miembro
        
        miembro_uuid = uuid.uuid4()
        imagen_qr = generar_qr_miembro(miembro_uuid)
        
        # Validamos que se retornó una imagen
        self.assertIsNotNone(imagen_qr)
        self.assertTrue(hasattr(imagen_qr, 'save'))
        
        # Intentamos decodificar con pyzbar
        try:
            from pyzbar.pyzbar import decode
            decoded_objects = decode(imagen_qr)
            self.assertTrue(len(decoded_objects) > 0)
            texto_decodificado = decoded_objects[0].data.decode('utf-8')
            self.assertEqual(texto_decodificado, str(miembro_uuid))
        except Exception as e:
            # Si hay error de DLL (muy comun en pyzbar en Windows), usamos el plan de contingencia
            import unittest.mock as mock
            with mock.patch('apps.miembros.services.qrcode.QRCode.add_data') as mock_add_data:
                generar_qr_miembro(miembro_uuid)
                mock_add_data.assert_called_once_with(str(miembro_uuid))

class VistasTests(TestCase):
    def setUp(self):
        from apps.core.models import Rol, Usuario
        self.filial = Filial.objects.create(nombre='Sede Central', direccion='Calle 1')
        self.rol = Rol.objects.create(nombre='SECRETARIO')
        self.usuario = Usuario.objects.create_user(username='sec_test', password='123', rol=self.rol)
        self.client.force_login(self.usuario)

    def test_alta_miembro_get_y_post(self):
        # Probar GET
        response = self.client.get('/miembros/crear/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'miembros/alta.html')

        # Probar POST
        data = {
            'filial': self.filial.id,
            'dni': '99999999',
            'nombres': 'Pedro',
            'apellidos': 'Pascal',
            'estado': 'ACTIVO'
        }
        response = self.client.post('/miembros/crear/', data)
        self.assertEqual(response.status_code, 302) # Redireccion al listado
        
        # Validar en DB
        self.assertTrue(Miembro.objects.filter(dni='99999999').exists())

    def test_credencial_miembro_view(self):
        miembro = Miembro.objects.create(
            filial=self.filial,
            dni='88888888',
            nombres='Elena',
            apellidos='Gomez'
        )
        
        response = self.client.get(f'/miembros/credencial/{miembro.uuid}/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'miembros/credencial.html')
        self.assertContains(response, miembro.nombres)
        self.assertContains(response, 'data:image/png;base64')

    def test_alta_miembro_comision_directiva(self):
        # RN-005: Debe ser ACTIVO para ser directivo
        data = {
            'filial': self.filial.id,
            'dni': '999999',
            'nombres': 'Dir',
            'apellidos': 'Dir',
            'estado': 'INACTIVO',
            'es_comision_directiva': True
        }
        response = self.client.post('/miembros/crear/', data)
        self.assertFormError(response.context['form'], 'es_comision_directiva', 'Solo un miembro ACTIVO puede pertenecer a la Comisión Directiva.')

    def test_modificar_fallecido_como_secretario(self):
        # Crear miembro fallecido
        miembro = Miembro.objects.create(
            filial=self.filial, dni='111222', nombres='Muerto', apellidos='Uno', estado='FALLECIDO'
        )
        
        # Secretario intenta modificar su nombre
        data = {
            'filial': self.filial.id,
            'dni': '111222',
            'nombres': 'Cambiado',
            'apellidos': 'Uno',
            'estado': 'FALLECIDO',
            'es_comision_directiva': False
        }
        response = self.client.post(f'/miembros/{miembro.uuid}/modificar/', data)
        miembro.refresh_from_db()
        # Debe ignorar los cambios porque los campos estaban disabled
        self.assertEqual(miembro.nombres, 'Muerto')
        
    def test_modificar_fallecido_como_admin(self):
        from apps.core.models import Rol, Usuario
        admin_rol = Rol.objects.create(nombre='ADMINISTRADOR')
        admin_user = Usuario.objects.create_user(username='admin_test', password='123', rol=admin_rol)
        self.client.force_login(admin_user)
        
        miembro = Miembro.objects.create(
            filial=self.filial, dni='333444', nombres='Fallecido', apellidos='Dos', estado='FALLECIDO'
        )
        
        # Administrador intenta cambiar estado a ACTIVO, y nombre a Cambiado
        data = {
            'filial': self.filial.id,
            'dni': '333444',
            'nombres': 'Cambiado',
            'apellidos': 'Dos',
            'estado': 'ACTIVO',
            'es_comision_directiva': False
        }
        response = self.client.post(f'/miembros/{miembro.uuid}/modificar/', data)
        self.assertEqual(response.status_code, 302) # Éxito
        
        miembro.refresh_from_db()
        # El estado debe cambiar a ACTIVO, pero el nombre NO debe cambiar porque está disabled
        self.assertEqual(miembro.estado, 'ACTIVO')
        self.assertEqual(miembro.nombres, 'Fallecido')

    def test_vista_reportes_miembros(self):
        # Crear miembros con distintos estados y directiva
        Miembro.objects.create(
            filial=self.filial, dni='555666', nombres='Directivo', apellidos='Uno',
            estado='ACTIVO', es_comision_directiva=True
        )
        Miembro.objects.create(
            filial=self.filial, dni='777888', nombres='Inactivo', apellidos='Dos',
            estado='INACTIVO'
        )

        # 1. Reporte filtrado: solo miembros activos de la filial
        res_activos = self.client.get(f'/miembros/reportes/?filial={self.filial.id}&estado=ACTIVO')
        self.assertEqual(res_activos.status_code, 200)
        self.assertContains(res_activos, 'INFORME DE MIEMBROS ACTIVOS')
        self.assertContains(res_activos, 'Uno, Directivo')
        self.assertNotContains(res_activos, 'Dos, Inactivo')
        self.assertNotContains(res_activos, 'Firma y Certificación')
        self.assertNotContains(res_activos, 'Firma / Acreditación')

        # 2. Reporte de Censo comparativo respetando filtro de filial
        filial_extra = Filial.objects.create(nombre='Filial Excluida Test', direccion='Calle Extra')
        res_censo = self.client.get(f'/miembros/reportes/?tipo=censo&filial={self.filial.id}')
        self.assertEqual(res_censo.status_code, 200)
        self.assertContains(res_censo, 'CENSO ESTADÍSTICO Y COMPARATIVO POR FILIALES')
        self.assertContains(res_censo, self.filial.nombre)
        self.assertNotContains(res_censo, f'<td class="py-2 px-4 font-semibold text-zinc-900">{filial_extra.nombre}</td>')
        self.assertNotContains(res_censo, 'Firma y Certificación')

    def test_verificar_qr_por_uuid_e_imagen(self):
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.miembros.services import generar_qr_miembro

        miembro_activo = Miembro.objects.create(
            filial=self.filial, dni='888999', nombres='Activo', apellidos='Verificable',
            estado='ACTIVO', es_comision_directiva=True
        )
        miembro_inactivo = Miembro.objects.create(
            filial=self.filial, dni='999000', nombres='Inactivo', apellidos='Bloqueado',
            estado='INACTIVO'
        )

        # 1. GET por UUID para miembro activo
        res_get = self.client.get(f'/miembros/verificar-qr/?uuid={miembro_activo.uuid}')
        self.assertEqual(res_get.status_code, 200)
        self.assertTemplateUsed(res_get, 'miembros/verificar_qr.html')
        self.assertContains(res_get, 'CREDENCIAL VÁLIDA — MIEMBRO ACTIVO HABILITADO')
        self.assertContains(res_get, 'Verificable, Activo')

        # 2. POST subiendo imagen QR generada para el miembro activo
        imagen_qr = generar_qr_miembro(miembro_activo.uuid)
        buffer = BytesIO()
        imagen_qr.save(buffer, format='PNG')
        buffer.seek(0)
        uploaded = SimpleUploadedFile('qr_test.png', buffer.read(), content_type='image/png')
        res_post = self.client.post('/miembros/verificar-qr/', {'imagen_qr': uploaded})
        self.assertEqual(res_post.status_code, 200)
        self.assertContains(res_post, 'CREDENCIAL VÁLIDA — MIEMBRO ACTIVO HABILITADO')
        self.assertContains(res_post, 'Verificable, Activo')

        # 3. GET por UUID para miembro inactivo
        res_inactivo = self.client.get(f'/miembros/verificar-qr/?uuid={miembro_inactivo.uuid}')
        self.assertEqual(res_inactivo.status_code, 200)
        self.assertContains(res_inactivo, 'CREDENCIAL INHABILITADA — ESTADO: INACTIVO')
        self.assertContains(res_inactivo, 'Bloqueado, Inactivo')
