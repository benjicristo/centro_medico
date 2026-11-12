from django.test import TestCase
from django.db import IntegrityError
from django.urls import reverse
from apps.usuarios.models import CustomUser, Persona
from apps.usuarios.forms import PersonalClinicaForm, PacienteClinicaForm

class CustomUserModelTest(TestCase):
    def test_create_user_with_email(self):
        user = CustomUser.objects.create_user(
            email='TEST@Example.com',
            password='password123',
            role=CustomUser.Roles.MEDICO
        )
        self.assertEqual(user.email, 'test@example.com')
        self.assertTrue(user.check_password('password123'))
        self.assertEqual(user.role, CustomUser.Roles.MEDICO)

    def test_create_superuser(self):
        admin_user = CustomUser.objects.create_superuser(
            email='admin@centroescobar.com',
            password='adminpassword'
        )
        self.assertTrue(admin_user.is_staff)
        self.assertTrue(admin_user.is_superuser)
        self.assertEqual(admin_user.role, CustomUser.Roles.ADMIN)

    def test_create_user_without_email_fails(self):
        with self.assertRaises(ValueError):
            CustomUser.objects.create_user(email='', password='password123', role=CustomUser.Roles.MEDICO)

    def test_create_patient_user_without_email_succeeds(self):
        patient = CustomUser.objects.create_user(email='', role=CustomUser.Roles.PACIENTE)
        self.assertTrue(patient.email.startswith('paciente_'))
        self.assertTrue(patient.email.endswith('@centroescobar.com'))

    def test_patient_provisional_email_generation(self):
        patient = CustomUser.objects.create(
            role=CustomUser.Roles.PACIENTE,
            phone='66666666'
        )
        self.assertTrue(patient.email.startswith('paciente_'))
        self.assertTrue(patient.email.endswith('@centroescobar.com'))
        self.assertTrue(len(patient.email) > len('paciente_@centroescobar.com'))

    def test_non_patient_without_email_raises_integrity_error(self):
        CustomUser.objects.create(
            role=CustomUser.Roles.MEDICO,
            phone='70000001'
        )
        with self.assertRaises(IntegrityError):
            CustomUser.objects.create(
                role=CustomUser.Roles.MEDICO,
                phone='70000002'
            )


