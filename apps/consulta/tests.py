import base64
import io
import json
from datetime import time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image as PILImage

from apps.auditoria.models import LogAuditoria
from apps.clinica.models import CentroMedico, CitaMedica, Consultorio
from apps.respaldos.services import generar_backup, restaurar_backup
from apps.triaje.models import RegistroTriaje
from apps.usuarios.models import CustomUser, NotificacionUsuario, Persona

from .models import ConsultaMedica, DetalleReceta, RecetaDigital
from .pdf_service import generar_receta_pdf


def _generar_imagen_data_uri(fmt='PNG'):
    buf = io.BytesIO()
    img = PILImage.new('RGB', (160, 60), color=(255, 255, 255))
    for x in range(10, 150):
        img.putpixel((x, 30), (15, 118, 110))
    img.save(buf, format=fmt)
    b64 = base64.b64encode(buf.getvalue()).decode('ascii')
    return f"data:image/{fmt.lower()};base64,{b64}"


class ConsultaExternaTests(TestCase):
    """Pruebas integrales de Sprint 7: consulta priorizada, receta PDF, RBAC, historial y respaldos."""

    def setUp(self):
        self.sede = CentroMedico.objects.create(nombre='Sede Central Consulta', es_principal=True)
        self.consultorio = Consultorio.objects.create(centro_medico=self.sede, nombre='C201', piso=2)

        self.admin = CustomUser.objects.create_user(email='admin_co@test.com', password='Password123!', role=CustomUser.Roles.ADMIN)
        self.recep = CustomUser.objects.create_user(email='recep_co@test.com', password='Password123!', role=CustomUser.Roles.RECEPCIONISTA)
        self.enfermera = CustomUser.objects.create_user(email='enf_co@test.com', password='Password123!', role=CustomUser.Roles.ENFERMERIA)
        self.medico_a = CustomUser.objects.create_user(email='med_a@test.com', password='Password123!', role=CustomUser.Roles.MEDICO)
        self.medico_b = CustomUser.objects.create_user(email='med_b@test.com', password='Password123!', role=CustomUser.Roles.MEDICO)
        self.paciente = CustomUser.objects.create_user(email='pac_co@test.com', password='Password123!', role=CustomUser.Roles.PACIENTE)
        self.otro_paciente = CustomUser.objects.create_user(email='pac_otro@test.com', password='Password123!', role=CustomUser.Roles.PACIENTE)

        hoy = timezone.localdate()
        self.hoy = hoy
        Persona.objects.create(user=self.admin, nombres='Admin', apellido_paterno='Co', numero_documento='3001', centro_medico=self.sede)
        Persona.objects.create(user=self.recep, nombres='Recep', apellido_paterno='Co', numero_documento='3002', centro_medico=self.sede)
        Persona.objects.create(user=self.enfermera, nombres='Enf', apellido_paterno='Co', numero_documento='3003', centro_medico=self.sede)
        self.persona_med_a = Persona.objects.create(
            user=self.medico_a, nombres='Carlos', apellido_paterno='Mendoza',
            numero_documento='3004', centro_medico=self.sede,
        )
        Persona.objects.create(user=self.medico_b, nombres='Lucía', apellido_paterno='Rojas', numero_documento='3005', centro_medico=self.sede)
        Persona.objects.create(
            user=self.paciente, nombres='Ana', apellido_paterno='Paredes',
            numero_documento='4001', centro_medico=self.sede,
            fecha_nacimiento=hoy - timedelta(days=365 * 30),
        )
        Persona.objects.create(
            user=self.otro_paciente, nombres='Luis', apellido_paterno='Vargas',
            numero_documento='4002', centro_medico=self.sede,
            fecha_nacimiento=hoy - timedelta(days=365 * 40),
        )

    def _crear_cita(self, codigo, ficha, medico=None, paciente=None, estado=CitaMedica.Estados.EN_ESPERA, hora=(22, 0)):
        return CitaMedica.objects.create(
            codigo_cita=codigo,
            numero_ficha=ficha,
            paciente=paciente or self.paciente,
            medico=medico or self.medico_a,
            centro_medico=self.sede,
            consultorio=self.consultorio,
            fecha=self.hoy,
            hora_inicio=time(hora[0], hora[1]),
            hora_fin=time(hora[0], min(hora[1] + 20, 59)),
            estado=estado,
            qr_codigo_seguro='tok_' + codigo,
        )

    def _crear_triaje(self, cita, nivel, puntaje):
        return RegistroTriaje.objects.create(
            cita=cita,
            enfermero=self.enfermera,
            presion_sistolica=120,
            presion_diastolica=80,
            frecuencia_cardiaca=78,
            frecuencia_respiratoria=16,
            temperatura=Decimal('36.7'),
            saturacion_oxigeno=92,
            edad_paciente=30,
            puntaje_difuso=Decimal(str(puntaje)),
            nivel_sugerido_motor=nivel,
            nivel_prioridad=nivel,
        )

    def test_flujo_borrador_y_finalizacion_con_receta_pdf(self):
        cita = self._crear_cita('FCH-CO-001', 1, hora=(22, 0))
        self._crear_triaje(cita, RegistroTriaje.NivelesPrioridad.NORMAL, 14.09)

        self.client.force_login(self.medico_a)

        # Abrir atención transiciona EN_ESPERA -> EN_ATENCION
        r_view = self.client.get(reverse('atender_consulta', kwargs={'codigo_cita': cita.codigo_cita}))
        self.assertEqual(r_view.status_code, 200)
        cita.refresh_from_db()
        self.assertEqual(cita.estado, CitaMedica.Estados.EN_ATENCION)

        url_guardar = reverse('api_guardar_consulta', kwargs={'codigo_cita': cita.codigo_cita})

        # 1. Guardar borrador sin motivo ni diagnóstico debe permitirse y mantener EN_ATENCION
        r_draft = self.client.post(
            url_guardar,
            data=json.dumps({
                'es_borrador': True,
                'motivo_consulta': 'Cefalea',
                'escala_dolor_eva': 4,
            }),
            content_type='application/json',
        )
        self.assertEqual(r_draft.status_code, 200)
        self.assertTrue(r_draft.json()['ok'])
        cita.refresh_from_db()
        self.assertEqual(cita.estado, CitaMedica.Estados.EN_ATENCION)
        consulta = ConsultaMedica.objects.get(cita=cita)
        self.assertTrue(consulta.es_borrador)
        self.assertEqual(consulta.escala_dolor_eva, 4)

        # 2. Finalizar con 2 medicamentos
        r_fin = self.client.post(
            url_guardar,
            data=json.dumps({
                'es_borrador': False,
                'motivo_consulta': 'Cefalea y fiebre de 48 horas',
                'anamnesis': 'Paciente refiere fiebre, cefalea.',
                'escala_dolor_eva': 6,
                'examen_fisico': 'Orofaringe eritematosa.',
                'diagnostico': 'Faringoamigdalitis aguda',
                'indicaciones': 'Reposo e hidratación abundante.',
                'indicaciones_receta': 'Tomar después de los alimentos.',
                'medicamentos': [
                    {
                        'medicamento': 'Paracetamol',
                        'concentracion': '500 mg',
                        'dosis': '1 tableta',
                        'frecuencia': 'Cada 8 horas',
                        'duracion': '5 días',
                        'cantidad': 15,
                    },
                    {
                        'medicamento': 'Ibuprofeno',
                        'concentracion': '400 mg',
                        'dosis': '1 tableta',
                        'frecuencia': 'Cada 12 horas',
                        'duracion': '3 días',
                        'cantidad': 6,
                    },
                ],
            }),
            content_type='application/json',
        )
        self.assertEqual(r_fin.status_code, 200)
        payload = r_fin.json()
        self.assertTrue(payload['ok'])
        codigo_receta = payload['data']['codigo_receta']
        self.assertTrue(codigo_receta.startswith('REC-'))

        cita.refresh_from_db()
        self.assertEqual(cita.estado, CitaMedica.Estados.ATENDIDA)
        consulta.refresh_from_db()
        self.assertFalse(consulta.es_borrador)
        receta = RecetaDigital.objects.get(consulta=consulta)
        self.assertEqual(receta.detalles.count(), 2)

        # Auditoría y notificación al paciente
        self.assertTrue(LogAuditoria.objects.filter(modulo='Consulta Externa', metadatos__es_borrador=False).exists())
        notif = NotificacionUsuario.objects.filter(user=self.paciente, codigo_referencia=f"CONS-FIN-{cita.codigo_cita}").first()
        self.assertIsNotNone(notif)
        self.assertIn(codigo_receta, notif.url_accion)

        # Historial del paciente incluye diagnóstico y enlace a receta PDF
        self.client.force_login(self.paciente)
        r_hist = self.client.get(reverse('citas_historial'))
        self.assertEqual(r_hist.status_code, 200)
        self.assertContains(r_hist, 'Faringoamigdalitis aguda')
        self.assertContains(r_hist, reverse('receta_pdf', kwargs={'codigo_receta': codigo_receta}))

    def test_validaciones_consulta_y_medicamentos(self):
        cita = self._crear_cita('FCH-CO-VAL', 2, hora=(22, 20))
        self.client.force_login(self.medico_a)
        url_guardar = reverse('api_guardar_consulta', kwargs={'codigo_cita': cita.codigo_cita})

        # Sin motivo ni diagnóstico
        r1 = self.client.post(url_guardar, data=json.dumps({'es_borrador': False, 'diagnostico': 'Gripe'}), content_type='application/json')
        self.assertEqual(r1.status_code, 400)
        r2 = self.client.post(url_guardar, data=json.dumps({'es_borrador': False, 'motivo_consulta': 'Tos'}), content_type='application/json')
        self.assertEqual(r2.status_code, 400)

        # EVA fuera de rango
        r3 = self.client.post(url_guardar, data=json.dumps({'es_borrador': True, 'escala_dolor_eva': 15}), content_type='application/json')
        self.assertEqual(r3.status_code, 400)

        # Fila de medicamento sin dosis
        r4 = self.client.post(
            url_guardar,
            data=json.dumps({
                'es_borrador': False,
                'motivo_consulta': 'Tos',
                'diagnostico': 'Bronquitis',
                'medicamentos': [{'medicamento': 'Amoxicilina', 'dosis': '', 'frecuencia': 'Cada 8h', 'cantidad': 12}],
            }),
            content_type='application/json',
        )
        self.assertEqual(r4.status_code, 400)

        # Fila de medicamento con cantidad inválida
        r5 = self.client.post(
            url_guardar,
            data=json.dumps({
                'es_borrador': False,
                'motivo_consulta': 'Tos',
                'diagnostico': 'Bronquitis',
                'medicamentos': [{'medicamento': 'Amoxicilina', 'dosis': '1 cap', 'frecuencia': 'Cada 8h', 'cantidad': 0}],
            }),
            content_type='application/json',
        )
        self.assertEqual(r5.status_code, 400)

    def test_cola_priorizada_y_aislamiento_entre_medicos(self):
        c_norm = self._crear_cita('FCH-CO-N', 1, medico=self.medico_a, hora=(21, 0))
        c_pref = self._crear_cita('FCH-CO-P', 2, medico=self.medico_a, hora=(21, 20))
        c_urg = self._crear_cita('FCH-CO-U', 3, medico=self.medico_a, hora=(21, 40))
        c_otro_med = self._crear_cita('FCH-CO-B', 4, medico=self.medico_b, hora=(21, 50))

        self._crear_triaje(c_norm, RegistroTriaje.NivelesPrioridad.NORMAL, 14.09)
        self._crear_triaje(c_pref, RegistroTriaje.NivelesPrioridad.PREFERENTE, 50.0)
        self._crear_triaje(c_urg, RegistroTriaje.NivelesPrioridad.URGENTE, 85.91)
        self._crear_triaje(c_otro_med, RegistroTriaje.NivelesPrioridad.URGENTE, 85.91)

        # Médico A ve solo sus citas, en orden URGENTE -> PREFERENTE -> NORMAL
        self.client.force_login(self.medico_a)
        r_cola = self.client.get(reverse('api_cola_consulta'))
        self.assertEqual(r_cola.status_code, 200)
        codigos = [item['codigo_cita'] for item in r_cola.json()['data']['en_espera']]
        self.assertEqual(codigos, ['FCH-CO-U', 'FCH-CO-P', 'FCH-CO-N'])

        # Médico A no puede abrir ni guardar la cita del Médico B
        r_forb_view = self.client.get(reverse('atender_consulta', kwargs={'codigo_cita': c_otro_med.codigo_cita}))
        self.assertEqual(r_forb_view.status_code, 403)
        r_forb_post = self.client.post(
            reverse('api_guardar_consulta', kwargs={'codigo_cita': c_otro_med.codigo_cita}),
            data=json.dumps({'es_borrador': True}),
            content_type='application/json',
        )
        self.assertEqual(r_forb_post.status_code, 403)

    def test_consola_consulta_admin_y_medico(self):
        # Médico eliminado no debe aparecer en el filtro del administrador
        medico_eliminado = CustomUser.objects.create_user(
            email='med_del@test.com', password='Password123!', role=CustomUser.Roles.MEDICO, eliminado=True
        )
        Persona.objects.create(
            user=medico_eliminado, nombres='Borrado', apellido_paterno='Med',
            numero_documento='3099', centro_medico=self.sede,
        )

        # Admin con sede activa carga la consola y ve médicos activos de esa sede
        self.client.force_login(self.admin)
        r_admin = self.client.get(reverse('consola_consulta'))
        self.assertEqual(r_admin.status_code, 200)
        medicos_ids = [m.id for m in r_admin.context['medicos_sede']]
        self.assertIn(self.medico_a.id, medicos_ids)
        self.assertIn(self.medico_b.id, medicos_ids)
        self.assertNotIn(medico_eliminado.id, medicos_ids)
        self.assertContains(r_admin, 'consulta-filtro-medico')

        # Médico carga su propia consola sin errores
        self.client.force_login(self.medico_a)
        r_med = self.client.get(reverse('consola_consulta'))
        self.assertEqual(r_med.status_code, 200)
        self.assertNotContains(r_med, 'consulta-filtro-medico')

    def test_pase_directo_auditado_desde_en_espera_triaje(self):
        cita = self._crear_cita('FCH-CO-BYP', 10, estado=CitaMedica.Estados.EN_ESPERA_TRIAJE, hora=(23, 0))
        self.client.force_login(self.medico_a)
        r = self.client.get(reverse('atender_consulta', kwargs={'codigo_cita': cita.codigo_cita}))
        self.assertEqual(r.status_code, 200)
        cita.refresh_from_db()
        self.assertEqual(cita.estado, CitaMedica.Estados.EN_ATENCION)
        self.assertTrue(LogAuditoria.objects.filter(modulo='Consulta Externa', metadatos__pase_directo=True).exists())

    def test_receta_pdf_permisos_y_firmas(self):
        cita = self._crear_cita('FCH-CO-PDF', 5, estado=CitaMedica.Estados.ATENDIDA, hora=(22, 30))
        consulta = ConsultaMedica.objects.create(
            cita=cita,
            medico=self.medico_a,
            motivo_consulta='Dolor lumbar',
            diagnostico='Lumbalgia mecánica',
            indicaciones='Evitar esfuerzo físico.',
            es_borrador=False,
        )
        receta = RecetaDigital.objects.create(consulta=consulta, indicaciones_generales='Control en 7 días.')
        DetalleReceta.objects.create(
            receta=receta,
            medicamento='Naproxeno',
            concentracion='550 mg',
            dosis='1 tableta',
            frecuencia='Cada 12 horas',
            duracion='5 días',
            cantidad=10,
            orden=1,
        )

        # Firma en archivo WebP a través de Persona.save()
        self.persona_med_a.firma_digital = _generar_imagen_data_uri('WEBP')
        self.persona_med_a.save()

        url_pdf = reverse('receta_pdf', kwargs={'codigo_receta': receta.codigo_receta})

        for usuario in (self.medico_a, self.paciente, self.admin):
            self.client.force_login(usuario)
            r = self.client.get(url_pdf)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r['Content-Type'], 'application/pdf')
            self.assertTrue(r.content.startswith(b'%PDF-'))

        # Firma en base64 directa en memoria (sin guardar en disco)
        self.persona_med_a.firma_digital = _generar_imagen_data_uri('PNG')
        pdf_b64 = generar_receta_pdf(receta)
        self.assertTrue(pdf_b64.startswith(b'%PDF-'))

        # Terceros bloqueados (403)
        for no_autorizado in (self.otro_paciente, self.recep, self.medico_b):
            self.client.force_login(no_autorizado)
            r = self.client.get(url_pdf)
            self.assertEqual(r.status_code, 403)

    def test_respaldo_full_incluye_triaje_consulta_y_receta(self):
        cita = self._crear_cita('FCH-CO-BKP', 6, estado=CitaMedica.Estados.ATENDIDA, hora=(22, 40))
        self._crear_triaje(cita, RegistroTriaje.NivelesPrioridad.PREFERENTE, 50.0)
        consulta = ConsultaMedica.objects.create(
            cita=cita,
            medico=self.medico_a,
            motivo_consulta='Control',
            diagnostico='Hipertensión controlada',
            es_borrador=False,
        )
        receta = RecetaDigital.objects.create(consulta=consulta, indicaciones_generales='Dieta hiposódica')
        DetalleReceta.objects.create(
            receta=receta,
            medicamento='Losartán',
            concentracion='50 mg',
            dosis='1 tableta',
            frecuencia='Cada 24 horas',
            duracion='30 días',
            cantidad=30,
            orden=1,
        )

        backup = generar_backup(alcance='FULL', user=self.admin)
        with backup.archivo.open('rb') as fh:
            raw = json.loads(fh.read().decode('utf-8'))
        modelos_en_backup = {item['model'] for item in raw}
        self.assertIn('triaje.registrotriaje', modelos_en_backup)
        self.assertIn('consulta.consultamedica', modelos_en_backup)
        self.assertIn('consulta.recetadigital', modelos_en_backup)
        self.assertIn('consulta.detallereceta', modelos_en_backup)

        with backup.archivo.open('rb') as fh:
            total = restaurar_backup(fh, user=self.admin)
        self.assertGreater(total, 0)
        self.assertEqual(ConsultaMedica.objects.count(), 1)
        self.assertEqual(RecetaDigital.objects.count(), 1)
        self.assertEqual(DetalleReceta.objects.count(), 1)
