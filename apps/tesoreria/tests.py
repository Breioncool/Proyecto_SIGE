from django.test import TestCase
from django.db import IntegrityError
from django.core.exceptions import ValidationError
from datetime import date
from apps.core.models import Filial, Rol, Usuario
from apps.tesoreria.models import ReciboIngreso, Egreso

class TesoreriaModelsTests(TestCase):
    def setUp(self):
        self.filial = Filial.objects.create(nombre='Sede Norte', direccion='Av. Siempreviva 123')
        self.filial2 = Filial.objects.create(nombre='Sede Sur', direccion='Calle Falsa 123')
        
        self.rol = Rol.objects.create(nombre='TESORERO')
        self.usuario = Usuario.objects.create_user(username='tesorero1', password='123', rol=self.rol)
        
    def test_recibo_ingreso_unique_constraint(self):
        # Crear primer recibo
        ReciboIngreso.objects.create(
            filial=self.filial,
            numero_recibo=1,
            usuario=self.usuario,
            concepto='DIEZMO',
            monto=100.00,
            fecha_emision=date.today()
        )
        
        # Crear un recibo con el mismo numero_recibo pero diferente filial debe ser exitoso
        ReciboIngreso.objects.create(
            filial=self.filial2,
            numero_recibo=1,
            usuario=self.usuario,
            concepto='DIEZMO',
            monto=100.00,
            fecha_emision=date.today()
        )
        
        # Crear recibo con mismo numero y misma filial debe lanzar IntegrityError
        with self.assertRaises(IntegrityError):
            ReciboIngreso.objects.create(
                filial=self.filial,
                numero_recibo=1,
                usuario=self.usuario,
                concepto='OFRENDA',
                monto=50.00,
                fecha_emision=date.today()
            )

    def test_bloqueo_eliminacion_fisica_recibo(self):
        recibo = ReciboIngreso.objects.create(
            filial=self.filial,
            numero_recibo=2,
            usuario=self.usuario,
            concepto='DONACION',
            monto=200.00,
            fecha_emision=date.today()
        )
        
        with self.assertRaises(ValidationError):
            recibo.delete()
            
        self.assertTrue(ReciboIngreso.objects.filter(id=recibo.id).exists())

    def test_bloqueo_eliminacion_fisica_egreso(self):
        egreso = Egreso.objects.create(
            filial=self.filial,
            usuario=self.usuario,
            categoria='SERVICIOS',
            descripcion='Pago de luz',
            monto=150.00,
            fecha_gasto=date.today()
        )
        
        with self.assertRaises(ValidationError):
            egreso.delete()
            
        self.assertTrue(Egreso.objects.filter(id=egreso.id).exists())

class TesoreriaServicesTests(TestCase):
    def setUp(self):
        self.filial = Filial.objects.create(nombre='Sede Este', direccion='Calle Este 123')
        self.rol = Rol.objects.create(nombre='TESORERO')
        self.usuario = Usuario.objects.create_user(username='tesorero_este', password='123', rol=self.rol)

    def test_obtener_siguiente_numero_recibo(self):
        from apps.tesoreria.services import obtener_siguiente_numero_recibo
        
        # Al inicio, el número debe ser 1
        self.assertEqual(obtener_siguiente_numero_recibo(self.filial), 1)
        
        # Creamos el recibo 1
        recibo = ReciboIngreso.objects.create(
            filial=self.filial,
            numero_recibo=1,
            usuario=self.usuario,
            concepto='DIEZMO',
            monto=100.00,
            fecha_emision=date.today()
        )
        
        # Ahora debe ser 2
        self.assertEqual(obtener_siguiente_numero_recibo(self.filial), 2)
        
        # Anulamos el recibo 1
        recibo.estado = 'ANULADO'
        recibo.motivo_anulacion = 'Error'
        recibo.save()
        
        # El número siguiente DEBE seguir siendo 2, demostrando que no se reutiliza
        self.assertEqual(obtener_siguiente_numero_recibo(self.filial), 2)

    def test_calcular_saldo_operativo(self):
        from apps.tesoreria.services import calcular_saldo_operativo
        from decimal import Decimal
        
        # Saldo inicial debe ser 0
        self.assertEqual(calcular_saldo_operativo(self.filial), Decimal('0.00'))
        
        # Agregamos ingreso emitido (+200)
        ReciboIngreso.objects.create(
            filial=self.filial,
            numero_recibo=1,
            usuario=self.usuario,
            concepto='OFRENDA',
            monto=Decimal('200.00'),
            fecha_emision=date.today(),
            estado='EMITIDO'
        )
        
        # Agregamos ingreso anulado (+500) -> NO debe afectar
        ReciboIngreso.objects.create(
            filial=self.filial,
            numero_recibo=2,
            usuario=self.usuario,
            concepto='DONACION',
            monto=Decimal('500.00'),
            fecha_emision=date.today(),
            estado='ANULADO'
        )
        
        # Agregamos egreso registrado (-50)
        Egreso.objects.create(
            filial=self.filial,
            usuario=self.usuario,
            categoria='SERVICIOS',
            descripcion='Agua',
            monto=Decimal('50.00'),
            fecha_gasto=date.today(),
            estado='REGISTRADO'
        )
        
        # Agregamos egreso anulado (-100) -> NO debe afectar
        Egreso.objects.create(
            filial=self.filial,
            usuario=self.usuario,
            categoria='MANTENIMIENTO',
            descripcion='Pintura',
            monto=Decimal('100.00'),
            fecha_gasto=date.today(),
            estado='ANULADO'
        )
        
        # El saldo debe ser 200 - 50 = 150
        self.assertEqual(calcular_saldo_operativo(self.filial), Decimal('150.00'))

