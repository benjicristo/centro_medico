from django.test import TestCase
from django.db import IntegrityError
from apps.usuarios.models import CustomUser
from apps.usuarios.forms import PersonaForm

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
            CustomUser.objects.create_user(email='', password='password123')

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


class PersonaFormTest(TestCase):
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
        form = PersonaForm(data=form_data)
        self.assertTrue(form.is_valid())

    def test_form_validation_invalid_nombres(self):
        form_data = {
            'nombres': 'Maria 123',  # Números inválidos
            'apellido_paterno': 'Pérez',
            'apellido_materno': 'Gómez',
            'tipo_documento': 'CI',
            'numero_documento': '9876543',
            'fecha_nacimiento': '1990-05-15',
            'genero': 'F'
        }
        form = PersonaForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn('nombres', form.errors)
        self.assertEqual(form.errors['nombres'][0], 'Los nombres solo pueden contener letras y espacios, sin números o símbolos.')

    def test_form_validation_invalid_apellido(self):
        form_data = {
            'nombres': 'Maria',
            'apellido_paterno': 'Pérez@',  # Caracter especial inválido
            'apellido_materno': 'Gómez',
            'tipo_documento': 'CI',
            'numero_documento': '9876543',
            'fecha_nacimiento': '1990-05-15',
            'genero': 'F'
        }
        form = PersonaForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn('apellido_paterno', form.errors)
        self.assertEqual(form.errors['apellido_paterno'][0], 'El apellido paterno solo puede contener letras y espacios, sin números o símbolos.')
