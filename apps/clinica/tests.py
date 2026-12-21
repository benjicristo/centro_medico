from datetime import time, date, timedelta
from django.test import TestCase
from django.db import IntegrityError
from .models import (
    CentroMedico, CentroMedicoTelefono, Consultorio, TipoConsultorio,
    HorarioMedico, HorarioNoDisponible, ReportHeaderConfig, TicketConfig
)
from .forms import HorarioMedicoForm, HorarioNoDisponibleForm, ConsultorioForm, CentroMedicoForm

class ClinicaModelsTest(TestCase):
    def setUp(self):
        self.centro_principal = CentroMedico.objects.create(
            nombre='Centro Médico Principal',
            nit='123456789',
            direccion='Av. Arce #123',
            email='principal@medico.com',
            es_principal=True
        )
        CentroMedicoTelefono.objects.create(centro_medico=self.centro_principal, numero='2222222', es_principal=True)
        self.tipo_general = TipoConsultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consulta General'
        )

    def test_centro_medico_creation(self):
        self.assertEqual(self.centro_principal.nombre, 'Centro Médico Principal')
        self.assertEqual(str(self.centro_principal), 'Centro Médico Principal')

    def test_consultorio_creation(self):
        sala = Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consultorio 101',
            piso=1,
            tipo=self.tipo_general
        )
        self.assertEqual(sala.nombre, 'Consultorio 101')
        self.assertEqual(sala.piso, 1)
        self.assertEqual(sala.tipo, self.tipo_general)
        self.assertEqual(str(sala), 'Consultorio 101 - Piso 1 (Centro Médico Principal)')

    def test_consultorio_unique_together_constraint(self):
        # Crear la primera sala en el centro principal
        Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consultorio 102',
            piso=1,
            tipo=self.tipo_general
        )
        # Intentar crear otra sala con el mismo nombre en el mismo centro debe fallar con IntegrityError
        with self.assertRaises(IntegrityError):
            Consultorio.objects.create(
                centro_medico=self.centro_principal,
                nombre='Consultorio 102',
                piso=2,
                tipo=self.tipo_general
            )

    def test_consultorio_same_name_different_centres_success(self):
        # Crear otro centro medico
        centro_secundario = CentroMedico.objects.create(
            nombre='Sede Sur',
            direccion='Calle 15 Calacoto'
        )
        CentroMedicoTelefono.objects.create(centro_medico=centro_secundario, numero='2777777', es_principal=True)
        tipo_secundario = TipoConsultorio.objects.create(
            centro_medico=centro_secundario,
            nombre='Consulta General'
        )
        # Crear 'Consultorio 102' en el centro principal
        Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consultorio 102',
            piso=1,
            tipo=self.tipo_general
        )
        # Crear 'Consultorio 102' en el centro secundario debe tener éxito
        sala_secundaria = Consultorio.objects.create(
            centro_medico=centro_secundario,
            nombre='Consultorio 102',
            piso=1,
            tipo=tipo_secundario
        )
        self.assertEqual(sala_secundaria.centro_medico, centro_secundario)



