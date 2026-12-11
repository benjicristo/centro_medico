from django.test import TestCase, override_settings
from django.core import mail
from django.db import IntegrityError
from django.urls import reverse
from django.utils import timezone
from apps.usuarios.models import CustomUser, Persona
from apps.usuarios.forms import PersonalClinicaForm, PacienteClinicaForm
from apps.usuarios.email_service import email_verification_token_generator
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes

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
            role=CustomUser.Roles.PACIENTE
        )
        self.assertTrue(patient.email.startswith('paciente_'))
        self.assertTrue(patient.email.endswith('@centroescobar.com'))
        self.assertTrue(len(patient.email) > len('paciente_@centroescobar.com'))

    def test_non_patient_without_email_raises_integrity_error(self):
        CustomUser.objects.create(
            role=CustomUser.Roles.MEDICO
        )
        with self.assertRaises(IntegrityError):
            CustomUser.objects.create(
                role=CustomUser.Roles.MEDICO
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
        response_get = self.client.get('/usuarios/logout/')
        self.assertEqual(response_get.status_code, 405)
        response = self.client.post('/usuarios/logout/')
        self.assertRedirects(response, '/usuarios/login/')

    @override_settings(DEBUG=True)
    def test_login_renders_monticulo_and_quick_role_when_debug(self):
        response = self.client.get('/usuarios/login/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'monticulo-banner-container')
        self.assertContains(response, 'quick-role-select')
        self.assertContains(response, 'demo.admin@centroescobar.com')
        self.assertContains(response, 'demo.medico@centroescobar.com')
        self.assertContains(response, 'demo.recepcion@centroescobar.com')
        self.assertContains(response, 'demo.enfermeria@centroescobar.com')
        self.assertContains(response, 'demo.paciente@centroescobar.com')
        self.assertNotContains(response, 'testuser@centroescobar.com')

        login_resp = self.client.post('/usuarios/login/', {
            'username': 'demo.medico@centroescobar.com',
            'password': 'Demo1234!',
        })
        self.assertRedirects(login_resp, '/dashboard/')

    @override_settings(DEBUG=False)
    def test_login_hides_quick_role_when_debug_false(self):
        response = self.client.get('/usuarios/login/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'monticulo-banner-container')
        self.assertNotContains(response, 'quick-role-select')

    def test_login_respects_safe_next_url_only(self):
        response = self.client.post('/usuarios/login/?next=/clinica/agenda/', {
            'username': 'testuser@centroescobar.com',
            'password': 'password123',
            'next': '/clinica/agenda/',
        })
        self.assertRedirects(response, '/clinica/agenda/', fetch_redirect_response=False)

        self.client.logout()
        response_unsafe = self.client.post('/usuarios/login/?next=https://evil.example.com', {
            'username': 'testuser@centroescobar.com',
            'password': 'password123',
            'next': 'https://evil.example.com',
        })
        self.assertRedirects(response_unsafe, '/dashboard/')

    def test_health_check_endpoint(self):
        res = self.client.get('/health')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {'ok': True, 'status': 'ok'})

        res_slash = self.client.get('/health/')
        self.assertEqual(res_slash.status_code, 200)
        self.assertEqual(res_slash.json(), {'ok': True, 'status': 'ok'})

        res_head = self.client.head('/health')
        self.assertEqual(res_head.status_code, 200)

        res_post = self.client.post('/health')
        self.assertEqual(res_post.status_code, 405)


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

    def test_trash_modal_rendered_instead_of_native_confirm_in_gestion_and_pacientes(self):
        """Las vistas de personal y pacientes deben usar modales Bootstrap y no confirm() nativo."""
        staff_user = CustomUser.objects.create_user(
            email='staff_pausado@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.MEDICO,
            is_active=False
        )
        Persona.objects.create(
            user=staff_user,
            nombres='Carlos',
            apellido_paterno='Gomez',
            numero_documento='7654321'
        )

        resp_gestion = self.client.get(reverse('gestion_usuarios') + '?sede=todas')
        self.assertEqual(resp_gestion.status_code, 200)
        self.assertContains(resp_gestion, 'id="modalMoverPapeleraPersonal"')
        self.assertContains(resp_gestion, 'btn-mover-papelera-personal')
        self.assertNotContains(resp_gestion, "confirm('")

        resp_pacientes = self.client.get(reverse('gestion_pacientes') + '?sede=todas')
        self.assertEqual(resp_pacientes.status_code, 200)
        self.assertContains(resp_pacientes, 'id="modalConfirmarPapeleraPaciente"')
        self.assertNotContains(resp_pacientes, "confirm('")

        resp_gestion_papelera = self.client.get(reverse('gestion_usuarios') + '?estado=papelera')
        self.assertEqual(resp_gestion_papelera.status_code, 200)
        self.assertContains(resp_gestion_papelera, 'id="modalRestaurarPersonal"')

        resp_pacientes_papelera = self.client.get(reverse('gestion_pacientes') + '?estado=papelera')
        self.assertEqual(resp_pacientes_papelera.status_code, 200)
        self.assertContains(resp_pacientes_papelera, 'id="modalRestaurarPaciente"')

    def test_papelera_isolated_by_active_sede(self):
        from apps.clinica.models import CentroMedico
        s1 = CentroMedico.objects.create(nombre='Sede Pap 1', direccion='Dir 1', es_principal=True, activo=True)
        s2 = CentroMedico.objects.create(nombre='Sede Pap 2', direccion='Dir 2', es_principal=False, activo=True)

        superadmin = CustomUser.objects.create_superuser(email='sup_pap@centroescobar.com', password='password123')
        med_del = CustomUser.objects.create_user(email='med_del_s1@centroescobar.com', password='password123', role=CustomUser.Roles.MEDICO, is_active=False, eliminado=True)
        Persona.objects.create(user=med_del, nombres='EliminadoUno', apellido_paterno='SedeUno', numero_documento='55001122', centro_medico=s1)

        pac_del = CustomUser.objects.create_user(email='pac_del_s1@centroescobar.com', password='password123', role=CustomUser.Roles.PACIENTE, is_active=False, eliminado=True)
        Persona.objects.create(user=pac_del, nombres='PacienteElimUno', apellido_paterno='SedeUno', numero_documento='55001133', centro_medico=s1)

        self.client.force_login(superadmin)
        self.client.get(reverse('cambiar_sede', kwargs={'sede_id': s2.pk}))

        r_staff_s2 = self.client.get(reverse('gestion_usuarios'))
        self.assertEqual(r_staff_s2.context['total_eliminados'], 0)
        self.assertNotContains(r_staff_s2, 'Registrar Personal en esta Sede')

        r_staff_s2_pap = self.client.get(reverse('gestion_usuarios') + '?estado=papelera&sede=activa')
        self.assertNotContains(r_staff_s2_pap, 'EliminadoUno')

        r_pac_s2 = self.client.get(reverse('gestion_pacientes'))
        self.assertEqual(r_pac_s2.context['total_eliminados'], 0)
        self.assertContains(r_pac_s2, 'Lista de Pacientes')
        self.assertNotContains(r_pac_s2, 'Directorio de Pacientes')

        r_pac_s2_pap = self.client.get(reverse('gestion_pacientes') + '?estado=papelera&sede=activa')
        self.assertNotContains(r_pac_s2_pap, 'PacienteElimUno')


class EmailVerificationResetTest(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            email='admin_verif@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ADMIN
        )
        self.paciente_user = CustomUser.objects.create_user(
            email='benjicristo99@gmail.com',
            password='password123',
            role=CustomUser.Roles.PACIENTE,
            is_active=True,
            email_verificado=True,
            fecha_verificacion_email=timezone.now()
        )
        self.paciente_persona = Persona.objects.create(
            user=self.paciente_user,
            nombres='Cristofer',
            apellido_paterno='Mamani',
            tipo_documento='CI',
            numero_documento='77889900',
            genero='M',
            fecha_nacimiento='1999-09-27'
        )
        self.medico_user = CustomUser.objects.create_user(
            email='medico_verif@gmail.com',
            password='password123',
            role=CustomUser.Roles.MEDICO,
            is_active=True,
            email_verificado=True,
            fecha_verificacion_email=timezone.now()
        )
        self.medico_persona = Persona.objects.create(
            user=self.medico_user,
            nombres='Carlos',
            apellido_paterno='Mendoza',
            tipo_documento='CI',
            numero_documento='8473920',
            genero='M',
            fecha_nacimiento='1985-06-12',
            departamento_residencia='LP'
        )
        self.client.login(email='admin_verif@centroescobar.com', password='password123')

    def test_model_save_resets_verification_when_email_changes(self):
        self.paciente_user.email = 'benjicristo999@gmail.com'
        self.paciente_user.save()
        self.paciente_user.refresh_from_db()
        self.assertFalse(self.paciente_user.email_verificado)
        self.assertIsNone(self.paciente_user.fecha_verificacion_email)

        # Revertir al correo anterior tampoco restaura la verificación automáticamente
        self.paciente_user.email = 'benjicristo99@gmail.com'
        self.paciente_user.save(update_fields=['email'])
        self.paciente_user.refresh_from_db()
        self.assertFalse(self.paciente_user.email_verificado)
        self.assertIsNone(self.paciente_user.fecha_verificacion_email)

    def test_model_save_preserves_verification_when_email_unchanged(self):
        fecha_orig = self.paciente_user.fecha_verificacion_email
        self.paciente_user.email = 'BENJICRISTO99@gmail.com'
        self.paciente_user.is_active = True
        self.paciente_user.save()
        self.paciente_user.refresh_from_db()
        self.assertTrue(self.paciente_user.email_verificado)
        self.assertEqual(self.paciente_user.fecha_verificacion_email, fecha_orig)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_edit_patient_email_resets_verification_and_requires_reverification_on_revert(self):
        url_edit = reverse('registrar_paciente') + f'?edit={self.paciente_persona.pk}'

        # 1. Editar sin cambiar el correo mantiene el estado verificado y no reenvía enlace
        resp_same = self.client.post(url_edit, {
            'edit_id': self.paciente_persona.pk,
            'nombres': 'Cristofer',
            'apellido_paterno': 'Mamani',
            'tipo_documento': 'CI',
            'numero_documento': '77889900',
            'genero': 'M',
            'fecha_nacimiento': '1999-09-27',
            'email': 'benjicristo99@gmail.com',
            'telefono_principal': '71122334',
            'password': '77889900',
            'confirm_password': '77889900',
        })
        self.assertRedirects(resp_same, reverse('gestion_pacientes'))
        self.paciente_user.refresh_from_db()
        self.assertTrue(self.paciente_user.email_verificado)
        self.assertEqual(len(mail.outbox), 0)

        # 2. Editar correo verificado (benjicristo99 -> benjicristo999) quita la verificación y envía enlace nuevo
        resp_change = self.client.post(url_edit, {
            'edit_id': self.paciente_persona.pk,
            'nombres': 'Cristofer',
            'apellido_paterno': 'Mamani',
            'tipo_documento': 'CI',
            'numero_documento': '77889900',
            'genero': 'M',
            'fecha_nacimiento': '1999-09-27',
            'email': 'benjicristo999@gmail.com',
            'password': '77889900',
            'confirm_password': '77889900',
        })
        self.assertRedirects(resp_change, reverse('gestion_pacientes'))
        self.paciente_user.refresh_from_db()
        self.assertEqual(self.paciente_user.email, 'benjicristo999@gmail.com')
        self.assertFalse(self.paciente_user.email_verificado)
        self.assertIsNone(self.paciente_user.fecha_verificacion_email)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['benjicristo999@gmail.com'])

        # 3. Verificar benjicristo999 con su token válido y comprobar un solo uso
        uid = urlsafe_base64_encode(force_bytes(self.paciente_user.pk))
        token_999 = email_verification_token_generator.make_token(self.paciente_user)
        verify_url_999 = reverse('verificar_correo_paciente', kwargs={'uidb64': uid, 'token': token_999})
        resp_verify = self.client.get(verify_url_999)
        self.assertTemplateUsed(resp_verify, 'usuarios/verificacion_exitosa.html')
        self.paciente_user.refresh_from_db()
        self.assertTrue(self.paciente_user.email_verificado)
        self.assertIsNotNone(self.paciente_user.fecha_verificacion_email)

        # El mismo enlace ya consumido no puede reutilizarse
        resp_reuse = self.client.get(verify_url_999)
        self.assertTemplateUsed(resp_reuse, 'usuarios/verificacion_fallida.html')

        # 4. Volver a ingresar el correo anterior (benjicristo99@gmail.com) debe pedir verificación de nuevo
        mail.outbox.clear()
        resp_revert = self.client.post(url_edit, {
            'edit_id': self.paciente_persona.pk,
            'nombres': 'Cristofer',
            'apellido_paterno': 'Mamani',
            'tipo_documento': 'CI',
            'numero_documento': '77889900',
            'genero': 'M',
            'fecha_nacimiento': '1999-09-27',
            'email': 'benjicristo99@gmail.com',
            'password': '77889900',
            'confirm_password': '77889900',
        })
        self.assertRedirects(resp_revert, reverse('gestion_pacientes'))
        self.paciente_user.refresh_from_db()
        self.assertEqual(self.paciente_user.email, 'benjicristo99@gmail.com')
        self.assertFalse(self.paciente_user.email_verificado)
        self.assertIsNone(self.paciente_user.fecha_verificacion_email)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['benjicristo99@gmail.com'])

        # El token anterior de benjicristo999 ya no sirve para benjicristo99
        resp_old_token = self.client.get(verify_url_999)
        self.assertTemplateUsed(resp_old_token, 'usuarios/verificacion_fallida.html')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_edit_patient_clear_email_assigns_provisional_and_unverifies(self):
        url_edit = reverse('registrar_paciente') + f'?edit={self.paciente_persona.pk}'
        resp = self.client.post(url_edit, {
            'edit_id': self.paciente_persona.pk,
            'nombres': 'Cristofer',
            'apellido_paterno': 'Mamani',
            'tipo_documento': 'CI',
            'numero_documento': '77889900',
            'genero': 'M',
            'fecha_nacimiento': '1999-09-27',
            'email': '',
            'password': '77889900',
            'confirm_password': '77889900',
        })
        self.assertRedirects(resp, reverse('gestion_pacientes'))
        self.paciente_user.refresh_from_db()
        self.assertTrue(self.paciente_user.email.endswith('@centroescobar.com'))
        self.assertFalse(self.paciente_user.email_verificado)
        self.assertIsNone(self.paciente_user.fecha_verificacion_email)
        self.assertEqual(len(mail.outbox), 0)

    def test_edit_staff_email_resets_verification(self):
        url_edit = reverse('registrar_personal') + f'?edit={self.medico_persona.pk}'
        resp = self.client.post(url_edit, {
            'edit_id': self.medico_persona.pk,
            'nombres': 'Carlos',
            'apellido_paterno': 'Mendoza',
            'tipo_documento': 'CI',
            'numero_documento': '8473920',
            'genero': 'M',
            'fecha_nacimiento': '1985-06-12',
            'departamento_residencia': 'LP',
            'role': CustomUser.Roles.MEDICO,
            'email': 'medico_nuevo_verif@gmail.com',
        })
        self.assertRedirects(resp, reverse('gestion_usuarios'))
        self.medico_user.refresh_from_db()
        self.assertEqual(self.medico_user.email, 'medico_nuevo_verif@gmail.com')
        self.assertFalse(self.medico_user.email_verificado)
        self.assertIsNone(self.medico_user.fecha_verificacion_email)