class CustomUserViewsTest(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            email='testuser@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.MEDICO
        )

    def test_home_page_status(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'web/index.html')

    def test_login_page_status(self):
        response = self.client.get('/usuarios/login/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'usuarios/login.html')

    def test_login_success(self):
        response = self.client.post('/usuarios/login/', {
            'username': 'testuser@centroescobar.com',
            'password': 'password123'
        })
        self.assertRedirects(response, '/dashboard/')

    def test_login_failure(self):
        response = self.client.post('/usuarios/login/', {
            'username': 'testuser@centroescobar.com',
            'password': 'wrongpassword'
        })
        self.assertEqual(response.status_code, 200)
        messages_list = list(response.context['messages'])
        self.assertEqual(len(messages_list), 1)
        self.assertEqual(str(messages_list[0]), 'Correo o contraseña incorrectos.')

    def test_dashboard_unauthenticated_redirects(self):
        response = self.client.get('/dashboard/')
        self.assertRedirects(response, '/usuarios/login/?next=/dashboard/')

    def test_dashboard_authenticated(self):
        self.client.login(email='testuser@centroescobar.com', password='password123')
        response = self.client.get('/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'usuarios/dashboard.html')

    def test_logout(self):
        self.client.login(email='testuser@centroescobar.com', password='password123')
        response = self.client.get('/usuarios/logout/')
        self.assertRedirects(response, '/usuarios/login/')


class PacienteClinicaFormTest(TestCase):
    def test_form_validation_success(self):
        form_data = {
            'nombres': 'María del Carmen',
            'apellido_paterno': 'Pérez',
            'apellido_materno': 'Gómez',
            'tipo_documento': 'CI',
            'numero_documento': '9876543',
            'expedido_pais': 'LP',
            'complemento_doc': '1A',
            'fecha_nacimiento': '1990-05-15',
            'genero': 'F'
        }
        form = PacienteClinicaForm(data=form_data)
        self.assertTrue(form.is_valid())

    def test_form_validation_future_date(self):
        from datetime import date, timedelta
        future_date = (date.today() + timedelta(days=5)).strftime('%Y-%m-%d')
        form_data = {
            'nombres': 'Maria',
            'apellido_paterno': 'Pérez',
            'apellido_materno': 'Gómez',
            'tipo_documento': 'CI',
            'numero_documento': '9876543',
            'fecha_nacimiento': future_date,
            'genero': 'F'
        }
        form = PacienteClinicaForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn('fecha_nacimiento', form.errors)


class PersonalClinicaFormTest(TestCase):
    def test_personal_form_clean_names_and_clean_phone(self):
        data = {
            'email': 'medico_nuevo@centroescobar.com',
            'password': 'password123',
            'confirm_password': 'password123',
            'role': CustomUser.Roles.MEDICO,
            'nombres': 'Carlos Eduardo  ',
            'apellido_paterno': '  Mendoza ',
            'apellido_materno': 'Vargas',
            'tipo_documento': 'CI',
            'numero_documento': '8473920',
            'fecha_nacimiento': '1985-06-12',
            'genero': 'M',
            'telefono_principal': '+591 75993320',
            'departamento_residencia': 'LP',
        }
        form = PersonalClinicaForm(data=data)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['nombres'], 'Carlos Eduardo')
        self.assertEqual(form.cleaned_data['apellido_paterno'], 'Mendoza')

    def test_personal_form_invalid_names_rejected(self):
        data = {
            'email': 'invalido@centroescobar.com',
            'password': 'password123',
            'confirm_password': 'password123',
            'role': CustomUser.Roles.MEDICO,
            'nombres': 'Carlos 123$$',
            'tipo_documento': 'CI',
            'numero_documento': '8473920',
            'fecha_nacimiento': '1985-06-12',
            'genero': 'M',
        }
        form = PersonalClinicaForm(data=data)
        self.assertFalse(form.is_valid())
        self.assertIn('nombres', form.errors)


class UsuarioSoftDeleteWorkflowTest(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            email='admin_sd@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ADMIN
        )
        self.paciente_user = CustomUser.objects.create_user(
            email='paciente_sd@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.PACIENTE,
            is_active=True
        )
        self.paciente_persona = Persona.objects.create(
            user=self.paciente_user,
            nombres='Juan',
            apellido_paterno='Perez',
            numero_documento='1234567'
        )
        self.client.login(email='admin_sd@centroescobar.com', password='password123')

    def test_soft_delete_rejected_if_user_is_active(self):
        """No se puede eliminar directamente un usuario activo; primero debe pausarse."""
        url = reverse('toggle_usuario_activo', kwargs={'pk': self.paciente_user.pk})
        self.client.post(url, {'accion': 'eliminar'})
        self.paciente_user.refresh_from_db()
        self.assertFalse(self.paciente_user.eliminado)
        self.assertTrue(self.paciente_user.is_active)

    def test_soft_delete_succeeds_when_paused(self):
        """Un usuario pausado puede moverse a la papelera (soft delete)."""
        url = reverse('toggle_usuario_activo', kwargs={'pk': self.paciente_user.pk})
        self.client.post(url, {'accion': 'pausar'})
        self.paciente_user.refresh_from_db()
        self.assertFalse(self.paciente_user.is_active)
        self.assertFalse(self.paciente_user.eliminado)

        self.client.post(url, {'accion': 'eliminar'})
        self.paciente_user.refresh_from_db()
        self.assertTrue(self.paciente_user.eliminado)
        self.assertIsNotNone(self.paciente_user.fecha_eliminacion)

    def test_deleted_user_excluded_from_operational_listings(self):
        """Los usuarios en papelera no aparecen en los listados operativos regulares."""
        self.paciente_user.is_active = False
        self.paciente_user.eliminado = True
        self.paciente_user.save()

        response = self.client.get(reverse('gestion_pacientes'))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(self.paciente_persona, response.context['pacientes'])

        response_papelera = self.client.get(reverse('gestion_pacientes') + '?estado=papelera')
        self.assertEqual(response_papelera.status_code, 200)
        self.assertIn(self.paciente_persona, response_papelera.context['pacientes'])

    def test_restore_user_from_trash_returns_to_paused_state(self):
        """Restaurar un usuario de la papelera lo deja en estado pausado/inactivo para revisión."""
        self.paciente_user.is_active = False
        self.paciente_user.eliminado = True
        self.paciente_user.save()

        url = reverse('toggle_usuario_activo', kwargs={'pk': self.paciente_user.pk})
        self.client.post(url, {'accion': 'restaurar'})
        self.paciente_user.refresh_from_db()

        self.assertFalse(self.paciente_user.eliminado)
        self.assertIsNone(self.paciente_user.fecha_eliminacion)
        self.assertFalse(self.paciente_user.is_active)

    def test_validation_message_when_paciente_exists_in_trash(self):
        """Muestra mensaje claro indicando que el registro ya existe en la papelera si coincide el documento o email."""
        self.paciente_user.is_active = False
        self.paciente_user.eliminado = True
        self.paciente_user.save()

        form_data = {
            'nombres': 'Otro Nombre',
            'tipo_documento': 'CI',
            'numero_documento': self.paciente_persona.numero_documento,
            'email': 'nuevo_correo@test.com',
            'fecha_nacimiento': '1995-01-01',
            'genero': 'M'
        }
        form = PacienteClinicaForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn('Ya existe un registro con este dato en la Papelera', str(form.errors['numero_documento']))

