import io
from datetime import time
from django.utils import timezone
from django.test import TestCase
from apps.usuarios.models import CustomUser, Persona, ContactoEmergencia
from apps.clinica.models import (
    CentroMedico, CentroMedicoTelefono, TipoConsultorio, Consultorio,
    ReportHeaderConfig, HorarioMedico
)
from apps.respaldos.models import RegistroBackup
from apps.respaldos.services import generar_backup, restaurar_backup

class BackupServicesTest(TestCase):
    def setUp(self):
        # 1. Crear sede y configuraciones
        self.centro = CentroMedico.objects.create(
            nombre='Clínica Central Test',
            nit='10203040',
            direccion='Av. Busch #500',
            email='central@test.com',
            es_principal=True
        )
        CentroMedicoTelefono.objects.create(
            centro_medico=self.centro,
            numero='2222222',
            es_principal=True
        )
        self.report_config = ReportHeaderConfig.get_solo(sede=self.centro)
        self.report_config.centro_medico = self.centro
        self.report_config.titulo = 'CLÍNICA CENTRAL TEST'
        self.report_config.save()

        self.tipo_cons = TipoConsultorio.objects.create(
            centro_medico=self.centro,
            nombre='Medicina General'
        )
        self.consultorio = Consultorio.objects.create(
            centro_medico=self.centro,
            nombre='Consultorio 101',
            piso=1,
            tipo=self.tipo_cons
        )

        # 2. Crear médico y datos personales
        self.medico = CustomUser.objects.create_user(
            email='dr.test@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.MEDICO
        )
        self.persona = Persona.objects.create(
            user=self.medico,
            nombres='Carlos',
            apellido_paterno='Mendoza',
            tipo_documento='CI',
            numero_documento='1234567',
            centro_medico=self.centro
        )
        self.contacto = ContactoEmergencia.objects.create(
            persona=self.persona,
            nombres='Elena',
            apellido_paterno='Vargas',
            parentesco='Esposa',
            telefono='77700000'
        )
        self.horario = HorarioMedico.objects.create(
            medico=self.medico,
            consultorio=self.consultorio,
            dia_semana=0,
            hora_inicio=time(8, 0),
            hora_fin=time(12, 0),
            duracion_consulta=20,
            tipo_atencion='Consulta General'
        )

    def test_full_backup_and_restore(self):
        # Generar backup completo
        backup = generar_backup(alcance='FULL', formato='JSON_PRETTY', user=self.medico)
        self.assertTrue(backup.pk)
        self.assertTrue(backup.tamano_bytes > 0)

        # Leer archivo generado
        contenido_bytes = backup.archivo.read()
        archivo_virtual = io.BytesIO(contenido_bytes)
        archivo_virtual.name = backup.nombre_archivo

        # Restaurar backup
        total = restaurar_backup(archivo_virtual, user=self.medico)
        self.assertTrue(total > 0)

        # Verificar que todos los modelos se restauraron intactos
        self.assertEqual(CentroMedico.objects.count(), 1)
        self.assertEqual(TipoConsultorio.objects.count(), 1)
        self.assertEqual(Consultorio.objects.count(), 1)
        self.assertEqual(CustomUser.objects.filter(email='dr.test@centroescobar.com').count(), 1)
        self.assertEqual(Persona.objects.count(), 1)
        self.assertEqual(ContactoEmergencia.objects.count(), 1)
        self.assertEqual(HorarioMedico.objects.count(), 1)

    def test_backup_and_restore_preserves_soft_delete_fields(self):
        # Marcar consultorio y médico como eliminados (soft delete)
        fecha_del = timezone.now()
        self.consultorio.eliminado = True
        self.consultorio.fecha_eliminacion = fecha_del
        self.consultorio.activo = False
        self.consultorio.save()

        self.medico.eliminado = True
        self.medico.fecha_eliminacion = fecha_del
        self.medico.is_active = False
        self.medico.save()

        # Generar backup completo
        backup = generar_backup(alcance='FULL', user=self.medico)

        # Restaurar
        archivo_virtual = io.BytesIO(backup.archivo.read())
        archivo_virtual.name = backup.nombre_archivo
        restaurar_backup(archivo_virtual, user=self.medico)

        # Verificar que el estado eliminado y fecha_eliminacion se preservaron intactos
        cons_restaurado = Consultorio.objects.get(pk=self.consultorio.pk)
        self.assertTrue(cons_restaurado.eliminado)
        self.assertFalse(cons_restaurado.activo)
        self.assertIsNotNone(cons_restaurado.fecha_eliminacion)

        medico_restaurado = CustomUser.objects.get(pk=self.medico.pk)
        self.assertTrue(medico_restaurado.eliminado)
        self.assertFalse(medico_restaurado.is_active)
        self.assertIsNotNone(medico_restaurado.fecha_eliminacion)

    def test_restore_rejects_disallowed_model(self):
        malicious_json = b'[{"model": "sessions.session", "pk": "abc", "fields": {}}]'
        archivo = io.BytesIO(malicious_json)
        archivo.name = 'malicioso.json'
        with self.assertRaises(ValueError):
            restaurar_backup(archivo, user=self.medico)
        # La BD permanece intacta
        self.assertEqual(CentroMedico.objects.count(), 1)