class TesoreriaVistasTests(TestCase):
    def setUp(self):
        self.filial = Filial.objects.create(nombre='Sede Vistas', direccion='Dir 1')
        self.filial_otra = Filial.objects.create(nombre='Sede Otra', direccion='Dir 2')
        self.rol = Rol.objects.create(nombre='TESORERO')
        self.usuario = Usuario.objects.create_user(username='tesorero_vistas', password='123', rol=self.rol)
        self.client.force_login(self.usuario)
        
        from apps.miembros.models import Miembro
        self.miembro_activo = Miembro.objects.create(
            filial=self.filial, dni='100', nombres='A', apellidos='A', estado='ACTIVO'
        )
        self.miembro_inactivo = Miembro.objects.create(
            filial=self.filial, dni='101', nombres='I', apellidos='I', estado='INACTIVO'
        )
        self.miembro_otra = Miembro.objects.create(
            filial=self.filial_otra, dni='102', nombres='O', apellidos='O', estado='ACTIVO'
        )

    def test_emitir_recibo_validaciones_miembro(self):
        # Intentar miembro inactivo
        data = {
            'filial': self.filial.id,
            'miembro': self.miembro_inactivo.id,
            'concepto': 'DIEZMO',
            'monto': '100.00',
            'fecha_emision': date.today()
        }
        response = self.client.post('/tesoreria/ingresos/emitir/', data)
        self.assertFormError(response.context['form'], 'miembro', 'No se puede asociar un recibo a un miembro que no esté ACTIVO.')
        
        # Intentar miembro de otra filial
        data['miembro'] = self.miembro_otra.id
        response = self.client.post('/tesoreria/ingresos/emitir/', data)
        self.assertFormError(response.context['form'], 'miembro', 'El miembro debe pertenecer a la misma filial del recibo.')

        # Anónimo (sin miembro) DEBE funcionar
        data['miembro'] = ''
        response = self.client.post('/tesoreria/ingresos/emitir/', data)
        self.assertEqual(response.status_code, 302) # Redireccion al exito
        self.assertTrue(ReciboIngreso.objects.filter(monto=100.00).exists())

    def test_anulacion_exige_motivo(self):
        recibo = ReciboIngreso.objects.create(
            filial=self.filial, numero_recibo=1, usuario=self.usuario,
            concepto='DIEZMO', monto=50.00, fecha_emision=date.today()
        )
        
        # Post sin motivo
        response = self.client.post(f'/tesoreria/ingresos/{recibo.id}/anular/', {'motivo_anulacion': ''})
        self.assertFormError(response.context['form'], 'motivo_anulacion', 'Este campo es obligatorio.')
        
        # Post con motivo
        response = self.client.post(f'/tesoreria/ingresos/{recibo.id}/anular/', {'motivo_anulacion': 'Me equivoqué'})
        self.assertEqual(response.status_code, 302)
        recibo.refresh_from_db()
        self.assertEqual(recibo.estado, 'ANULADO')
        self.assertEqual(recibo.motivo_anulacion, 'Me equivoqué')

    def test_vista_reportes_tesoreria(self):
        ReciboIngreso.objects.create(
            filial=self.filial, numero_recibo=10, usuario=self.usuario,
            concepto='DIEZMO', monto=500.00, fecha_emision=date.today(), estado='EMITIDO',
            miembro=self.miembro_activo
        )
        Egreso.objects.create(
            filial=self.filial, usuario=self.usuario,
            categoria='SERVICIOS', descripcion='Luz', monto=150.00, fecha_gasto=date.today(),
            estado='REGISTRADO'
        )
        # 1. Reporte de Balance General
        response = self.client.get('/tesoreria/reportes/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'tesoreria/reportes.html')
        self.assertContains(response, 'INFORME DE BALANCE CONTABLE Y FONDOS')
        self.assertContains(response, 'Composición de Ingresos')
        self.assertContains(response, 'Composición de Gastos')

        # 2. Reporte específico de solo ingresos por DIEZMO
        res_diezmos = self.client.get(f'/tesoreria/reportes/?tipo=ingresos&filial={self.filial.id}&concepto=DIEZMO')
        self.assertEqual(res_diezmos.status_code, 200)
        self.assertContains(res_diezmos, 'REPORTE DE INGRESOS (Diezmo)')
        self.assertContains(res_diezmos, '500')

    def test_motivo_anulacion_visible_y_bloqueo_reanulacion(self):
        recibo = ReciboIngreso.objects.create(
            filial=self.filial, numero_recibo=20, usuario=self.usuario,
            concepto='DIEZMO', monto=250.00, fecha_emision=date.today(),
            estado='ANULADO', motivo_anulacion='Importe mal cargado', fecha_anulacion=date.today(),
        )
        egreso = Egreso.objects.create(
            filial=self.filial, usuario=self.usuario,
            categoria='SERVICIOS', descripcion='Factura repetida', monto=120.00, fecha_gasto=date.today(),
            estado='ANULADO', motivo_anulacion='Comprobante duplicado', fecha_anulacion=date.today(),
        )

        # Dashboard de tesorería muestra motivos y oculta enlaces de re-anulación
        res_dash = self.client.get(f'/tesoreria/?filial={self.filial.id}')
        self.assertEqual(res_dash.status_code, 200)
        self.assertContains(res_dash, 'Importe mal cargado')
        self.assertContains(res_dash, 'Comprobante duplicado')
        self.assertNotContains(res_dash, f'/tesoreria/ingresos/{recibo.id}/anular/')
        self.assertNotContains(res_dash, f'/tesoreria/egresos/{egreso.id}/anular/')

        # Imprimir recibo anulado muestra banner y motivo
        res_imp = self.client.get(f'/tesoreria/ingresos/{recibo.id}/imprimir/')
        self.assertEqual(res_imp.status_code, 200)
        self.assertContains(res_imp, 'RECIBO ANULADO')
        self.assertContains(res_imp, 'Comprobante Anulado')
        self.assertContains(res_imp, 'Importe mal cargado')

        # Reporte de movimientos anulados muestra ambos motivos
        res_rep = self.client.get(f'/tesoreria/reportes/?tipo=anulados&filial={self.filial.id}')
        self.assertEqual(res_rep.status_code, 200)
        self.assertContains(res_rep, 'REPORTE DE MOVIMIENTOS ANULADOS')
        self.assertContains(res_rep, 'Importe mal cargado')
        self.assertContains(res_rep, 'Comprobante duplicado')

        # Intentar re-anular por POST redirige sin sobrescribir motivo
        res_re_ing = self.client.post(f'/tesoreria/ingresos/{recibo.id}/anular/', {'motivo_anulacion': 'Otro'})
        self.assertEqual(res_re_ing.status_code, 302)
        recibo.refresh_from_db()
        self.assertEqual(recibo.motivo_anulacion, 'Importe mal cargado')

        res_re_egr = self.client.post(f'/tesoreria/egresos/{egreso.id}/anular/', {'motivo_anulacion': 'Otro'})
        self.assertEqual(res_re_egr.status_code, 302)
        egreso.refresh_from_db()
        self.assertEqual(egreso.motivo_anulacion, 'Comprobante duplicado')
