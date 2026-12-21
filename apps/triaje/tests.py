import json
from datetime import date, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import LogAuditoria
from apps.clinica.models import CentroMedico, CitaMedica, Consultorio
from apps.respaldos.services import generar_backup, restaurar_backup
from apps.usuarios.models import CustomUser, Persona

from .fuzzy_engine import motor_mamdani
from .models import RegistroTriaje


class MotorDifusoMamdaniTests(TestCase):
    """Verifica la calibración de El Alto, anti-dilución, alerta diastólica y filtro etario."""

    def test_casos_referencia_cs01_a_cs12(self):
        casos = [
            # (id, pas, pad, fc, fr, temp, spo2, edad, esperado_nivel, esperado_pad)
            ('CS-01', 118, 76, 72, 16, 36.6, 91, 34, 'NORMAL', False),
            ('CS-02', 120, 78, 74, 16, 36.7, 90, 40, 'NORMAL', False),
            ('CS-03', 122, 78, 84, 18, 36.9, 88, 55, 'PREFERENTE', False),
            ('CS-04', 120, 78, 76, 16, 36.7, 87, 45, 'URGENTE', False),
            ('CS-05', 120, 78, 76, 16, 36.7, 81, 48, 'URGENTE', False),
            ('CS-06', 115, 75, 88, 18, 39.2, 92, 29, 'URGENTE', False),
            ('CS-07', 110, 70, 68, 14, 35.1, 91, 67, 'URGENTE', False),
            ('CS-08', 172, 98, 92, 18, 36.8, 92, 61, 'URGENTE', True),
            ('CS-09', 80, 52, 95, 19, 36.5, 91, 38, 'URGENTE', True),
            ('CS-10', 132, 96, 78, 16, 36.6, 93, 50, 'PREFERENTE', True),
            ('CS-11', 104, 54, 74, 15, 36.5, 92, 25, 'PREFERENTE', True),
        ]
        for cid, pas, pad, fc, fr, temp, spo2, edad, esperado_nivel, esperado_pad in casos:
            res = motor_mamdani.evaluar(pas, pad, fc, fr, temp, spo2, edad=edad)
            with self.subTest(caso=cid):
                self.assertFalse(res['es_menor_edad'])
                self.assertEqual(res['nivel_prioridad'], esperado_nivel)
                self.assertEqual(res['alerta_diastolica'], esperado_pad)
                self.assertIsNotNone(res['puntaje_difuso'])
                if cid == 'CS-05':
                    # Sin dilución del centroide ante hipoxemia aislada severa
                    self.assertGreater(res['puntaje_difuso'], 80.0)

    def test_cs12_paciente_pediatrico_requiere_manual(self):
        res = motor_mamdani.evaluar(100, 65, 90, 20, 38.4, 92, edad=12)
        self.assertTrue(res['es_menor_edad'])
        self.assertTrue(res['prioridad_manual'])
        self.assertTrue(res['requiere_seleccion_manual'])
        self.assertIsNone(res['puntaje_difuso'])
        self.assertIsNone(res['nivel_prioridad'])