from django.contrib.auth import get_user_model
from django.urls import reverse
from apps.usuarios.models import Persona
from apps.auditoria.models import LogAuditoria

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
            email='principal@medico.com',
            numero_pisos=3,
            total_salas=15,
            es_principal=True
        )
        self.centro_secundario = CentroMedico.objects.create(
            nombre='Sede Sur',
            direccion='Calle 15 Calacoto',
            es_principal=False
        )
        self.tipo_general = TipoConsultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consulta General'
        )
        self.tipo_quirofano = TipoConsultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Quirófano'
        )

    def test_clinica_sede_eliminar_logical_delete(self):
        # Para eliminar en 2 pasos: primero debe estar inactiva
        self.centro_secundario.activo = False
        self.centro_secundario.save()
        url = reverse('clinica_sede_eliminar', args=[self.centro_secundario.pk])
        response = self.client.post(url)
        
        # Debe redireccionar a la vista de sedes
        self.assertRedirects(response, reverse('clinica_sedes'))
        
        # La sub-sede debe haber quedado eliminada lógicamente en la base de datos
        self.centro_secundario.refresh_from_db()
        self.assertTrue(self.centro_secundario.eliminado)
        self.assertFalse(self.centro_secundario.activo)
        
    def test_clinica_sede_eliminar_principal_logical_delete(self):
        # Para eliminar en 2 pasos: primero debe estar inactiva
        self.centro_principal.activo = False
        self.centro_principal.save()
        url = reverse('clinica_sede_eliminar', args=[self.centro_principal.pk])
        response = self.client.post(url)
        
        # Debe redireccionar a la vista de sedes
        self.assertRedirects(response, reverse('clinica_sedes'))
        
        # La sede principal debe estar eliminada lógicamente y desmarcada como es_principal
        self.centro_principal.refresh_from_db()
        self.assertTrue(self.centro_principal.eliminado)
        self.assertFalse(self.centro_principal.es_principal)

    def test_clinica_consultorios_get_and_filter(self):
        # Crear consultorios asociados al centro principal
        c1 = Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consultorio 101',
            piso=1,
            tipo=self.tipo_general
        )
        c2 = Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Quirófano 1',
            piso=2,
            tipo=self.tipo_quirofano
        )

        response = self.client.get(reverse('clinica_consultorios'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['consultorios']), 2)

        # Probar filtro por tipo
        response_filtered = self.client.get(reverse('clinica_consultorios') + f'?tipo={self.tipo_quirofano.id}')
        self.assertEqual(response_filtered.status_code, 200)
        self.assertEqual(len(response_filtered.context['consultorios']), 1)
        self.assertEqual(response_filtered.context['consultorios'][0].nombre, 'Quirófano 1')

    def test_clinica_consultorios_create_post(self):
        url = reverse('clinica_consultorios')
        data = {
            'nombre': 'Sala de Espera Norte',
            'piso': 1,
            'tipo': self.tipo_general.id,
            'activo': 'on'
        }
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse('clinica_consultorios'))

        # Verificar que se creó
        nuevo = Consultorio.objects.get(nombre='Sala de Espera Norte')
        self.assertEqual(nuevo.piso, 1)
        self.assertEqual(nuevo.tipo, self.tipo_general)
        self.assertTrue(nuevo.activo)
        self.assertEqual(nuevo.centro_medico, self.centro_principal)

    def test_clinica_consultorios_edit_post(self):
        c = Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consultorio 105',
            piso=1,
            tipo=self.tipo_general
        )
        url = reverse('clinica_consultorios')
        data = {
            'consultorio_id': c.pk,
            'nombre': 'Consultorio 105 Modificado',
            'piso': 2,
            'tipo': self.tipo_quirofano.id,
            'activo': 'on'
        }
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse('clinica_consultorios'))

        c.refresh_from_db()
        self.assertEqual(c.nombre, 'Consultorio 105 Modificado')
        self.assertEqual(c.piso, 2)
        self.assertEqual(c.tipo, self.tipo_quirofano)

    def test_clinica_consultorio_toggle_activo(self):
        c = Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Triaje Urgencias',
            piso=1,
            tipo=self.tipo_general,
            activo=True
        )
        url = reverse('clinica_consultorio_toggle_activo', args=[c.pk])
        response = self.client.post(url)
        self.assertRedirects(response, reverse('clinica_consultorios'))

        c.refresh_from_db()
        self.assertFalse(c.activo)

        # Alternar de vuelta
        response = self.client.post(url)
        c.refresh_from_db()
        self.assertTrue(c.activo)

    def test_clinica_consultorio_eliminar(self):
        c = Consultorio.objects.create(
            centro_medico=self.centro_principal,
            nombre='Consultorio Temporal',
            piso=3,
            tipo=self.tipo_general,
            activo=False  # Para eliminar en 2 pasos: primero debe estar inactivo
        )
        url = reverse('clinica_consultorio_eliminar', args=[c.pk])
        response = self.client.post(url)
        self.assertRedirects(response, reverse('clinica_consultorios'))

        c.refresh_from_db()
        self.assertTrue(c.eliminado)
        self.assertFalse(c.activo)

    def test_clinica_tipo_consultorio_guardar_and_delete(self):
        # Crear un nuevo tipo de sala por el admin
        url_guardar = reverse('clinica_tipo_consultorio_guardar')
        data = {
            'nombre': 'Laboratorio Clínico',
            'descripcion': 'Toma de muestras',
            'activo': 'on'
        }
        response = self.client.post(url_guardar, data)
        self.assertRedirects(response, reverse('clinica_consultorios'))

        tipo_nuevo = TipoConsultorio.objects.get(nombre='Laboratorio Clínico')
        self.assertEqual(tipo_nuevo.centro_medico, self.centro_principal)

        # Probar petición AJAX para inserción en caliente
        ajax_data = {
            'nombre': 'Sala de Rayos X',
            'activo': 'on'
        }
        response_ajax = self.client.post(url_guardar, ajax_data, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(response_ajax.status_code, 200)
        self.assertEqual(response_ajax.json()['status'], 'ok')
        self.assertEqual(response_ajax.json()['nombre'], 'Sala de Rayos X')

        # Eliminar el tipo creado (debe estar inactivo para borrado en 2 pasos)
        tipo_nuevo.activo = False
        tipo_nuevo.save()
        url_eliminar = reverse('clinica_tipo_consultorio_eliminar', args=[tipo_nuevo.pk])
        response_del = self.client.post(url_eliminar)
        self.assertRedirects(response_del, reverse('clinica_consultorios'))
        tipo_nuevo.refresh_from_db()
        self.assertTrue(tipo_nuevo.eliminado)

    def test_consultorios_y_salas_generan_logs_auditoria(self):
        # 1. Creación de consultorio
        url_crear = reverse('clinica_consultorios')
        data = {
            'nombre': 'Consultorio Test Auditoría',
            'piso': 1,
            'tipo': self.tipo_general.id,
            'activo': 'on'
        }
        self.client.post(url_crear, data)
        c = Consultorio.objects.get(nombre='Consultorio Test Auditoría')

        log_creacion = LogAuditoria.objects.filter(
            modulo='Clínica - Consultorios y Salas',
            accion=LogAuditoria.Acciones.CREACION,
            metadatos__id=c.id
        ).first()
        self.assertIsNotNone(log_creacion)
        self.assertIn('Consultorio Test Auditoría', log_creacion.descripcion)

        # 2. Toggle activo/inactivo (Desactivación)
        url_toggle = reverse('clinica_consultorio_toggle_activo', args=[c.pk])
        self.client.post(url_toggle)
        log_desact = LogAuditoria.objects.filter(
            modulo='Clínica - Consultorios y Salas',
            accion=LogAuditoria.Acciones.DESACTIVACION,
            metadatos__id=c.id
        ).first()
        self.assertIsNotNone(log_desact)

        # 3. Modificación
        data_edit = {
            'consultorio_id': c.pk,
            'nombre': 'Consultorio Test Auditoría Modificado',
            'piso': 2,
            'tipo': self.tipo_general.id,
            'activo': 'on'
        }
        self.client.post(url_crear, data_edit)
        log_mod = LogAuditoria.objects.filter(
            modulo='Clínica - Consultorios y Salas',
            accion=LogAuditoria.Acciones.MODIFICACION,
            metadatos__id=c.id
        ).first()
        self.assertIsNotNone(log_mod)

        # 4. Eliminación (Paso previo: desactivar para permitir mover a papelera)
        c.activo = False
        c.save()
        url_del = reverse('clinica_consultorio_eliminar', args=[c.pk])
        self.client.post(url_del)
        log_del = LogAuditoria.objects.filter(
            modulo='Clínica - Consultorios y Salas',
            accion=LogAuditoria.Acciones.ELIMINACION,
            metadatos__id=c.id
        ).first()
        self.assertIsNotNone(log_del)


class HorariosMedicosTest(TestCase):
    def setUp(self):
        self.centro_principal = CentroMedico.objects.create(
            nombre='Centro Médico Principal',
            email='principal@test.com',
            es_principal=True,
            activo=True,
            numero_pisos=1,
            total_salas=5
        )
        self.centro_secundario = CentroMedico.objects.create(
            nombre='Centro Médico Secundario',
            email='secundario@test.com',
            es_principal=False,
            activo=True,
            numero_pisos=1,
            total_salas=3
        )
        self.admin = User.objects.create_user(
            email='admin_horario@test.com',
            password='pass123Password',
            role='ADMIN'
        )
        self.medico1 = User.objects.create_user(
            email='medico1@test.com',
            password='pass123Password',
            role='MEDICO'
        )
        self.persona1 = Persona.objects.create(
            user=self.medico1,
            nombres='Carlos',
            apellido_paterno='Escobar',
            centro_medico=self.centro_principal
        )
        self.medico2 = User.objects.create_user(
            email='medico2@test.com',
            password='pass123Password',
            role='MEDICO'
        )
        self.persona2 = Persona.objects.create(
            user=self.medico2,
            nombres='Ana',
            apellido_paterno='Rojas',
            centro_medico=self.centro_principal
        )
        self.paciente = User.objects.create_user(
            email='paciente@test.com',
            password='pass123Password',
            role='PACIENTE'
        )

    def test_horario_medico_model_creation(self):
        horario = HorarioMedico.objects.create(
            medico=self.medico1,
            dia_semana=0, # Lunes
            hora_inicio=time(8, 0),
            hora_fin=time(12, 0),
            duracion_consulta=20,
            tipo_atencion='Consulta General',
            nota='Consultorio 1'
        )
        self.assertEqual(horario.dia_semana, 0)
        self.assertTrue('Lunes' in str(horario))

    def test_horario_no_disponible_model_creation(self):
        nd = HorarioNoDisponible.objects.create(
            medico=self.medico1,
            fecha=date(2026, 11, 15),
            hora_inicio=time(9, 0),
            hora_fin=time(11, 0),
            motivo='Permiso médico'
        )
        self.assertEqual(nd.motivo, 'Permiso médico')
        self.assertTrue('No disponible' in str(nd))

    def test_horario_form_validation_overlap(self):
        HorarioMedico.objects.create(
            medico=self.medico1,
            dia_semana=1, # Martes
            hora_inicio=time(8, 0),
            hora_fin=time(12, 0),
            duracion_consulta=20,
            tipo_atencion='Consulta General',
            activo=True
        )

        # Form con rango solapado (9:00 a 11:00) en el mismo día debe ser inválido
        form_overlap = HorarioMedicoForm(data={
            'medico': self.medico1.id,
            'dia_semana': 1,
            'hora_inicio': '09:00',
            'hora_fin': '11:00',
            'duracion_consulta': 20,
            'tipo_atencion': 'Especialidad',
            'activo': True
        })
        self.assertFalse(form_overlap.is_valid())
        self.assertTrue('conflicto de horario' in str(form_overlap.errors))

    def test_horario_form_validation_order(self):
        # Hora inicio mayor o igual a hora fin
        form = HorarioMedicoForm(data={
            'medico': self.medico1.id,
            'dia_semana': 2,
            'hora_inicio': '14:00',
            'hora_fin': '10:00',
            'duracion_consulta': 20,
            'tipo_atencion': 'Consulta General',
            'activo': True
        })
        self.assertFalse(form.is_valid())
        self.assertTrue('anterior a la hora de finalización' in str(form.errors))

    def test_horario_no_disponible_form_validation(self):
        form_incompleto = HorarioNoDisponibleForm(data={
            'medico': self.medico1.id,
            'fecha': '2026-11-20',
            'hora_inicio': '08:00',
            'hora_fin': '',
            'motivo': 'Capacitación'
        })
        self.assertFalse(form_incompleto.is_valid())
        self.assertTrue('ambas vacías' in str(form_incompleto.errors))

    def test_medico_asignar_turnos_view_permissions(self):
        url = reverse('medico_asignar_turnos')

        # 1. Admin puede acceder
        self.client.login(email='admin_horario@test.com', password='pass123Password')
        res_admin = self.client.get(url)
        self.assertEqual(res_admin.status_code, 200)
        self.assertContains(res_admin, 'Gestión de Turnos y Agenda Médica')

        # 2. Médico puede acceder y se selecciona a sí mismo
        self.client.login(email='medico1@test.com', password='pass123Password')
        res_medico = self.client.get(url)
        self.assertEqual(res_medico.status_code, 200)
        self.assertEqual(res_medico.context['selected_medico'], self.medico1)

        # 3. Paciente no puede acceder (redirige al dashboard con error)
        self.client.login(email='paciente@test.com', password='pass123Password')
        res_paciente = self.client.get(url)
        self.assertRedirects(res_paciente, reverse('dashboard'))

    def test_medicos_aislados_por_sede_activa(self):
        """Verifica que al cambiar de sede activa, no se listen médicos de otra sede."""
        self.client.login(email='admin_horario@test.com', password='pass123Password')
        url = reverse('medico_asignar_turnos')

        # Con la sede principal activa (donde están asignados medico1 y medico2)
        res_principal = self.client.get(url)
        self.assertEqual(res_principal.status_code, 200)
        self.assertEqual(len(res_principal.context['medicos']), 2)

        # Cambiar sede activa a centro_secundario (donde NO hay médicos asignados)
        session = self.client.session
        session['active_sede_id'] = self.centro_secundario.id
        session.save()

        res_secundaria = self.client.get(url)
        self.assertEqual(res_secundaria.status_code, 200)
        self.assertEqual(len(res_secundaria.context['medicos']), 0)
        self.assertIsNone(res_secundaria.context['selected_medico'])
        self.assertContains(res_secundaria, 'No hay médicos asignados')

    def test_horario_guardar_and_eliminar_ajax(self):
        self.client.login(email='medico1@test.com', password='pass123Password')
        url_guardar = reverse('horario_guardar')

        # Guardar turno propio
        data = {
            'medico': self.medico1.id,
            'dia_semana': 3, # Jueves
            'hora_inicio': '08:00',
            'hora_fin': '12:00',
            'duracion_consulta': 20,
            'tipo_atencion': 'Consulta Matutina',
            'activo': True
        }
        res = self.client.post(url_guardar, data, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['ok'])
        horario_creado = HorarioMedico.objects.get(medico=self.medico1, dia_semana=3)

        # Médico 1 intenta guardar horario para Médico 2 -> debe responder 403
        data_ajena = data.copy()
        data_ajena['medico'] = self.medico2.id
        res_403 = self.client.post(url_guardar, data_ajena, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(res_403.status_code, 403)

        # Desactivar el turno creado (desactivación lógica en lugar de borrado físico)
        url_eliminar = reverse('horario_eliminar', args=[horario_creado.id])
        res_del = self.client.post(url_eliminar, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(res_del.status_code, 200)
        horario_creado.refresh_from_db()
        self.assertFalse(horario_creado.activo)

    def test_horario_no_disponible_guardar_and_eliminar_ajax(self):
        self.client.login(email='admin_horario@test.com', password='pass123Password')
        url_guardar = reverse('horario_no_disponible_guardar')

        data = {
            'medico': self.medico1.id,
            'fecha': '2026-12-01',
            'hora_inicio': '08:00',
            'hora_fin': '13:00',
            'motivo': 'Vacaciones oficiales'
        }
        res = self.client.post(url_guardar, data, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['ok'])

        nd = HorarioNoDisponible.objects.get(medico=self.medico1, fecha='2026-12-01')

        # Eliminar el bloqueo
        url_eliminar = reverse('horario_no_disponible_eliminar', args=[nd.id])
        res_del = self.client.post(url_eliminar, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(res_del.status_code, 200)
        self.assertFalse(HorarioNoDisponible.objects.filter(id=nd.id).exists())

    def test_medico_configurar_horarios_view(self):
        url = reverse('medico_configurar_horarios')

        # 1. Admin accede y ve la interfaz completa de configuración
        self.client.login(email='admin_horario@test.com', password='pass123Password')
        res_admin = self.client.get(url)
        self.assertEqual(res_admin.status_code, 200)
        self.assertContains(res_admin, 'Configuración de Horarios de Atención Semanal')
        self.assertContains(res_admin, 'Registrar Nuevo Turno')

        # 2. Médico accede y se bloquea a su propio usuario
        self.client.login(email='medico1@test.com', password='pass123Password')
        res_med = self.client.get(url)
        self.assertEqual(res_med.status_code, 200)
        self.assertEqual(res_med.context['selected_medico'], self.medico1)

        # 3. Paciente no tiene acceso y es redirigido
        self.client.login(email='paciente@test.com', password='pass123Password')
        res_pac = self.client.get(url)
        self.assertRedirects(res_pac, reverse('dashboard'))

    def test_horario_total_cupos_calculo_and_json(self):
        """
        Verifica el cálculo de cupos/fichas según el rango horario y duración,
        así como su entrega correcta en el endpoint JSON.
        """
        import datetime
        # Caso 1: 08:00 a 14:00 con 20 min -> 6 horas = 360 min -> 18 cupos
        h1 = HorarioMedico.objects.create(
            medico=self.medico1,
            dia_semana=0,
            hora_inicio=datetime.time(8, 0),
            hora_fin=datetime.time(14, 0),
            duracion_consulta=20,
            tipo_atencion='Consulta General',
            activo=True
        )
        self.assertEqual(h1.total_cupos, 18)
        self.assertEqual(h1.tiempo_total_formateado, '6h 00m')

        # Caso 2: Caso propuesto por el usuario: 03:00 a 17:00 con 20 min -> 14 horas = 840 min -> 42 cupos
        h2 = HorarioMedico.objects.create(
            medico=self.medico1,
            dia_semana=1,
            hora_inicio=datetime.time(3, 0),
            hora_fin=datetime.time(17, 0),
            duracion_consulta=20,
            tipo_atencion='Consulta Especializada',
            activo=True
        )
        self.assertEqual(h2.total_cupos, 42)
        self.assertEqual(h2.tiempo_total_formateado, '14h 00m')

        # Verificar respuesta JSON para el médico
        self.client.login(email='admin_horario@test.com', password='pass123Password')
        url_json = reverse('horarios_medico_listar_json', args=[self.medico1.id])
        res = self.client.get(url_json)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['ok'])
        # Total semanal de cupos debe ser 18 + 42 = 60
        self.assertEqual(data['total_cupos_semanales'], 60)
        self.assertEqual(len(data['turnos']), 2)
        self.assertEqual(data['turnos'][0]['total_cupos'], 18)
        self.assertEqual(data['turnos'][1]['total_cupos'], 42)

    def test_horarios_semanales_guardar_lote_ajax(self):
        """
        Prueba el guardado atómico por lote de la agenda semanal estilo Google Calendar.
        """
        import json
        url = reverse('horarios_semanales_guardar_lote')

        # 1. Médico configura su propia agenda semanal
        self.client.login(email='medico1@test.com', password='pass123Password')
        payload = {
            'medico_id': self.medico1.id,
            'tipo_atencion': 'Agendar cita médica',
            'duracion_consulta': 30,
            'nota': 'Consultorio 204',
            'dias': [
                {
                    'dia_semana': 0, # Lunes
                    'activo': True,
                    'intervalos': [
                        {'hora_inicio': '09:00', 'hora_fin': '17:00'}
                    ]
                },
                {
                    'dia_semana': 1, # Martes
                    'activo': True,
                    'intervalos': [
                        {'hora_inicio': '08:00', 'hora_fin': '12:00'},
                        {'hora_inicio': '14:00', 'hora_fin': '18:00'}
                    ]
                },
                {
                    'dia_semana': 6, # Domingo
                    'activo': False,
                    'intervalos': []
                }
            ]
        }

        res = self.client.post(url, json.dumps(payload), content_type='application/json')
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['ok'])
        # Turnos creados: 1 el lunes + 2 el martes = 3 turnos
        self.assertEqual(data['total_turnos'], 3)
        # Capacidad: Lun 8h/30m = 16 cupos; Mar 4h/30m=8 + 4h/30m=8 -> 16 cupos. Total = 32 cupos
        self.assertEqual(data['total_cupos_semanales'], 32)
        self.assertEqual(HorarioMedico.objects.filter(medico=self.medico1).count(), 3)

        # 2. Médico 2 intenta guardar agenda para Médico 1 -> 403 Prohibido
        self.client.login(email='medico2@test.com', password='pass123Password')
        res_403 = self.client.post(url, json.dumps(payload), content_type='application/json')
        self.assertEqual(res_403.status_code, 403)

        # 3. Médico 1 vuelve a iniciar sesión
        self.client.login(email='medico1@test.com', password='pass123Password')

        # 4. Crear una SEGUNDA agenda (ej. 'Emergencias') sin solapamiento -> ambas coexisten
        payload_segunda_agenda = {
            'medico_id': self.medico1.id,
            'tipo_atencion': 'Emergencias',
            'es_nueva': True,
            'duracion_consulta': 15,
            'color': '#d50000',
            'nota': 'Sala de Urgencias',
            'dias': [
                {
                    'dia_semana': 2, # Miércoles (diferente a Lun y Mar)
                    'activo': True,
                    'intervalos': [{'hora_inicio': '19:00', 'hora_fin': '23:00'}]
                }
            ]
        }
        res_segunda = self.client.post(url, json.dumps(payload_segunda_agenda), content_type='application/json')
        self.assertEqual(res_segunda.status_code, 200)
        self.assertTrue(res_segunda.json()['ok'])
        # Ahora deben existir 3 turnos de 'Agendar cita médica' + 1 de 'Emergencias' = 4 turnos
        self.assertEqual(HorarioMedico.objects.filter(medico=self.medico1).count(), 4)
        self.assertTrue(HorarioMedico.objects.filter(medico=self.medico1, tipo_atencion='Agendar cita médica').exists())
        self.assertTrue(HorarioMedico.objects.filter(medico=self.medico1, tipo_atencion='Emergencias').exists())

        # 5. Detección de colisión: intentar crear turno en Lunes 10:00 - 12:00 (solapado con Lun 09:00 - 17:00) -> 400
        payload_colision = {
            'medico_id': self.medico1.id,
            'tipo_atencion': 'Guardia Nocturna',
            'es_nueva': True,
            'duracion_consulta': 20,
            'dias': [
                {
                    'dia_semana': 0, # Lunes (choca con Agendar cita médica 09:00 - 17:00)
                    'activo': True,
                    'intervalos': [{'hora_inicio': '10:00', 'hora_fin': '12:00'}]
                }
            ]
        }
        res_colision = self.client.post(url, json.dumps(payload_colision), content_type='application/json')
        self.assertEqual(res_colision.status_code, 400)
        self.assertFalse(res_colision.json()['ok'])
        self.assertIn('choca con la agenda "Agendar cita médica"', res_colision.json()['mensaje'])

        # 6. Eliminar agenda específica sin afectar a las otras
        url_eliminar_agenda = reverse('horario_agenda_eliminar')
        res_del = self.client.post(url_eliminar_agenda, json.dumps({
            'medico_id': self.medico1.id,
            'tipo_atencion': 'Emergencias'
        }), content_type='application/json')
        self.assertEqual(res_del.status_code, 200)
        self.assertTrue(res_del.json()['ok'])
        # Emergencias ya no existe, pero Agendar cita médica sigue intacta con sus 3 turnos
        self.assertFalse(HorarioMedico.objects.filter(medico=self.medico1, tipo_atencion='Emergencias').exists())
        self.assertEqual(HorarioMedico.objects.filter(medico=self.medico1, tipo_atencion='Agendar cita médica').count(), 3)


class EstructuraFisicaClinicaTest(TestCase):
    """
    Pruebas unitarias para la coherencia de infraestructura física entre
    Centro Médico (pisos y capacidad) y Consultorios / Salas.
    """
    def setUp(self):
        self.sede = CentroMedico.objects.create(
            nombre='Clínica San Gabriel',
            nit='987654321',
            direccion='Av. Busch #500',
            email='contacto@sangabriel.com',
            numero_pisos=2,
            total_salas=3,
            es_principal=True
        )
        self.tipo = TipoConsultorio.objects.create(
            centro_medico=self.sede,
            nombre='Medicina General'
        )

    def test_centro_medico_defaults_e_infraestructura(self):
        """Verifica que los campos de infraestructura se almacenen correctamente."""
        self.assertEqual(self.sede.numero_pisos, 2)
        self.assertEqual(self.sede.total_salas, 3)

    def test_consultorio_form_choices_piso(self):
        """Verifica que el formulario genere los pisos según la convención PB y Piso 1."""
        form = ConsultorioForm(centro_medico=self.sede)
        # La sede tiene 2 niveles: Planta Baja (0) y Piso 1 (1)
        choices = dict(form.fields['piso'].choices)
        self.assertIn(0, choices)
        self.assertIn(1, choices)
        self.assertNotIn(2, choices)
        self.assertEqual(choices[0], 'Planta Baja (PB)')
        self.assertEqual(choices[1], 'Piso 1')

    def test_consultorio_form_limite_capacidad_salas(self):
        """Verifica que no se permita exceder el límite físico de salas de la sede."""
        # Registrar 3 consultorios (capacidad máxima de self.sede)
        for i in range(1, 4):
            Consultorio.objects.create(
                centro_medico=self.sede,
                nombre=f'Sala {i}',
                piso=1,
                tipo=self.tipo
            )
        
        # Intentar crear una cuarta sala mediante el formulario debe fallar por capacidad
        form = ConsultorioForm(data={
            'nombre': 'Sala Extra',
            'piso': 1,
            'tipo': self.tipo.id,
            'activo': True
        }, centro_medico=self.sede)
        self.assertFalse(form.is_valid())
        self.assertTrue(any('capacidad física total' in str(e) for e in form.non_field_errors()))

    def test_consultorio_form_piso_fuera_de_rango(self):
        """Verifica que no se permita registrar un consultorio en un piso superior al edificio."""
        form = ConsultorioForm(data={
            'nombre': 'Sala 105',
            'piso': 5, # El edificio solo tiene 2 pisos
            'tipo': self.tipo.id,
            'activo': True
        }, centro_medico=self.sede)
        self.assertFalse(form.is_valid())
        self.assertIn('piso', form.errors)


from apps.clinica.models import Especialidad

class ClinicaSoftDeleteWorkflowTest(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email='admin_clinica_sd@centroescobar.com',
            password='password123',
            role='ADMIN'
        )
        self.client.login(email='admin_clinica_sd@centroescobar.com', password='password123')

        self.sede = CentroMedico.objects.create(
            nombre='Sede Pruebas SoftDelete',
            direccion='Av. Pruebas 123',
            numero_pisos=2,
            total_salas=5,
            activo=True
        )
        self.tipo = TipoConsultorio.objects.create(
            centro_medico=self.sede,
            nombre='Tipo Quirúrgico',
            activo=True
        )
        self.consultorio = Consultorio.objects.create(
            centro_medico=self.sede,
            nombre='Quirófano A',
            tipo=self.tipo,
            piso=1,
            activo=True
        )
        self.especialidad = Especialidad.objects.create(
            nombre='Traumatología Avanzada',
            slug='traumatologia-avanzada',
            activo=True
        )
        self.consulta_general = Especialidad.objects.create(
            nombre='Consulta General',
            slug='consulta-general',
            activo=False
        )

        # Configurar sede activa en sesión
        session = self.client.session
        session['sede_activa_id'] = self.sede.id
        session.save()

    def test_consultorio_soft_delete_workflow(self):
        """Prueba ciclo completo de Consultorio: no borrar activo -> pausar -> soft delete -> restaurar a inactivo."""
        url_eliminar = reverse('clinica_consultorio_eliminar', kwargs={'pk': self.consultorio.pk})
        url_toggle = reverse('clinica_consultorio_toggle_activo', kwargs={'pk': self.consultorio.pk})
        url_restaurar = reverse('clinica_consultorio_restaurar', kwargs={'pk': self.consultorio.pk})

        # 1. Intentar eliminar cuando está activo: debe ser rechazado
        res = self.client.post(url_eliminar)
        self.consultorio.refresh_from_db()
        self.assertFalse(self.consultorio.eliminado)
        self.assertTrue(self.consultorio.activo)

        # 2. Desactivar
        self.client.post(url_toggle)
        self.consultorio.refresh_from_db()
        self.assertFalse(self.consultorio.activo)
        self.assertFalse(self.consultorio.eliminado)

        # 3. Mover a papelera (Soft delete)
        self.client.post(url_eliminar)
        self.consultorio.refresh_from_db()
        self.assertTrue(self.consultorio.eliminado)
        self.assertIsNotNone(self.consultorio.fecha_eliminacion)

        # 4. Restaurar: debe volver en estado inactivo/pausado
        self.client.post(url_restaurar)
        self.consultorio.refresh_from_db()
        self.assertFalse(self.consultorio.eliminado)
        self.assertIsNone(self.consultorio.fecha_eliminacion)
        self.assertFalse(self.consultorio.activo)

    def test_sede_soft_delete_workflow(self):
        """Prueba ciclo completo de Sede: no borrar activa -> pausar -> soft delete -> restaurar."""
        sub_sede = CentroMedico.objects.create(
            nombre='Sub-Sede Norte',
            direccion='Calle Norte 1',
            activo=True
        )
        url_eliminar = reverse('clinica_sede_eliminar', kwargs={'pk': sub_sede.pk})
        url_toggle = reverse('clinica_sede_toggle_activo', kwargs={'pk': sub_sede.pk})
        url_restaurar = reverse('clinica_sede_restaurar', kwargs={'pk': sub_sede.pk})

        # 1. Intentar eliminar activa -> rechazado
        self.client.post(url_eliminar)
        sub_sede.refresh_from_db()
        self.assertFalse(sub_sede.eliminado)
        self.assertTrue(sub_sede.activo)

        # 2. Desactivar
        self.client.post(url_toggle)
        sub_sede.refresh_from_db()
        self.assertFalse(sub_sede.activo)

        # 3. Soft delete
        self.client.post(url_eliminar)
        sub_sede.refresh_from_db()
        self.assertTrue(sub_sede.eliminado)
        self.assertIsNotNone(sub_sede.fecha_eliminacion)

        # 4. Restaurar
        self.client.post(url_restaurar)
        sub_sede.refresh_from_db()
        self.assertFalse(sub_sede.eliminado)
        self.assertIsNone(sub_sede.fecha_eliminacion)
        self.assertFalse(sub_sede.activo)

    def test_especialidad_soft_delete_workflow(self):
        """Prueba ciclo completo de Especialidad: protege consulta general, exige pausar, soft delete y restaurar."""
        url_eliminar_cg = reverse('especialidad_eliminar', kwargs={'pk': self.consulta_general.pk})
        res_cg = self.client.post(url_eliminar_cg)
        self.assertEqual(res_cg.status_code, 400)
        self.consulta_general.refresh_from_db()
        self.assertFalse(self.consulta_general.eliminado)

        url_eliminar = reverse('especialidad_eliminar', kwargs={'pk': self.especialidad.pk})
        url_toggle = reverse('especialidad_toggle_estado', kwargs={'pk': self.especialidad.pk})
        url_restaurar = reverse('especialidad_restaurar', kwargs={'pk': self.especialidad.pk})

        # 1. Intentar eliminar cuando activa -> rechazado
        res = self.client.post(url_eliminar)
        self.assertEqual(res.status_code, 400)
        self.especialidad.refresh_from_db()
        self.assertFalse(self.especialidad.eliminado)

        # 2. Pausar
        self.client.post(url_toggle)
        self.especialidad.refresh_from_db()
        self.assertFalse(self.especialidad.activo)

        # 3. Soft delete
        res_del = self.client.post(url_eliminar)
        self.assertEqual(res_del.status_code, 200)
        self.especialidad.refresh_from_db()
        self.assertTrue(self.especialidad.eliminado)
        self.assertIsNotNone(self.especialidad.fecha_eliminacion)

        # 4. Restaurar
        res_rest = self.client.post(url_restaurar)
        self.assertEqual(res_rest.status_code, 200)
        self.especialidad.refresh_from_db()
        self.assertFalse(self.especialidad.eliminado)
        self.assertIsNone(self.especialidad.fecha_eliminacion)
        self.assertFalse(self.especialidad.activo)

    def test_validation_message_when_consultorio_exists_in_trash(self):
        """Muestra mensaje claro en formulario si el consultorio ya existe en la papelera."""
        self.consultorio.activo = False
        self.consultorio.eliminado = True
        self.consultorio.save()

        form = ConsultorioForm(data={
            'nombre': self.consultorio.nombre,
            'piso': 1,
            'tipo': self.tipo.id,
            'activo': True
        }, centro_medico=self.sede)
        self.assertFalse(form.is_valid())
        self.assertIn('Ya existe un registro con este dato en la Papelera', str(form.errors['nombre']))


from django.utils import timezone
from apps.clinica.models import CitaMedica

class Phase1AgendaSecurityAndAtomicityTest(TestCase):
    def setUp(self):
        self.sede = CentroMedico.objects.create(
            nombre='Sede Fase1',
            direccion='Av. Test 1',
            es_principal=True,
            activo=True
        )
        self.tipo = TipoConsultorio.objects.create(centro_medico=self.sede, nombre='General', activo=True)
        self.consultorio = Consultorio.objects.create(
            centro_medico=self.sede, nombre='Cons 1', piso=0, tipo=self.tipo, activo=True
        )
        self.medico = User.objects.create_user(email='med_f1@test.com', password='password123', role='MEDICO', is_active=True)
        Persona.objects.create(user=self.medico, nombres='Medico', apellido_paterno='Uno', centro_medico=self.sede)
        self.enfermeria = User.objects.create_user(email='enf_f1@test.com', password='password123', role='ENFERMERIA', is_active=True)
        self.paciente1 = User.objects.create_user(email='pac1_f1@test.com', password='password123', role='PACIENTE', is_active=True)
        self.paciente2 = User.objects.create_user(email='pac2_f1@test.com', password='password123', role='PACIENTE', is_active=True)

        # Buscar próxima fecha que caiga en lunes (weekday=0)
        hoy = timezone.localdate()
        dias_hasta_lunes = (0 - hoy.weekday()) % 7
        if dias_hasta_lunes == 0:
            dias_hasta_lunes = 7
        self.fecha_lunes = hoy + timedelta(days=dias_hasta_lunes)

        self.horario = HorarioMedico.objects.create(
            medico=self.medico,
            consultorio=self.consultorio,
            dia_semana=0,
            hora_inicio=time(8, 0),
            hora_fin=time(12, 0),
            duracion_consulta=30,
            tipo_atencion='Consulta General',
            activo=True
        )

    def test_emitir_cita_rbac_and_validations(self):
        import json
        url_emitir = reverse('api_citas_emitir')
        payload = {
            'paciente_id': self.paciente1.id,
            'medico_id': self.medico.id,
            'fecha': self.fecha_lunes.strftime('%Y-%m-%d'),
            'hora_inicio': '08:00',
            'hora_fin': '08:30',
            'horario_id': self.horario.id,
            'tipo_atencion': 'Consulta General',
        }

        # 1. Enfermería no puede emitir citas
        self.client.login(email='enf_f1@test.com', password='password123')
        res_enf = self.client.post(url_emitir, json.dumps(payload), content_type='application/json', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(res_enf.status_code, 403)

        # 2. Horario fuera de turno del médico es rechazado
        self.client.login(email='pac1_f1@test.com', password='password123')
        bad_payload = dict(payload, hora_inicio='22:00', hora_fin='22:30')
        res_bad = self.client.post(url_emitir, json.dumps(bad_payload), content_type='application/json')
        self.assertEqual(res_bad.status_code, 400)

        # 3. Emisión válida para paciente1
        res_ok = self.client.post(url_emitir, json.dumps(payload), content_type='application/json')
        self.assertEqual(res_ok.status_code, 200)
        codigo_p1 = res_ok.json()['codigo_cita']

        # 4. Paciente2 no puede reprogramar la cita de Paciente1 (IDOR)
        self.client.login(email='pac2_f1@test.com', password='password123')
        idor_payload = dict(payload, hora_inicio='09:00', hora_fin='09:30', reprogramar_codigo=codigo_p1)
        res_idor = self.client.post(url_emitir, json.dumps(idor_payload), content_type='application/json')
        self.assertEqual(res_idor.status_code, 403)
        self.assertEqual(CitaMedica.objects.get(codigo_cita=codigo_p1).estado, CitaMedica.Estados.PROGRAMADA)

        # 5. Bloqueo HorarioNoDisponible impide emisión
        HorarioNoDisponible.objects.create(
            medico=self.medico, fecha=self.fecha_lunes, hora_inicio=time(10, 0), hora_fin=time(11, 0), motivo='Permiso'
        )
        blocked_payload = dict(payload, hora_inicio='10:00', hora_fin='10:30')
        res_blocked = self.client.post(url_emitir, json.dumps(blocked_payload), content_type='application/json')
        self.assertEqual(res_blocked.status_code, 409)

    def test_ticket_png_and_qr_hmac_protection(self):
        cita = CitaMedica.objects.create(
            codigo_cita='FCH-TEST-0001',
            numero_ficha=1,
            paciente=self.paciente1,
            medico=self.medico,
            centro_medico=self.sede,
            consultorio=self.consultorio,
            horario_medico=self.horario,
            fecha=self.fecha_lunes,
            hora_inicio=time(8, 0),
            hora_fin=time(8, 30),
            qr_codigo_seguro='secrettoken123456',
        )
        # Anónimo no puede descargar PNG
        res_anon = self.client.get(reverse('cita_ticket_png', kwargs={'codigo_cita': cita.codigo_cita}))
        self.assertEqual(res_anon.status_code, 302)

        # QR sin token o con token inválido retorna 403
        url_qr = reverse('cita_verificar_qr_view', kwargs={'codigo_cita': cita.codigo_cita})
        self.assertEqual(self.client.get(url_qr).status_code, 403)
        self.assertEqual(self.client.get(url_qr + '?t=invalido').status_code, 403)
        self.assertEqual(self.client.get(url_qr + '?t=secrettoken123456').status_code, 200)

    def test_horarios_guardar_lote_no_partial_commit_on_error(self):
        import json
        # Crear un segundo turno el martes que será descartado en el lote mientras modificamos el lunes
        martes_horario = HorarioMedico.objects.create(
            medico=self.medico,
            consultorio=self.consultorio,
            dia_semana=1,
            hora_inicio=time(8, 0),
            hora_fin=time(12, 0),
            duracion_consulta=30,
            tipo_atencion='Consulta General',
            activo=True
        )
        # Asociar cita futura al turno del martes
        CitaMedica.objects.create(
            codigo_cita='FCH-FUTURA-01',
            numero_ficha=1,
            paciente=self.paciente1,
            medico=self.medico,
            centro_medico=self.sede,
            consultorio=self.consultorio,
            horario_medico=martes_horario,
            fecha=self.fecha_lunes + timedelta(days=1),
            hora_inicio=time(8, 0),
            hora_fin=time(8, 30),
            estado=CitaMedica.Estados.PROGRAMADA,
            qr_codigo_seguro='tok123',
        )
        self.client.login(email='med_f1@test.com', password='password123')
        payload = {
            'medico_id': self.medico.id,
            'tipo_atencion': 'Consulta General',
            'original_tipo_atencion': 'Consulta General',
            'duracion_consulta': 30,
            'dias': [
                {'dia_semana': 0, 'activo': True, 'intervalos': [{'hora_inicio': '08:00', 'hora_fin': '15:00'}]},
                {'dia_semana': 1, 'activo': False, 'intervalos': []},
            ]
        }
        res = self.client.post(
            reverse('horarios_semanales_guardar_lote'),
            json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 400)
        # Verificar que el turno del lunes NO se modificó a las 15:00 (cero commits parciales)
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.hora_fin, time(12, 0))


class Phase2NormalizationAndORMTest(TestCase):
    def setUp(self):
        self.sede1 = CentroMedico.objects.create(nombre='Sede Uno', direccion='Av 1', es_principal=True, activo=True)
        self.sede2 = CentroMedico.objects.create(nombre='Sede Dos', direccion='Av 2', es_principal=False, activo=True)
        self.tipo1 = TipoConsultorio.objects.create(centro_medico=self.sede1, nombre='General 1', activo=True)
        self.tipo2 = TipoConsultorio.objects.create(centro_medico=self.sede2, nombre='General 2', activo=True)
        self.cons1 = Consultorio.objects.create(centro_medico=self.sede1, nombre='C101', piso=0, tipo=self.tipo1, activo=True)
        self.cons2 = Consultorio.objects.create(centro_medico=self.sede2, nombre='C201', piso=0, tipo=self.tipo2, activo=True)
        self.medico = User.objects.create_user(email='med_p2@test.com', password='password123', role='MEDICO', is_active=True)
        self.paciente = User.objects.create_user(email='pac_p2@test.com', password='password123', role='PACIENTE', is_active=True)

    def test_centromedico_form_normalizes_telefonos(self):
        form = CentroMedicoForm(data={
            'nombre': 'Sede Nueva FN1',
            'direccion': 'Calle Test #10',
            'telefono': '77703729; 2224455',
            'email': 'fn1@test.com',
            'numero_pisos': 1,
            'total_salas': 5,
            'activo': True,
        })
        self.assertTrue(form.is_valid(), form.errors)
        sede = form.save()
        self.assertEqual(sede.telefonos.count(), 2)
        self.assertEqual(sede.telefonos.first().numero, '77703729')
        self.assertTrue(sede.telefonos.first().es_principal)
        self.assertEqual(sede.telefono, '77703729; 2224455')

    def test_multisite_report_and_ticket_configs(self):
        r1 = ReportHeaderConfig.get_solo(sede=self.sede1)
        r2 = ReportHeaderConfig.get_solo(sede=self.sede2)
        self.assertNotEqual(r1.pk, r2.pk)
        self.assertEqual(r1.centro_medico, self.sede1)
        self.assertEqual(r2.centro_medico, self.sede2)

        t1 = TicketConfig.get_solo(sede=self.sede1)
        t2 = TicketConfig.get_solo(sede=self.sede2)
        self.assertNotEqual(t1.pk, t2.pk)

    def test_citamedica_clean_validates_fn3_sede_and_protect(self):
        from django.core.exceptions import ValidationError
        from django.db.models import ProtectedError

        hoy = timezone.localdate()
        cita_invalida = CitaMedica(
            codigo_cita='FCH-FN3-ERR',
            numero_ficha=1,
            paciente=self.paciente,
            medico=self.medico,
            centro_medico=self.sede2,
            consultorio=self.cons1,
            fecha=hoy,
            hora_inicio=time(9, 0),
            hora_fin=time(9, 30),
        )
        with self.assertRaises(ValidationError):
            cita_invalida.clean()

        cita_valida = CitaMedica.objects.create(
            codigo_cita='FCH-FN3-OK',
            numero_ficha=1,
            paciente=self.paciente,
            medico=self.medico,
            centro_medico=self.sede1,
            consultorio=self.cons1,
            fecha=hoy,
            hora_inicio=time(9, 0),
            hora_fin=time(9, 30),
        )
        with self.assertRaises(ProtectedError):
            self.cons1.delete()
        self.assertTrue(CitaMedica.objects.filter(pk=cita_valida.pk).exists())

    def test_agenda_hub_and_search_exclude_deleted_and_inactive_patients(self):
        from apps.usuarios.models import CustomUser, Persona
        from django.urls import reverse

        Persona.objects.create(
            user=self.paciente,
            nombres='Paciente Activo Uno',
            numero_documento='77700001',
            centro_medico=self.sede1,
        )

        paciente_papelera = CustomUser.objects.create_user(
            email='papelera@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.PACIENTE,
            is_active=False,
            eliminado=True,
        )
        Persona.objects.create(
            user=paciente_papelera,
            nombres='Maria Papelera',
            numero_documento='77700011',
            centro_medico=self.sede1,
        )
        CitaMedica.objects.create(
            codigo_cita='FCH-PAP-01',
            numero_ficha=2,
            paciente=paciente_papelera,
            medico=self.medico,
            centro_medico=self.sede1,
            consultorio=self.cons1,
            fecha=timezone.localdate(),
            hora_inicio=time(10, 0),
            hora_fin=time(10, 30),
        )

        admin_user = CustomUser.objects.create_user(
            email='admin_hub_test@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ADMIN,
            is_active=True,
        )
        self.client.force_login(admin_user)
        resp_hub = self.client.get(reverse('agenda_hub'))
        self.assertEqual(resp_hub.status_code, 200)
        self.assertContains(resp_hub, 'Paciente Activo Uno')
        self.assertNotContains(resp_hub, 'Maria Papelera')

        resp_search = self.client.get(reverse('api_buscar_pacientes'), {'q': 'Maria'})
        self.assertEqual(resp_search.status_code, 200)
        self.assertEqual(resp_search.json()['pacientes'], [])

        resp_select = self.client.get(reverse('agenda_hub'), {'paciente_id': paciente_papelera.id})
        self.assertEqual(resp_select.status_code, 200)
        self.assertIsNone(resp_select.context['paciente_seleccionado'])

    def test_agenda_hub_and_cambiar_sede_isolate_patients_by_sede(self):
        from apps.usuarios.models import CustomUser, Persona
        from django.urls import reverse

        Persona.objects.create(
            user=self.paciente,
            nombres='Carlos Sede Uno',
            numero_documento='88800001',
            centro_medico=self.sede1,
        )
        paciente_sede2 = CustomUser.objects.create_user(
            email='pac_sede2@test.com',
            password='password123',
            role=CustomUser.Roles.PACIENTE,
            is_active=True,
        )
        Persona.objects.create(
            user=paciente_sede2,
            nombres='Lucia Sede Dos',
            numero_documento='88800002',
            centro_medico=self.sede2,
        )

        admin_user = CustomUser.objects.create_user(
            email='admin_sede_iso@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ADMIN,
            is_active=True,
        )
        self.client.force_login(admin_user)

        # Sede 1: solo aparece Carlos Sede Uno
        resp_s1 = self.client.get(reverse('agenda_hub'))
        self.assertEqual(resp_s1.status_code, 200)
        self.assertContains(resp_s1, 'Carlos Sede Uno')
        self.assertNotContains(resp_s1, 'Lucia Sede Dos')
        self.assertEqual(resp_s1.context['total_pacientes_activos'], 1)

        # Seleccionar paciente en Sede 1 y luego cambiar a Sede 2 desde Agenda
        self.client.get(reverse('agenda_hub'), {'paciente_id': self.paciente.id})
        self.assertEqual(self.client.session.get('agenda_paciente_id'), self.paciente.id)

        resp_switch = self.client.get(
            reverse('cambiar_sede', kwargs={'sede_id': self.sede2.id}),
            HTTP_REFERER=f"{reverse('agenda_hub')}?paciente_id={self.paciente.id}",
        )
        self.assertRedirects(resp_switch, reverse('agenda_hub'), fetch_redirect_response=False)
        self.assertIsNone(self.client.session.get('agenda_paciente_id'))

        # Sede 2: solo aparece Lucia Sede Dos y sin paciente seleccionado de Sede 1
        resp_s2 = self.client.get(reverse('agenda_hub'))
        self.assertEqual(resp_s2.status_code, 200)
        self.assertIsNone(resp_s2.context['paciente_seleccionado'])
        self.assertContains(resp_s2, 'Lucia Sede Dos')
        self.assertNotContains(resp_s2, 'Carlos Sede Uno')
        self.assertEqual(resp_s2.context['total_pacientes_activos'], 1)

    def test_sala_espera_tablero_api_y_navegacion(self):
        import json
        from apps.usuarios.models import CustomUser, Persona
        from django.urls import reverse

        hoy = timezone.localdate()
        Persona.objects.create(
            user=self.paciente,
            nombres='Ana',
            apellido_paterno='Torrez',
            numero_documento='99900011',
            centro_medico=self.sede1,
        )
        admin_user = CustomUser.objects.create_user(
            email='admin_sala_test@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ADMIN,
            is_active=True,
        )

        # El paciente no puede ver la Sala de Espera ni sus datos
        self.client.force_login(self.paciente)
        self.assertNotEqual(self.client.get(reverse('sala_espera')).status_code, 200)
        self.assertNotEqual(self.client.get(reverse('api_sala_espera_datos')).status_code, 200)
        self.client.logout()

        # Citas de hoy en sede1 en distintos estados + 1 cita en sede2 (aislada)
        cita_atendida = CitaMedica.objects.create(
            codigo_cita='FCH-SALA-01',
            numero_ficha=1,
            paciente=self.paciente,
            medico=self.medico,
            centro_medico=self.sede1,
            consultorio=self.cons1,
            fecha=hoy,
            hora_inicio=time(8, 0),
            hora_fin=time(8, 20),
            estado=CitaMedica.Estados.ATENDIDA,
        )
        cita_actual = CitaMedica.objects.create(
            codigo_cita='FCH-SALA-02',
            numero_ficha=2,
            paciente=self.paciente,
            medico=self.medico,
            centro_medico=self.sede1,
            consultorio=self.cons1,
            fecha=hoy,
            hora_inicio=time(8, 20),
            hora_fin=time(8, 40),
            estado=CitaMedica.Estados.EN_ATENCION,
        )
        cita_espera = CitaMedica.objects.create(
            codigo_cita='FCH-SALA-03',
            numero_ficha=3,
            paciente=self.paciente,
            medico=self.medico,
            centro_medico=self.sede1,
            consultorio=self.cons1,
            fecha=hoy,
            hora_inicio=time(23, 0),
            hora_fin=time(23, 20),
            estado=CitaMedica.Estados.EN_ESPERA,
        )
        cita_prog = CitaMedica.objects.create(
            codigo_cita='FCH-SALA-04',
            numero_ficha=4,
            paciente=self.paciente,
            medico=self.medico,
            centro_medico=self.sede1,
            consultorio=self.cons1,
            fecha=hoy,
            hora_inicio=time(23, 20),
            hora_fin=time(23, 40),
            estado=CitaMedica.Estados.PROGRAMADA,
        )
        CitaMedica.objects.create(
            codigo_cita='FCH-SALA-S2',
            numero_ficha=9,
            paciente=self.paciente,
            medico=self.medico,
            centro_medico=self.sede2,
            consultorio=self.cons2,
            fecha=hoy,
            hora_inicio=time(23, 0),
            hora_fin=time(23, 20),
            estado=CitaMedica.Estados.EN_ESPERA,
        )

        self.client.force_login(admin_user)

        # 1. El botón de Sala de Espera no debe estar en el hero de Agenda Hub y ?modo=hoy redirige a sala_espera
        resp_hub = self.client.get(reverse('agenda_hub'))
        self.assertEqual(resp_hub.status_code, 200)
        self.assertContains(resp_hub, 'id="menu-agenda"')
        self.assertNotContains(resp_hub, 'Ir a Sala de Espera')
        self.assertNotContains(resp_hub, '?modo=hoy')

        resp_redir = self.client.get(reverse('citas_programadas') + '?modo=hoy')
        self.assertRedirects(resp_redir, reverse('sala_espera'), fetch_redirect_response=False)

        # 2. Vista dedicada de Sala de Espera y API JSON en vivo
        resp_sala = self.client.get(reverse('sala_espera'))
        self.assertEqual(resp_sala.status_code, 200)
        self.assertContains(resp_sala, 'Turno Actual en Pantalla')
        self.assertContains(resp_sala, 'Próximas Fichas (Por Pasar)')
        self.assertContains(resp_sala, 'Fichas que ya Pasaron')

        resp_api = self.client.get(reverse('api_sala_espera_datos'))
        self.assertEqual(resp_api.status_code, 200)
        data = resp_api.json()['data']
        self.assertEqual([c['codigo_cita'] for c in data['en_atencion']], [cita_actual.codigo_cita])
        self.assertEqual([c['codigo_cita'] for c in data['por_pasar']], [cita_espera.codigo_cita, cita_prog.codigo_cita])
        self.assertEqual([c['codigo_cita'] for c in data['ya_pasaron']], [cita_atendida.codigo_cita])

        # 3. Transiciones de estado vía API (EN_ATENCION -> ATENDIDA, PROGRAMADA -> EN_ESPERA -> EN_ATENCION)
        r_fin = self.client.post(
            reverse('api_sala_espera_cambiar_estado', kwargs={'codigo_cita': cita_actual.codigo_cita}),
            json.dumps({'estado': 'ATENDIDA'}),
            content_type='application/json',
        )
        self.assertEqual(r_fin.status_code, 200)
        cita_actual.refresh_from_db()
        self.assertEqual(cita_actual.estado, CitaMedica.Estados.ATENDIDA)

        r_llamar = self.client.post(
            reverse('api_sala_espera_cambiar_estado', kwargs={'codigo_cita': cita_espera.codigo_cita}),
            json.dumps({'estado': 'EN_ATENCION'}),
            content_type='application/json',
        )
        self.assertEqual(r_llamar.status_code, 200)
        cita_espera.refresh_from_db()
        self.assertEqual(cita_espera.estado, CitaMedica.Estados.EN_ATENCION)

        from apps.usuarios.models import NotificacionUsuario
        notif_llamado = NotificacionUsuario.objects.filter(
            user=self.paciente,
            titulo__icontains='¡Es su turno!',
        ).first()
        self.assertIsNotNone(notif_llamado)
        self.assertIn('C101', notif_llamado.mensaje)

        # Paciente no puede cambiar estados
        self.client.force_login(self.paciente)
        r_forbidden = self.client.post(
            reverse('api_sala_espera_cambiar_estado', kwargs={'codigo_cita': cita_prog.codigo_cita}),
            json.dumps({'estado': 'EN_ATENCION'}),
            content_type='application/json',
        )
        self.assertEqual(r_forbidden.status_code, 403)

    def test_programadas_y_reprogramacion_botones_y_estado_vacio(self):
        from apps.usuarios.models import CustomUser, Persona
        from django.urls import reverse

        Persona.objects.create(
            user=self.paciente,
            nombres='Paciente',
            apellido_paterno='Pruebas',
            numero_documento='70011223',
            centro_medico=self.sede1,
        )
        admin_user = CustomUser.objects.create_user(
            email='admin_prog_test@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ADMIN,
            is_active=True,
        )
        self.client.force_login(admin_user)

        # Seleccionar paciente sin citas activas
        self.client.get(reverse('agenda_hub'), {'paciente_id': self.paciente.id})

        for url in (
            reverse('citas_programadas'),
            reverse('citas_programadas') + '?accion=reprogramar',
        ):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200)
            html = res.content.decode('utf-8')
            self.assertEqual(html.count('Emitir Nueva Ficha'), 1)
            self.assertNotIn('Emitir Ficha para este Paciente', html)
            self.assertNotIn('Citas del Paciente', html)
            self.assertNotIn('Reprogramar por Paciente', html)

        # Con 1 cita activa
        CitaMedica.objects.create(
            codigo_cita='FCH-PRG-01',
            numero_ficha=1,
            paciente=self.paciente,
            medico=self.medico,
            centro_medico=self.sede1,
            consultorio=self.cons1,
            fecha=timezone.localdate() + timedelta(days=1),
            hora_inicio=time(9, 0),
            hora_fin=time(9, 20),
            estado=CitaMedica.Estados.PROGRAMADA,
        )

        res_prog = self.client.get(reverse('citas_programadas'))
        self.assertEqual(res_prog.status_code, 200)
        self.assertContains(res_prog, 'Ticket')
        self.assertContains(res_prog, 'Cancelar')
        self.assertNotContains(res_prog, 'Ticket POS')
        self.assertNotContains(res_prog, 'Cambiar fecha u horario de esta ficha')

        res_rep = self.client.get(reverse('citas_programadas') + '?accion=reprogramar')
        self.assertEqual(res_rep.status_code, 200)
        self.assertContains(res_rep, 'Reprogramar')
        self.assertContains(res_rep, 'Cancelar')
        self.assertNotContains(res_rep, 'Ticket POS')
        self.assertNotContains(res_rep, 'Ver o imprimir ticket')

    def test_pisos_2d_mall_y_multipiso_y_permisos_superadmin_vs_admin_sede(self):
        import json
        from django.urls import reverse
        from apps.clinica.models import PisoEstablecimiento
        from apps.clinica.forms import ConsultorioForm
        from apps.usuarios.models import CustomUser, Persona

        superadmin = CustomUser.objects.create_superuser(
            email='superadmin_plan@centroescobar.com',
            password='password123',
        )
        admin_sede2 = CustomUser.objects.create_user(
            email='admin_sede2@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ADMIN,
            is_active=True,
        )
        Persona.objects.create(
            user=admin_sede2,
            nombres='Carlos',
            apellido_paterno='AdminSub',
            numero_documento='88001122',
            centro_medico=self.sede2,
        )
        medico_sede1 = CustomUser.objects.create_user(
            email='med_s1_sep@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.MEDICO,
            is_active=True,
        )
        Persona.objects.create(
            user=medico_sede1,
            nombres='Lucia',
            apellido_paterno='Doctora',
            numero_documento='88001133',
            centro_medico=self.sede1,
        )

        # 1. Superadmin crea sede en un mall (solo Piso 1 habilitado con 2 salas; PB deshabilitada)
        self.client.force_login(superadmin)
        pisos_mall = [
            {'numero_piso': 0, 'habilitado': False, 'cantidad_salas': 0},
            {'numero_piso': 1, 'habilitado': True, 'cantidad_salas': 2},
        ]
        res_mall = self.client.post(reverse('clinica_sedes'), {
            'nombre': 'Clinica Mall Central',
            'direccion': 'Av. Principal [Detalles: Piso 1 Local 12]',
            'telefono': '70012345',
            'email': 'mall@centroescobar.com',
            'fecha_creacion': '2001-05-15',
            'latitud': '-16.512300',
            'longitud': '-68.145600',
            'numero_pisos': '1',
            'total_salas': '2',
            'activo': 'on',
            'pisos_config_json': json.dumps(pisos_mall),
        })
        self.assertEqual(res_mall.status_code, 302)
        sede_mall = CentroMedico.objects.get(nombre='Clinica Mall Central')
        self.assertEqual(sede_mall.numero_pisos, 1)
        self.assertEqual(sede_mall.total_salas, 2)
        self.assertEqual(str(sede_mall.fecha_creacion), '2001-05-15')
        self.assertFalse(PisoEstablecimiento.objects.get(centro_medico=sede_mall, numero_piso=0).habilitado)
        self.assertEqual(PisoEstablecimiento.objects.get(centro_medico=sede_mall, numero_piso=1).cantidad_salas, 2)

        # Verificar que al abrir ?edit=<pk> se recargan todos los datos guardados
        res_edit_reload = self.client.get(reverse('clinica_sedes') + f'?edit={sede_mall.pk}')
        self.assertEqual(res_edit_reload.status_code, 200)
        self.assertContains(res_edit_reload, '2001-05-15')
        self.assertContains(res_edit_reload, '70012345')
        self.assertContains(res_edit_reload, '-16.512300')
        self.assertContains(res_edit_reload, '-68.145600')
        self.assertContains(res_edit_reload, 'Clinica Mall Central')

        # ConsultorioForm en sede_mall: solo ofrece Piso 1 y bloquea PB o exceder cupo de 2 salas
        tipo_mall = TipoConsultorio.objects.create(centro_medico=sede_mall, nombre='Consulta')
        form_pb = ConsultorioForm(data={'nombre': 'Sala PB', 'piso': 0, 'tipo': tipo_mall.pk, 'activo': True}, centro_medico=sede_mall)
        self.assertFalse(form_pb.is_valid())

        for i in (1, 2):
            f_ok = ConsultorioForm(data={'nombre': f'Sala 10{i}', 'piso': 1, 'tipo': tipo_mall.pk, 'activo': True}, centro_medico=sede_mall)
            self.assertTrue(f_ok.is_valid(), f_ok.errors)
            c = f_ok.save(commit=False)
            c.centro_medico = sede_mall
            c.save()

        form_exceso = ConsultorioForm(data={'nombre': 'Sala 103', 'piso': 1, 'tipo': tipo_mall.pk, 'activo': True}, centro_medico=sede_mall)
        self.assertFalse(form_exceso.is_valid())

        # 2. Separación Personal de Salud vs Administradores en gestion_usuarios
        self.client.get(reverse('cambiar_sede', kwargs={'sede_id': self.sede1.pk}))
        res_salud = self.client.get(reverse('gestion_usuarios') + '?categoria=salud&sede=todas')
        self.assertContains(res_salud, 'Lucia')
        self.assertNotContains(res_salud, 'Carlos')

        res_admins = self.client.get(reverse('gestion_usuarios') + '?categoria=admins&sede=todas')
        self.assertContains(res_admins, 'Carlos')
        self.assertNotContains(res_admins, 'Lucia')

        # 3. Admin de sede secundaria NO puede cambiar de sede ni tocar la Sede Principal
        self.client.force_login(admin_sede2)
        res_switch = self.client.get(reverse('cambiar_sede', kwargs={'sede_id': self.sede1.pk}))
        self.assertRedirects(res_switch, reverse('dashboard'), fetch_redirect_response=False)

        res_edit_p = self.client.get(reverse('clinica_sedes') + f'?edit={self.sede1.pk}')
        self.assertRedirects(res_edit_p, reverse('clinica_sedes'), fetch_redirect_response=False)

        res_toggle_p = self.client.post(reverse('clinica_sede_toggle_activo', kwargs={'pk': self.sede1.pk}))
        self.assertRedirects(res_toggle_p, reverse('clinica_sedes'), fetch_redirect_response=False)
        self.sede1.refresh_from_db()
        self.assertTrue(self.sede1.activo)


class ConsultorioPosicionYMovimientoTests(TestCase):
    """Pruebas para posiciones espaciales fijas por piso y movimiento Drag & Drop."""

    def setUp(self):
        from django.contrib.auth import get_user_model
        from apps.clinica.models import PisoEstablecimiento
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            email='admin_plano@test.com',
            password='password123',
        )
        self.sede = CentroMedico.objects.create(
            nombre='Sede Plano 2D',
            direccion='Av. 6 de Marzo',
            numero_pisos=2,
            total_salas=3,
            es_principal=True,
            activo=True,
        )
        self.piso_pb = PisoEstablecimiento.objects.create(
            centro_medico=self.sede,
            numero_piso=0,
            nombre='Planta Baja',
            habilitado=True,
            cantidad_salas=2,
        )
        self.piso_1 = PisoEstablecimiento.objects.create(
            centro_medico=self.sede,
            numero_piso=1,
            nombre='Piso 1',
            habilitado=True,
            cantidad_salas=1,
        )
        self.client.force_login(self.admin)

    def test_elegir_espacio_exacto_mantiene_espacio_uno_vacio(self):
        res = self.client.post(reverse('clinica_consultorios'), {
            'nombre': 'Consultorio 02',
            'piso': 0,
            'posicion': 2,
            'uso_sala': Consultorio.Usos.CONSULTA,
            'equipamiento': 'Camilla',
            'activo': 'on',
        })
        self.assertRedirects(res, reverse('clinica_consultorios'))

        sala = Consultorio.objects.get(nombre='Consultorio 02')
        self.assertEqual(sala.posicion, 2)

        res_get = self.client.get(reverse('clinica_consultorios'))
        niveles = {n['piso']: n for n in res_get.context['edificio_niveles']}
        slots_pb = niveles[0]['slots']
        self.assertEqual(slots_pb[0]['tipo_slot'], 'vacio')
        self.assertEqual(slots_pb[0]['posicion'], 1)
        self.assertEqual(slots_pb[1]['tipo_slot'], 'sala')
        self.assertEqual(slots_pb[1]['sala'].pk, sala.pk)

    def test_mover_y_ampliar_piso_lleno_e_intercambiar(self):
        s_pb = Consultorio.objects.create(
            centro_medico=self.sede,
            nombre='Sala PB',
            piso=0,
            posicion=1,
            uso_sala=Consultorio.Usos.CONSULTA,
        )
        s_p1 = Consultorio.objects.create(
            centro_medico=self.sede,
            nombre='Sala P1',
            piso=1,
            posicion=1,
            uso_sala=Consultorio.Usos.TRIAJE,
        )

        url_mover = reverse('clinica_consultorio_mover', kwargs={'pk': s_pb.pk})
        # Intentar mover s_pb a Piso 1 (capacidad 1/1 llena) sin ampliar -> PISO_LLENO
        res_lleno = self.client.post(
            url_mover,
            data='{"target_piso": 1}',
            content_type='application/json',
        )
        data_lleno = res_lleno.json()
        self.assertFalse(data_lleno['ok'])
        self.assertEqual(data_lleno['data']['code'], 'PISO_LLENO')

        # Confirmar ampliación (+1 espacio) y mover a Piso 1
        res_ampliar = self.client.post(
            url_mover,
            data='{"target_piso": 1, "ampliar_piso": true}',
            content_type='application/json',
        )
        data_ampliar = res_ampliar.json()
        self.assertTrue(data_ampliar['ok'])
        self.assertTrue(data_ampliar['data']['ampliado'])

        s_pb.refresh_from_db()
        self.piso_1.refresh_from_db()
        self.sede.refresh_from_db()
        self.assertEqual(s_pb.piso, 1)
        self.assertEqual(s_pb.posicion, 2)
        self.assertEqual(self.piso_1.cantidad_salas, 2)
        self.assertEqual(self.sede.total_salas, 4)

        # Intercambiar s_pb (P1 pos 2) con s_p1 (P1 pos 1)
        res_swap = self.client.post(
            url_mover,
            data=f'{{"swap_consultorio_id": {s_p1.pk}}}',
            content_type='application/json',
        )
        self.assertTrue(res_swap.json()['ok'])
        s_pb.refresh_from_db()
        s_p1.refresh_from_db()
        self.assertEqual(s_pb.posicion, 1)
        self.assertEqual(s_p1.posicion, 2)


