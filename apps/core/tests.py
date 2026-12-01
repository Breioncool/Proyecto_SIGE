from django.test import TestCase
from django.core.management import call_command
from django.db import IntegrityError
from apps.core.models import Rol, Filial, Usuario

class CoreTests(TestCase):
    def test_cargar_roles_command(self):
        # Ejecutar el comando para cargar roles
        call_command('cargar_roles')
        
        roles_esperados = ['ADMINISTRADOR', 'SECRETARIO', 'TESORERO', 'PASTOR']
        roles_db = list(Rol.objects.values_list('nombre', flat=True))
        
        # Verificar que los 4 roles existan
        self.assertEqual(Rol.objects.count(), 4)
        for rol in roles_esperados:
            self.assertIn(rol, roles_db)

        # Ejecutar de nuevo no deberia crear duplicados
        call_command('cargar_roles')
        self.assertEqual(Rol.objects.count(), 4)

    def test_bloqueo_filiales_duplicadas(self):
        # Crear la primera filial
        Filial.objects.create(nombre='Sede Central', direccion='Calle 1')
        
        # Intentar crear una filial con el mismo nombre debe lanzar IntegrityError
        with self.assertRaises(IntegrityError):
            Filial.objects.create(nombre='Sede Central', direccion='Calle 2')

    def test_bloqueo_usuarios_duplicados(self):
        # Para crear un usuario se requiere un rol
        rol = Rol.objects.create(nombre='ADMINISTRADOR')
        
        # Crear el primer usuario
        Usuario.objects.create_user(username='admin', password='123', rol=rol)
        
        # Intentar crear un usuario con el mismo username debe lanzar IntegrityError
        with self.assertRaises(IntegrityError):
            Usuario.objects.create_user(username='admin', password='456', rol=rol)

class PermissionsTests(TestCase):
    def setUp(self):
        self.filial = Filial.objects.create(nombre='Sede Permisos', direccion='Dir')
        
        self.rol_sec = Rol.objects.create(nombre='SECRETARIO')
        self.rol_tes = Rol.objects.create(nombre='TESORERO')
        self.rol_pas = Rol.objects.create(nombre='PASTOR')
        
        self.secretario = Usuario.objects.create_user(username='sec', password='123', rol=self.rol_sec)
        self.tesorero = Usuario.objects.create_user(username='tes', password='123', rol=self.rol_tes)
        self.pastor = Usuario.objects.create_user(username='pas', password='123', rol=self.rol_pas)

    def test_secretario_bloqueado_en_tesoreria(self):
        self.client.force_login(self.secretario)
        response = self.client.get('/tesoreria/')
        self.assertEqual(response.status_code, 403)
        
    def test_tesorero_bloqueado_en_miembros(self):
        self.client.force_login(self.tesorero)
        response = self.client.get('/miembros/crear/')
        self.assertEqual(response.status_code, 403)
        
    def test_pastor_acceso_lectura_solamente(self):
        self.client.force_login(self.pastor)
        
        # Dashboard general (permitido)
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        
        # Dashboard tesoreria (permitido leer)
        response = self.client.get('/tesoreria/')
        self.assertEqual(response.status_code, 200)
        
        # Crear miembro (prohibido)
        response = self.client.get('/miembros/crear/')
        self.assertEqual(response.status_code, 403)
        
        # Emitir recibo (prohibido)
        response = self.client.get('/tesoreria/ingresos/emitir/')
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'Alerta de Permisos: Acceso Denegado', status_code=403)

    def test_sidebar_oculta_accesos_segun_rol(self):
        # Secretario: ve Miembros, NO ve Tesorería ni Administración
        self.client.force_login(self.secretario)
        res_sec = self.client.get('/')
        self.assertContains(res_sec, 'href="/miembros/"')
        self.assertNotContains(res_sec, 'href="/tesoreria/"')
        self.assertNotContains(res_sec, 'href="/administracion/"')

        # Tesorero: ve Tesorería, NO ve Miembros ni Administración
        self.client.force_login(self.tesorero)
        res_tes = self.client.get('/')
        self.assertContains(res_tes, 'href="/tesoreria/"')
        self.assertNotContains(res_tes, 'href="/miembros/"')
        self.assertNotContains(res_tes, 'href="/administracion/"')

    def test_alerta_al_intentar_acceder_a_admin_sin_rol(self):
        self.client.force_login(self.secretario)
        response = self.client.get('/administracion/')
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'Alerta de Permisos: Acceso Denegado', status_code=403)

    def test_panel_administracion_crear_filial_y_usuario(self):
        rol_admin = Rol.objects.create(nombre='ADMINISTRADOR')
        admin_user = Usuario.objects.create_user(username='admin_panel', password='123', rol=rol_admin)
        self.client.force_login(admin_user)

        # Ver panel de administración propio
        res_panel = self.client.get('/administracion/')
        self.assertEqual(res_panel.status_code, 200)
        self.assertContains(res_panel, 'Administración del Sistema')

        # Crear filial desde la interfaz propia
        res_filial = self.client.post('/administracion/filiales/crear/', {
            'nombre': 'Filial Norte',
            'direccion': 'Av. Libertad 100',
            'telefono': '11223344',
            'correo_electronico': 'norte@sige.org',
            'activa': True,
        }, follow=True)
        self.assertEqual(res_filial.status_code, 200)
        self.assertTrue(Filial.objects.filter(nombre='Filial Norte').exists())

        # Crear usuario desde la interfaz propia
        res_usuario = self.client.post('/administracion/usuarios/crear/', {
            'username': 'nuevo_tesorero',
            'first_name': 'Mario',
            'last_name': 'Perez',
            'email': 'mario@sige.org',
            'rol': self.rol_tes.id,
            'filial': self.filial.id,
            'password': 'PasswordSeguro123!',
            'is_active': True,
        }, follow=True)
        self.assertEqual(res_usuario.status_code, 200)
        self.assertTrue(Usuario.objects.filter(username='nuevo_tesorero').exists())

    def test_mi_perfil_actualizar_datos_y_password(self):
        self.client.force_login(self.secretario)
        # 1. Actualizar datos personales
        response = self.client.post('/perfil/', {
            'accion': 'actualizar_datos',
            'username': 'sec',
            'first_name': 'Carlos',
            'last_name': 'Gomez',
            'email': 'carlos@sige.org',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.secretario.refresh_from_db()
        self.assertEqual(self.secretario.first_name, 'Carlos')
        self.assertContains(response, 'Tus datos personales han sido actualizados correctamente.')

        # 2. Cambiar contraseña
        response_pw = self.client.post('/perfil/', {
            'accion': 'cambiar_password',
            'old_password': '123',
            'new_password1': 'NuevaClaveSegura2026!',
            'new_password2': 'NuevaClaveSegura2026!',
        }, follow=True)
        self.assertEqual(response_pw.status_code, 200)
        self.secretario.refresh_from_db()
        self.assertTrue(self.secretario.check_password('NuevaClaveSegura2026!'))
        self.assertContains(response_pw, 'Tu contraseña ha sido actualizada exitosamente.')
