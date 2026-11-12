from datetime import time, date, timedelta
from django.test import TestCase
from django.db import IntegrityError
from .models import CentroMedico, Consultorio, TipoConsultorio, HorarioMedico, HorarioNoDisponible
from .forms import HorarioMedicoForm, HorarioNoDisponibleForm, ConsultorioForm, CentroMedicoForm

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
            direccion='Calle 15 Calacoto',
            telefono='2777777'
        )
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
            telefono='2222222',
            email='principal@medico.com',
            numero_pisos=3,
            total_salas=15,
            es_principal=True
        )
        self.centro_secundario = CentroMedico.objects.create(
            nombre='Sede Sur',
            direccion='Calle 15 Calacoto',
            telefono='2777777',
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

        # Eliminar el turno creado
        url_eliminar = reverse('horario_eliminar', args=[horario_creado.id])
        res_del = self.client.post(url_eliminar, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(res_del.status_code, 200)
        self.assertFalse(HorarioMedico.objects.filter(id=horario_creado.id).exists())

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
            telefono='2244668',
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
            telefono='2223334',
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
            telefono='2345678',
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