class SalaEsperaWebSocketTests(TestCase):
    """Pruebas del consumer WebSocket y emisión en tiempo real de Sala de Espera."""

    def setUp(self):
        from apps.usuarios.models import CustomUser
        self.medico = CustomUser.objects.create_user(
            email='ws_medico@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.MEDICO,
            is_active=True,
        )
        self.paciente = CustomUser.objects.create_user(
            email='ws_paciente@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.PACIENTE,
            is_active=True,
        )

    def test_websocket_sala_espera_permisos_y_broadcast(self):
        from asgiref.sync import async_to_sync
        from channels.routing import URLRouter
        from channels.testing import WebsocketCommunicator
        from django.contrib.auth.models import AnonymousUser
        from apps.clinica.routing import websocket_urlpatterns
        from apps.clinica.realtime import _enviar_a_grupos_sala

        router = URLRouter(websocket_urlpatterns)

        async def _run():
            # 1. Usuario anónimo rechazado
            comm_anon = WebsocketCommunicator(router, '/ws/clinica/sala-espera/1/')
            comm_anon.scope['user'] = AnonymousUser()
            connected, code = await comm_anon.connect()
            self.assertFalse(connected)
            self.assertEqual(code, 4401)

            # 2. Paciente rechazado
            comm_pac = WebsocketCommunicator(router, '/ws/clinica/sala-espera/1/')
            comm_pac.scope['user'] = self.paciente
            connected, code = await comm_pac.connect()
            self.assertFalse(connected)
            self.assertEqual(code, 4403)

            # 3. Médico conectado correctamente
            comm_med = WebsocketCommunicator(router, '/ws/clinica/sala-espera/1/')
            comm_med.scope['user'] = self.medico
            connected, _ = await comm_med.connect()
            self.assertTrue(connected)

            hello = await comm_med.receive_json_from()
            self.assertEqual(hello['type'], 'ws_connected')
            self.assertEqual(hello['group'], 'sala_espera_sede_1')

            # 4. Keepalive ping -> pong
            await comm_med.send_json_to({'type': 'ping'})
            pong = await comm_med.receive_json_from()
            self.assertEqual(pong['type'], 'pong')

            # 5. Emisión en tiempo real hacia la sede 1
            from channels.layers import get_channel_layer
            channel_layer = get_channel_layer()
            await channel_layer.group_send(
                'sala_espera_sede_1',
                {
                    'type': 'sala_espera_update',
                    'evento': 'estado_actualizado',
                    'codigo_cita': 'FCH-20261209-0101-TEST',
                    'numero_ficha': 1,
                    'nuevo_estado': 'EN_ATENCION',
                    'sede_id': 1,
                    'timestamp': '2026-12-09T18:50:00-04:00',
                },
            )
            msg = await comm_med.receive_json_from()
            self.assertEqual(msg['type'], 'sala_espera_update')
            self.assertEqual(msg['codigo_cita'], 'FCH-20261209-0101-TEST')
            self.assertEqual(msg['nuevo_estado'], 'EN_ATENCION')

            await comm_med.disconnect()

        async_to_sync(_run)()