class Phase1SecurityTests(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            email='sec_admin@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ADMIN
        )
        self.recep = CustomUser.objects.create_user(
            email='sec_recep@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.RECEPCIONISTA
        )
        self.paciente = CustomUser.objects.create_user(
            email='sec_pac@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.PACIENTE
        )
        self.admin_persona = Persona.objects.create(
            user=self.admin,
            nombres='Admin',
            apellido_paterno='Uno',
            numero_documento='9000001'
        )

    def test_recepcionista_cannot_edit_admin_via_registrar_paciente(self):
        self.client.login(email='sec_recep@centroescobar.com', password='password123')
        res = self.client.get(reverse('registrar_paciente') + f'?edit={self.admin_persona.pk}')
        self.assertEqual(res.status_code, 404)

    def test_purga_cache_requires_admin_and_post(self):
        self.client.login(email='sec_pac@centroescobar.com', password='password123')
        res_pac = self.client.post(reverse('purga_cache'), HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(res_pac.status_code, 403)

        self.client.login(email='sec_admin@centroescobar.com', password='password123')
        res_get = self.client.get(reverse('purga_cache'))
        self.assertEqual(res_get.status_code, 405)
        res_post = self.client.post(reverse('purga_cache'), HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(res_post.status_code, 200)

    def test_cambiar_sede_blocks_open_redirect(self):
        self.client.login(email='sec_admin@centroescobar.com', password='password123')
        res = self.client.get(reverse('cambiar_sede', kwargs={'sede_id': 9999}) + '?next=https://evil.example.com')
        self.assertRedirects(res, reverse('dashboard'), fetch_redirect_response=False)

    def test_unified_patient_service_and_unique_doc_constraint(self):
        from apps.usuarios.services import registrar_o_actualizar_paciente, PacienteRegistroError

        res = registrar_o_actualizar_paciente(
            {
                'nombres': 'Laura',
                'apellido_paterno': 'Quispe',
                'tipo_documento': 'CI',
                'numero_documento': '55443322',
                'complemento_doc': '1A',
                'telefono': '76543210',
                'genero': 'F',
            },
            usar_unusable_si_sin_password=True,
        )
        self.assertEqual(res['persona'].telefono_principal, '76543210')
        self.assertTrue(res['user'].email.endswith('@centroescobar.com'))

        with self.assertRaises(PacienteRegistroError):
            registrar_o_actualizar_paciente({
                'nombres': 'Otra',
                'tipo_documento': 'CI',
                'numero_documento': '55443322',
                'complemento_doc': '1A',
            })

        u2 = CustomUser.objects.create_user(email='dup_doc@test.com', role=CustomUser.Roles.PACIENTE)
        with self.assertRaises(IntegrityError):
            Persona.objects.create(
                user=u2,
                nombres='Dup',
                tipo_documento='CI',
                numero_documento='55443322',
                complemento_doc='1A',
            )


class AjustesVsConfiguracionTests(TestCase):
    """Verifica la separación entre Ajustes (todos los roles) y Configuración del Sistema (solo ADMIN)."""

    def setUp(self):
        self.roles_usuarios = {}
        for role_code, role_val in [
            ('admin', CustomUser.Roles.ADMIN),
            ('medico', CustomUser.Roles.MEDICO),
            ('recep', CustomUser.Roles.RECEPCIONISTA),
            ('enf', CustomUser.Roles.ENFERMERIA),
            ('pac', CustomUser.Roles.PACIENTE),
        ]:
            u = CustomUser.objects.create_user(
                email=f'aj_{role_code}@centroescobar.com',
                password='password123',
                role=role_val,
            )
            self.roles_usuarios[role_code] = u

        self.pac_persona = Persona.objects.create(
            user=self.roles_usuarios['pac'],
            nombres='Paciente',
            apellido_paterno='Prueba',
            numero_documento='77110022',
            telefono_principal='70011223',
        )

    def test_all_authenticated_roles_can_access_ajustes(self):
        rutas_ajustes = [
            'ajustes_hub',
            'configuracion_diseno',
            'configuracion_mantenimiento',
            'ajustes_notificaciones',
            'ajustes_acerca',
        ]
        for role_code, user_obj in self.roles_usuarios.items():
            self.client.force_login(user_obj)
            for route_name in rutas_ajustes:
                res = self.client.get(reverse(route_name))
                self.assertEqual(
                    res.status_code,
                    200,
                    f"El rol {role_code} debería poder acceder a {route_name}",
                )

    def test_mi_perfil_reutiliza_detalle_usuario_existente(self):
        pac = self.roles_usuarios['pac']
        self.client.force_login(pac)

        res = self.client.get(reverse('mi_perfil'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'usuarios/detalle.html')
        self.assertTrue(res.context['es_mi_perfil'])
        self.assertFalse(res.context['puede_editar_ficha'])
        self.assertContains(res, 'Ficha Oficial del Paciente')
        self.assertContains(res, 'Volver a Ajustes')
        self.assertContains(res, 'Editar mis datos')
        self.assertNotContains(res, 'Editar Ficha')

        res_upd = self.client.post(reverse('mi_perfil_actualizar'), {
            'telefono_principal': '77712345',
            'direccion_residencia': 'Av. 6 de Marzo #450',
            'ce_nombres': 'Maria Perez',
            'ce_parentesco': 'Madre',
            'ce_telefono': '77799999',
        })
        self.assertRedirects(res_upd, reverse('mi_perfil'))
        pac.persona.refresh_from_db()
        self.assertEqual(pac.persona.telefono_principal, '77712345')
        self.assertEqual(pac.persona.direccion_residencia, 'Av. 6 de Marzo #450')
        self.assertEqual(pac.persona.contacto_emergencia.nombres, 'Maria Perez')

    def test_ajustes_notificaciones_inbox_reminders_and_preferences(self):
        import json
        from datetime import timedelta
        from apps.clinica.models import CitaMedica
        from apps.usuarios.models import PreferenciaUsuario, NotificacionUsuario
        from apps.usuarios.notifications import notificar_cita_emitida

        pac = self.roles_usuarios['pac']
        med = self.roles_usuarios['medico']
        ahora_local = timezone.localtime(timezone.now())
        en_una_hora = ahora_local + timedelta(minutes=45)
        cita = CitaMedica.objects.create(
            codigo_cita='FCH-TEST-NOTIF-01',
            numero_ficha=1,
            paciente=pac,
            medico=med,
            fecha=en_una_hora.date(),
            hora_inicio=en_una_hora.time(),
            hora_fin=(en_una_hora + timedelta(minutes=20)).time(),
        )
        notificar_cita_emitida(cita)

        self.client.force_login(pac)
        res_get = self.client.get(reverse('ajustes_notificaciones'))
        self.assertEqual(res_get.status_code, 200)
        self.assertContains(res_get, 'Se generó su Ficha Médica #01')
        self.assertContains(res_get, 'id="modalDetalleNotificacion"')
        self.assertNotContains(res_get, 'Notificaciones del Sistema')

        notif = NotificacionUsuario.objects.filter(user=pac).first()
        self.assertIsNotNone(notif)
        self.assertFalse(notif.leida)

        # Marcar una notificación como leída vía JSON
        res_read = self.client.post(
            reverse('ajustes_notificaciones'),
            data=json.dumps({'accion': 'marcar_leida', 'notificacion_id': notif.id}),
            content_type='application/json',
        )
        self.assertEqual(res_read.status_code, 200)
        self.assertTrue(res_read.json()['ok'])
        notif.refresh_from_db()
        self.assertTrue(notif.leida)

        # Marcar todas y limpiar leídas
        res_all = self.client.post(
            reverse('ajustes_notificaciones'),
            data=json.dumps({'accion': 'marcar_todas'}),
            content_type='application/json',
        )
        self.assertEqual(res_all.status_code, 200)
        self.assertEqual(res_all.json()['data']['unread_count'], 0)

        res_clean = self.client.post(
            reverse('ajustes_notificaciones'),
            data=json.dumps({'accion': 'eliminar_leidas'}),
            content_type='application/json',
        )
        self.assertEqual(res_clean.status_code, 200)
        self.assertEqual(NotificacionUsuario.objects.filter(user=pac).count(), 0)

        # Preferencias de aviso (compatibilidad)
        res_pref = self.client.post(
            reverse('ajustes_notificaciones'),
            data=json.dumps({
                'notificar_correo_citas': False,
                'notificar_campanas': True,
                'alertas_sonoras': False,
                'resumen_diario': True,
            }),
            content_type='application/json',
        )
        self.assertEqual(res_pref.status_code, 200)
        payload = res_pref.json()
        self.assertTrue(payload['ok'])
        self.assertFalse(payload['data']['notificar_correo_citas'])
        self.assertTrue(payload['data']['resumen_diario'])

        pref = PreferenciaUsuario.objects.get(user=pac)
        self.assertFalse(pref.notificar_correo_citas)
        self.assertFalse(pref.alertas_sonoras)
        self.assertTrue(pref.resumen_diario)

    def test_notificaciones_detecta_cita_expirada_y_recomienda_reprogramar(self):
        from datetime import timedelta
        from apps.clinica.models import CitaMedica
        from apps.usuarios.models import NotificacionUsuario

        pac = self.roles_usuarios['pac']
        med = self.roles_usuarios['medico']
        ayer = timezone.localtime(timezone.now()) - timedelta(days=1)

        cita_expirada = CitaMedica.objects.create(
            codigo_cita='FCH-EXP-01',
            numero_ficha=7,
            paciente=pac,
            medico=med,
            fecha=ayer.date(),
            hora_inicio=ayer.time(),
            hora_fin=(ayer + timedelta(minutes=20)).time(),
            estado=CitaMedica.Estados.PROGRAMADA,
        )
        # Simular que existía un recordatorio previo sin leer para la cita
        NotificacionUsuario.objects.create(
            user=pac,
            tipo=NotificacionUsuario.Tipos.RECORDATORIO,
            titulo='Su cita es hoy · ¡Prepárese!',
            mensaje='Recordatorio anterior',
            codigo_referencia=f"REM-HOY-{cita_expirada.codigo_cita}",
            leida=False,
        )

        self.client.force_login(pac)
        res = self.client.get(reverse('ajustes_notificaciones'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'No pudo alcanzar su cita')
        self.assertContains(res, 'pasó a Inasistencia')
        self.assertContains(res, 'reprogramar su cita y emitir una nueva ficha')
        self.assertContains(res, f'reprogramar={cita_expirada.codigo_cita}')
        self.assertContains(res, 'Reprogramar / Nueva Ficha')

        # La cita expirada debe pasar automáticamente a NO_ASISTIO (Inasistencia)
        cita_expirada.refresh_from_db()
        self.assertEqual(cita_expirada.estado, CitaMedica.Estados.NO_ASISTIO)

        # Debe desaparecer de Citas Programadas y aparecer en Inasistencias del Historial
        res_prog = self.client.get(reverse('citas_programadas'))
        self.assertEqual(res_prog.status_code, 200)
        self.assertNotContains(res_prog, cita_expirada.codigo_cita)

        res_hist = self.client.get(reverse('citas_historial'))
        self.assertEqual(res_hist.status_code, 200)
        self.assertEqual(res_hist.context['stats_paciente']['inasistencias'], 1)
        self.assertContains(res_hist, cita_expirada.codigo_cita)
        self.assertContains(res_hist, 'Inasistencia')
        self.assertContains(res_hist, 'Reprogramar')

        notif_exp = NotificacionUsuario.objects.filter(
            user=pac,
            codigo_referencia=f"EXP-{cita_expirada.codigo_cita}",
        ).first()
        self.assertIsNotNone(notif_exp)
        self.assertEqual(notif_exp.tipo, NotificacionUsuario.Tipos.EXPIRADA)

        # El recordatorio previo debe quedar marcado como leído para no contradecir al aviso de expiración
        rem_prev = NotificacionUsuario.objects.get(
            user=pac,
            codigo_referencia=f"REM-HOY-{cita_expirada.codigo_cita}",
        )
        self.assertTrue(rem_prev.leida)

    def test_notificaciones_ventana_tolerancia_15_min_antes_de_expirar(self):
        from datetime import timedelta
        from apps.clinica.models import CitaMedica
        from apps.usuarios.models import NotificacionUsuario

        pac = self.roles_usuarios['pac']
        med = self.roles_usuarios['medico']
        ahora_local = timezone.localtime(timezone.now())
        hace_5_min = ahora_local - timedelta(minutes=5)
        en_25_min = ahora_local + timedelta(minutes=25)

        # Solo ejecutar la prueba de mismo día si hace 5 min y en 25 min pertenecen al mismo día calendario
        if hace_5_min.date() == ahora_local.date() and en_25_min.date() == ahora_local.date():
            cita_en_tolerancia = CitaMedica.objects.create(
                codigo_cita='FCH-TOL-15',
                numero_ficha=9,
                paciente=pac,
                medico=med,
                fecha=ahora_local.date(),
                hora_inicio=hace_5_min.time(),
                hora_fin=en_25_min.time(),
                estado=CitaMedica.Estados.PROGRAMADA,
            )

            self.client.force_login(pac)
            res = self.client.get(reverse('ajustes_notificaciones'))
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, 'En tolerancia')
            self.assertNotContains(res, 'No pudo alcanzar su cita')

            cita_en_tolerancia.refresh_from_db()
            self.assertEqual(cita_en_tolerancia.estado, CitaMedica.Estados.PROGRAMADA)
            self.assertTrue(
                NotificacionUsuario.objects.filter(
                    user=pac,
                    codigo_referencia=f"ATRASO-{cita_en_tolerancia.codigo_cita}",
                ).exists()
            )

    def test_mantenimiento_only_optimization_and_admin_guard(self):
        self.client.force_login(self.roles_usuarios['pac'])
        res_pac = self.client.get(reverse('configuracion_mantenimiento'))
        self.assertEqual(res_pac.status_code, 200)
        self.assertFalse(res_pac.context['es_admin'])
        self.assertNotIn('comprobantes_recientes', res_pac.context)

        self.client.force_login(self.roles_usuarios['admin'])
        res_admin = self.client.get(reverse('configuracion_mantenimiento'))
        self.assertEqual(res_admin.status_code, 200)
        self.assertTrue(res_admin.context['es_admin'])
        self.assertNotIn('comprobantes_recientes', res_admin.context)

    def test_configuracion_sistema_only_admin_and_sidebar_separation(self):
        rutas_admin = [
            'editar_reporte_config',
            'editar_ticket_config',
            'panel_auditoria',
            'panel_respaldos',
        ]
        # Paciente no debe acceder a Configuración del Sistema ni ver su grupo en el sidebar
        self.client.force_login(self.roles_usuarios['pac'])
        for route_name in rutas_admin:
            res = self.client.get(reverse(route_name))
            self.assertRedirects(res, reverse('dashboard'), fetch_redirect_response=False)

        res_pac_ajax = self.client.post(
            reverse('purga_cache'),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res_pac_ajax.status_code, 403)

        res_pac_view = self.client.get(reverse('ajustes_hub'))
        self.assertContains(res_pac_view, 'Ajustes')
        self.assertContains(res_pac_view, 'Mi Perfil')
        self.assertContains(res_pac_view, 'Apariencia Visual')
        self.assertContains(res_pac_view, 'Optimización')
        self.assertContains(res_pac_view, 'Notificaciones')
        self.assertContains(res_pac_view, 'Acerca del Sistema')
        self.assertNotContains(res_pac_view, 'Almacenamiento')
        self.assertNotContains(res_pac_view, 'Configuración del Sistema')
        self.assertNotContains(res_pac_view, 'Instalaciones')

        # Ningún rol no-ADMIN debe ver Instalaciones ni acceder a sedes/consultorios
        for role_code in ('medico', 'recep', 'enf', 'pac'):
            self.client.force_login(self.roles_usuarios[role_code])
            res_nav = self.client.get(reverse('configuracion_diseno'))
            self.assertNotContains(res_nav, 'Instalaciones')
            self.assertRedirects(self.client.get(reverse('clinica_sedes')), reverse('dashboard'), fetch_redirect_response=False)
            self.assertRedirects(self.client.get(reverse('clinica_consultorios')), reverse('dashboard'), fetch_redirect_response=False)

        # Administrador sí ve Configuración del Sistema, Instalaciones y Ajustes, y accede a las rutas ADMIN
        from apps.clinica.models import CentroMedico
        CentroMedico.objects.get_or_create(
            nombre='Sede Prueba Instalaciones',
            defaults={'direccion': 'Av. Principal 100', 'es_principal': True, 'activo': True},
        )
        self.client.force_login(self.roles_usuarios['admin'])
        res_admin_view = self.client.get(reverse('configuracion_diseno'))
        self.assertContains(res_admin_view, 'Configuración del Sistema')
        self.assertContains(res_admin_view, 'Instalaciones')
        self.assertContains(res_admin_view, 'Ajustes')

        for route_name in rutas_admin + ['clinica_sedes', 'clinica_consultorios']:
            res = self.client.get(reverse(route_name))
            self.assertEqual(res.status_code, 200)