class TriajeFlujoYApiTests(TestCase):
    """Pruebas integrales del circuito EN_ESPERA_TRIAJE, RBAC, auditoría, sala priorizada y respaldos."""

    def setUp(self):
        self.sede = CentroMedico.objects.create(nombre='Sede Central Triaje', es_principal=True)
        self.consultorio = Consultorio.objects.create(centro_medico=self.sede, nombre='C101', piso=1)

        self.admin = CustomUser.objects.create_user(email='admin_tr@test.com', password='Password123!', role=CustomUser.Roles.ADMIN)
        self.recep = CustomUser.objects.create_user(email='recep_tr@test.com', password='Password123!', role=CustomUser.Roles.RECEPCIONISTA)
        self.enfermera = CustomUser.objects.create_user(email='enf_tr@test.com', password='Password123!', role=CustomUser.Roles.ENFERMERIA)
        self.medico = CustomUser.objects.create_user(email='med_tr@test.com', password='Password123!', role=CustomUser.Roles.MEDICO)
        self.paciente_adulto = CustomUser.objects.create_user(email='pac_adulto@test.com', password='Password123!', role=CustomUser.Roles.PACIENTE)
        self.paciente_adulto_2 = CustomUser.objects.create_user(email='pac_adulto2@test.com', password='Password123!', role=CustomUser.Roles.PACIENTE)
        self.paciente_menor = CustomUser.objects.create_user(email='pac_menor@test.com', password='Password123!', role=CustomUser.Roles.PACIENTE)

        hoy = timezone.localdate()
        Persona.objects.create(user=self.admin, nombres='Admin', apellido_paterno='Test', numero_documento='1001', centro_medico=self.sede)
        Persona.objects.create(user=self.recep, nombres='Recep', apellido_paterno='Test', numero_documento='1002', centro_medico=self.sede)
        Persona.objects.create(user=self.enfermera, nombres='Enfermera', apellido_paterno='Test', numero_documento='1003', centro_medico=self.sede)
        Persona.objects.create(user=self.medico, nombres='Medico', apellido_paterno='Test', numero_documento='1004', centro_medico=self.sede)
        Persona.objects.create(
            user=self.paciente_adulto, nombres='Adulto', apellido_paterno='Uno',
            numero_documento='2001', centro_medico=self.sede,
            fecha_nacimiento=hoy - timedelta(days=365 * 35),
        )
        Persona.objects.create(
            user=self.paciente_adulto_2, nombres='Adulto', apellido_paterno='Dos',
            numero_documento='2002', centro_medico=self.sede,
            fecha_nacimiento=hoy - timedelta(days=365 * 42),
        )
        Persona.objects.create(
            user=self.paciente_menor, nombres='Menor', apellido_paterno='Uno',
            numero_documento='2003', centro_medico=self.sede,
            fecha_nacimiento=hoy - timedelta(days=365 * 10),
        )

        self.hoy = hoy

    def _crear_cita(self, codigo, ficha, paciente, estado=CitaMedica.Estados.PROGRAMADA, hora=(23, 0)):
        return CitaMedica.objects.create(
            codigo_cita=codigo,
            numero_ficha=ficha,
            paciente=paciente,
            medico=self.medico,
            centro_medico=self.sede,
            consultorio=self.consultorio,
            fecha=self.hoy,
            hora_inicio=time(hora[0], hora[1]),
            hora_fin=time(hora[0], min(hora[1] + 20, 59)),
            estado=estado,
            qr_codigo_seguro='tok_' + codigo,
        )

    def test_flujo_completo_admision_triaje_y_sala_priorizada(self):
        c_normal = self._crear_cita('FCH-TR-NORM', 1, self.paciente_adulto, hora=(22, 0))
        c_pref = self._crear_cita('FCH-TR-PREF', 2, self.paciente_adulto_2, hora=(22, 20))
        c_urg = self._crear_cita('FCH-TR-URG', 3, self.paciente_adulto, hora=(22, 40))

        # 1. Recepción confirma llegada -> EN_ESPERA_TRIAJE por defecto
        self.client.force_login(self.recep)
        r_lleg = self.client.post(reverse('api_cita_confirmar_llegada', kwargs={'codigo_cita': c_normal.codigo_cita}))
        self.assertEqual(r_lleg.status_code, 200)
        self.assertEqual(r_lleg.json()['nuevo_estado'], CitaMedica.Estados.EN_ESPERA_TRIAJE)
        c_normal.refresh_from_db()
        self.assertEqual(c_normal.estado, CitaMedica.Estados.EN_ESPERA_TRIAJE)

        # Confirmar las otras dos citas para triaje
        for c in (c_pref, c_urg):
            c.estado = CitaMedica.Estados.EN_ESPERA_TRIAJE
            c.fecha_confirmacion_llegada = timezone.now()
            c.save(update_fields=['estado', 'fecha_confirmacion_llegada'])

        # 2. Enfermería registra triaje en orden NORMAL -> PREFERENTE -> URGENTE
        self.client.force_login(self.enfermera)
        r_view = self.client.get(reverse('estacion_triaje'))
        self.assertEqual(r_view.status_code, 200)
        self.assertContains(r_view, 'Estación de Triaje en Enfermería')

        r_norm = self.client.post(
            reverse('api_registrar_triaje', kwargs={'codigo_cita': c_normal.codigo_cita}),
            json.dumps({
                'presion_sistolica': 118, 'presion_diastolica': 76,
                'frecuencia_cardiaca': 72, 'frecuencia_respiratoria': 16,
                'temperatura': 36.6, 'saturacion_oxigeno': 91,
                'peso_kg': 70, 'talla_cm': 170,
            }),
            content_type='application/json',
        )
        self.assertEqual(r_norm.status_code, 200)
        c_normal.refresh_from_db()
        self.assertEqual(c_normal.estado, CitaMedica.Estados.EN_ESPERA)

        r_pref = self.client.post(
            reverse('api_registrar_triaje', kwargs={'codigo_cita': c_pref.codigo_cita}),
            json.dumps({
                'presion_sistolica': 122, 'presion_diastolica': 78,
                'frecuencia_cardiaca': 84, 'frecuencia_respiratoria': 18,
                'temperatura': 36.9, 'saturacion_oxigeno': 88,
            }),
            content_type='application/json',
        )
        self.assertEqual(r_pref.status_code, 200)

        r_urg = self.client.post(
            reverse('api_registrar_triaje', kwargs={'codigo_cita': c_urg.codigo_cita}),
            json.dumps({
                'presion_sistolica': 120, 'presion_diastolica': 78,
                'frecuencia_cardiaca': 76, 'frecuencia_respiratoria': 16,
                'temperatura': 36.7, 'saturacion_oxigeno': 81,
            }),
            content_type='application/json',
        )
        self.assertEqual(r_urg.status_code, 200)

        # 3. Verificar orden priorizado en Sala de Espera: URGENTE -> PREFERENTE -> NORMAL
        self.client.force_login(self.medico)
        r_sala = self.client.get(reverse('api_sala_espera_datos'))
        self.assertEqual(r_sala.status_code, 200)
        por_pasar = [c['codigo_cita'] for c in r_sala.json()['data']['por_pasar']]
        self.assertEqual(por_pasar, [c_urg.codigo_cita, c_pref.codigo_cita, c_normal.codigo_cita])

        # Auditoría registrada
        self.assertTrue(LogAuditoria.objects.filter(modulo='Triaje en Enfermería').exists())

    def test_validacion_rangos_y_override_manual_y_menor(self):
        c_adulto = self._crear_cita('FCH-TR-OVR', 10, self.paciente_adulto, estado=CitaMedica.Estados.EN_ESPERA_TRIAJE)
        c_menor = self._crear_cita('FCH-TR-MEN', 11, self.paciente_menor, estado=CitaMedica.Estados.EN_ESPERA_TRIAJE)

        self.client.force_login(self.enfermera)

        # PAS <= PAD rechazado con 400
        r_bad = self.client.post(
            reverse('api_registrar_triaje', kwargs={'codigo_cita': c_adulto.codigo_cita}),
            json.dumps({
                'presion_sistolica': 80, 'presion_diastolica': 90,
                'frecuencia_cardiaca': 75, 'frecuencia_respiratoria': 16,
                'temperatura': 36.6, 'saturacion_oxigeno': 92,
            }),
            content_type='application/json',
        )
        self.assertEqual(r_bad.status_code, 400)

        # Override manual sin justificación rechazado con 400
        r_sin_motivo = self.client.post(
            reverse('api_registrar_triaje', kwargs={'codigo_cita': c_adulto.codigo_cita}),
            json.dumps({
                'presion_sistolica': 118, 'presion_diastolica': 76,
                'frecuencia_cardiaca': 72, 'frecuencia_respiratoria': 16,
                'temperatura': 36.6, 'saturacion_oxigeno': 92,
                'usar_prioridad_manual': True,
                'nivel_prioridad_manual': 'URGENTE',
                'motivo_ajuste_manual': '',
            }),
            content_type='application/json',
        )
        self.assertEqual(r_sin_motivo.status_code, 400)

        # Override manual con justificación conserva puntaje_difuso y nivel_sugerido_motor
        r_ovr = self.client.post(
            reverse('api_registrar_triaje', kwargs={'codigo_cita': c_adulto.codigo_cita}),
            json.dumps({
                'presion_sistolica': 118, 'presion_diastolica': 76,
                'frecuencia_cardiaca': 72, 'frecuencia_respiratoria': 16,
                'temperatura': 36.6, 'saturacion_oxigeno': 92,
                'usar_prioridad_manual': True,
                'nivel_prioridad_manual': 'URGENTE',
                'motivo_ajuste_manual': 'Dolor torácico agudo referido por el paciente.',
            }),
            content_type='application/json',
        )
        self.assertEqual(r_ovr.status_code, 200)
        tr_adulto = RegistroTriaje.objects.get(cita=c_adulto)
        self.assertTrue(tr_adulto.prioridad_manual)
        self.assertEqual(tr_adulto.nivel_sugerido_motor, 'NORMAL')
        self.assertEqual(tr_adulto.nivel_prioridad, 'URGENTE')
        self.assertIsNotNone(tr_adulto.puntaje_difuso)

        # Menor de 18 sin prioridad manual -> 400
        r_men_bad = self.client.post(
            reverse('api_registrar_triaje', kwargs={'codigo_cita': c_menor.codigo_cita}),
            json.dumps({
                'presion_sistolica': 100, 'presion_diastolica': 65,
                'frecuencia_cardiaca': 90, 'frecuencia_respiratoria': 20,
                'temperatura': 38.4, 'saturacion_oxigeno': 92,
            }),
            content_type='application/json',
        )
        self.assertEqual(r_men_bad.status_code, 400)

        # Menor de 18 con prioridad manual -> OK y puntaje_difuso=None
        r_men_ok = self.client.post(
            reverse('api_registrar_triaje', kwargs={'codigo_cita': c_menor.codigo_cita}),
            json.dumps({
                'presion_sistolica': 100, 'presion_diastolica': 65,
                'frecuencia_cardiaca': 90, 'frecuencia_respiratoria': 20,
                'temperatura': 38.4, 'saturacion_oxigeno': 92,
                'nivel_prioridad_manual': 'PREFERENTE',
            }),
            content_type='application/json',
        )
        self.assertEqual(r_men_ok.status_code, 200)
        tr_menor = RegistroTriaje.objects.get(cita=c_menor)
        self.assertTrue(tr_menor.es_menor_edad)
        self.assertTrue(tr_menor.prioridad_manual)
        self.assertIsNone(tr_menor.puntaje_difuso)
        self.assertEqual(tr_menor.nivel_prioridad, 'PREFERENTE')

    def test_pase_directo_excepcional_y_rbac(self):
        c_dir = self._crear_cita('FCH-TR-DIR', 20, self.paciente_adulto, estado=CitaMedica.Estados.PROGRAMADA)

        # Pase directo excepcional en check-in API -> EN_ESPERA + auditoría
        self.client.force_login(self.recep)
        r_dir = self.client.post(
            reverse('api_cita_confirmar_llegada', kwargs={'codigo_cita': c_dir.codigo_cita}),
            json.dumps({'pase_directo': True}),
            content_type='application/json',
        )
        self.assertEqual(r_dir.status_code, 200)
        self.assertEqual(r_dir.json()['nuevo_estado'], CitaMedica.Estados.EN_ESPERA)
        c_dir.refresh_from_db()
        self.assertEqual(c_dir.estado, CitaMedica.Estados.EN_ESPERA)
        log = LogAuditoria.objects.filter(descripcion__icontains='Pase directo excepcional').first()
        self.assertIsNotNone(log)
        self.assertTrue(log.metadatos.get('pase_directo'))

        # RBAC: RECEPCIONISTA, MEDICO y PACIENTE no pueden acceder a estación de triaje ni registrar
        for usuario in (self.recep, self.medico, self.paciente_adulto):
            self.client.force_login(usuario)
            r_page = self.client.get(reverse('estacion_triaje'))
            self.assertEqual(r_page.status_code, 302)
            r_api = self.client.post(
                reverse('api_registrar_triaje', kwargs={'codigo_cita': c_dir.codigo_cita}),
                json.dumps({
                    'presion_sistolica': 120, 'presion_diastolica': 80,
                    'frecuencia_cardiaca': 75, 'frecuencia_respiratoria': 16,
                    'temperatura': 36.6, 'saturacion_oxigeno': 92,
                }),
                content_type='application/json',
                HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            )
            self.assertEqual(r_api.status_code, 403)

    def test_respaldo_full_incluye_registro_triaje(self):
        cita = self._crear_cita('FCH-TR-BKP', 30, self.paciente_adulto, estado=CitaMedica.Estados.EN_ESPERA)
        RegistroTriaje.objects.create(
            cita=cita,
            enfermero=self.enfermera,
            presion_sistolica=120,
            presion_diastolica=78,
            frecuencia_cardiaca=74,
            frecuencia_respiratoria=16,
            temperatura=Decimal('36.6'),
            saturacion_oxigeno=92,
            puntaje_difuso=Decimal('14.09'),
            nivel_sugerido_motor=RegistroTriaje.NivelesPrioridad.NORMAL,
            nivel_prioridad=RegistroTriaje.NivelesPrioridad.NORMAL,
        )

        backup = generar_backup(alcance='FULL', user=self.admin)
        with backup.archivo.open('rb') as fh:
            contenido = fh.read()

        # Simular restauración completa sobre BD con RegistroTriaje existente (sin ProtectedError)
        from django.core.files.uploadedfile import SimpleUploadedFile
        archivo_restore = SimpleUploadedFile('restore.json', contenido, content_type='application/json')
        total = restaurar_backup(archivo_restore, user=self.admin)
        self.assertGreater(total, 0)
        self.assertEqual(RegistroTriaje.objects.count(), 1)