class AuditoriaUiYFlujosRegressionTests(TestCase):
    """Pruebas de regresión para coherencia de flujos entre roles, servicios y formato médico."""

    def setUp(self):
        from apps.usuarios.models import CustomUser, Persona
        self.sede = CentroMedico.objects.create(
            nombre='Sede Auditoría',
            direccion='Av. 6 de Marzo',
            es_principal=True,
            activo=True,
        )
        self.consultorio = Consultorio.objects.create(
            nombre='Consultorio 101',
            piso=1,
            centro_medico=self.sede,
            uso_sala=Consultorio.Usos.CONSULTA,
            activo=True,
        )
        self.medico = CustomUser.objects.create_user(
            email='reg_medico@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.MEDICO,
            is_active=True,
        )
        Persona.objects.create(
            user=self.medico,
            nombres='Dr. Carlos',
            apellido_paterno='Quispe',
            numero_documento='88001122',
            centro_medico=self.sede,
        )
        self.enfermeria = CustomUser.objects.create_user(
            email='reg_enf@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ENFERMERIA,
            is_active=True,
        )
        self.paciente = CustomUser.objects.create_user(
            email='reg_pac@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.PACIENTE,
            is_active=True,
        )
        Persona.objects.create(
            user=self.paciente,
            nombres='Ana',
            apellido_paterno='Flores',
            numero_documento='88001123',
            centro_medico=self.sede,
        )

    def test_formatear_nombre_doctor_sin_duplicar_prefijo(self):
        from apps.clinica.helpers import formatear_nombre_doctor
        self.assertEqual(formatear_nombre_doctor('Médico Demo'), 'Dr. Médico Demo')
        self.assertEqual(formatear_nombre_doctor('Dr. Carlos Quispe'), 'Dr. Carlos Quispe')
        self.assertEqual(formatear_nombre_doctor('Dra. Elena Ríos'), 'Dra. Elena Ríos')

    def test_agenda_hub_redirige_medico_y_enfermeria_a_sala_espera(self):
        from django.urls import reverse
        for usr in (self.medico, self.enfermeria):
            self.client.force_login(usr)
            resp = self.client.get(reverse('agenda_hub'))
            self.assertRedirects(resp, reverse('sala_espera'), fetch_redirect_response=False)

    def test_consulta_general_muestra_dias_reales_si_medico_tiene_agenda_personalizada(self):
        from datetime import time
        from django.urls import reverse
        from apps.clinica.models import MedicoEspecialidad
        esp_gen = Especialidad.objects.create(
            nombre='Consulta General',
            slug='consulta-general',
            codigo='GEN',
            activo=True,
            centro_medico=self.sede,
        )
        MedicoEspecialidad.objects.create(medico=self.medico, especialidad=esp_gen, activo=True)
        HorarioMedico.objects.create(
            medico=self.medico,
            consultorio=self.consultorio,
            especialidad=None,
            tipo_atencion='Turno Mañana',
            dia_semana=0,
            hora_inicio=time(8, 0),
            hora_fin=time(12, 0),
            duracion_consulta=20,
            activo=True,
        )
        self.client.force_login(self.paciente)
        resp = self.client.get(reverse('agenda_servicios'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertNotIn('Sin atención en esta sede', html)
        self.assertIn('Solicitar Cita', html)

















