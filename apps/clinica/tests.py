from django.test import TestCase
from django.db import IntegrityError
from .models import CentroMedico, Consultorio

class ClinicaModelsTest(TestCase):
    def setUp(self):
        self.centro_principal = CentroMedico.objects.create(
            nombre='Centro Médico Principal',
            nit='123456789',
            direccion='Av. Arce #123',
            telefono='2222222',
            email='principal@medico.com',
            es_principal=True
        )

    def test_centro_medico_creation(self):
        self.assertEqual(self.centro_principal.nombre, 'Centro Médico Principal')
        self.assertEqual(str(self.centro_principal), 'Centro Médico Principal')

    def test_consultorio_creation(self):
        sala = Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consultorio 101',
            piso=1,
            tipo=Consultorio.TipoConsultorio.CONSULTA_GENERAL
        )
        self.assertEqual(sala.nombre, 'Consultorio 101')
        self.assertEqual(sala.piso, 1)
        self.assertEqual(sala.tipo, Consultorio.TipoConsultorio.CONSULTA_GENERAL)
        self.assertEqual(str(sala), 'Consultorio 101 - Piso 1 (Centro Médico Principal)')

    def test_consultorio_unique_together_constraint(self):
        # Crear la primera sala en el centro principal
        Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consultorio 102',
            piso=1
        )
        # Intentar crear otra sala con el mismo nombre en el mismo centro debe fallar con IntegrityError
        with self.assertRaises(IntegrityError):
            Consultorio.objects.create(
                centro_medico=self.centro_principal,
                nombre='Consultorio 102',
                piso=2
            )

    def test_consultorio_same_name_different_centres_success(self):
        # Crear otro centro medico
        centro_secundario = CentroMedico.objects.create(
            nombre='Sede Sur',
            direccion='Calle 15 Calacoto',
            telefono='2777777'
        )
        # Crear 'Consultorio 102' en el centro principal
        Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consultorio 102',
            piso=1
        )
        # Crear 'Consultorio 102' en el centro secundario debe tener éxito
        sala_secundaria = Consultorio.objects.create(
            centro_medico=centro_secundario,
            nombre='Consultorio 102',
            piso=1
        )
        self.assertEqual(sala_secundaria.centro_medico, centro_secundario)


from django.contrib.auth import get_user_model
from django.urls import reverse

User = get_user_model()

class ClinicaViewsTest(TestCase):
    def setUp(self):
        # Crear usuario para autenticación
        self.user = User.objects.create_user(
            email='admin@medico.com',
            password='password123',
            role='ADMIN'
        )
        self.client.login(email='admin@medico.com', password='password123')
        
        # Crear sedes de prueba
        self.centro_principal = CentroMedico.objects.create(
            nombre='Centro Médico Principal',
            nit='123456789',
            direccion='Av. Arce #123',
            telefono='2222222',
            email='principal@medico.com',
            es_principal=True
        )
        self.centro_secundario = CentroMedico.objects.create(
            nombre='Sede Sur',
            direccion='Calle 15 Calacoto',
            telefono='2777777',
            es_principal=False
        )

    def test_clinica_sede_eliminar_logical_delete(self):
        # Enviar petición POST para eliminar lógicamente la sub-sede
        url = reverse('clinica_sede_eliminar', args=[self.centro_secundario.pk])
        response = self.client.post(url)
        
        # Debe redireccionar a la vista de sedes
        self.assertRedirects(response, reverse('clinica_sedes'))
        
        # La sub-sede debe haber quedado inactiva en la base de datos
        self.centro_secundario.refresh_from_db()
        self.assertFalse(self.centro_secundario.activo)
        
    def test_clinica_sede_eliminar_principal_logical_delete(self):
        # Enviar petición POST para eliminar lógicamente la sede principal
        url = reverse('clinica_sede_eliminar', args=[self.centro_principal.pk])
        response = self.client.post(url)
        
        # Debe redireccionar a la vista de sedes
        self.assertRedirects(response, reverse('clinica_sedes'))
        
        # La sede principal debe estar inactiva y desmarcada como es_principal
        self.centro_principal.refresh_from_db()
        self.assertFalse(self.centro_principal.activo)
        self.assertFalse(self.centro_principal.es_principal)
