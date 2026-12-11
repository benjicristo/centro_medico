import io
import json
from datetime import time, timedelta
from django.urls import reverse
from django.utils import timezone
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from apps.usuarios.models import CustomUser, Persona, ContactoEmergencia
from apps.clinica.models import (
    CentroMedico, CentroMedicoTelefono, TipoConsultorio, Consultorio,
    ReportHeaderConfig, HorarioMedico, Especialidad, MedicoEspecialidad, CitaMedica
)
from apps.auditoria.models import LogAuditoria
from apps.respaldos.models import RegistroBackup
from apps.respaldos.services import generar_backup, restaurar_backup


def _leer_respaldo(backup):
    """Lee el archivo del respaldo cerrando el manejador de archivo y lo devuelve como archivo en memoria."""
    with backup.archivo.open('rb') as fh:
        contenido = fh.read()
    archivo = io.BytesIO(contenido)
    archivo.name = backup.nombre_archivo
    return archivo, contenido


class BackupServicesTest(TestCase):
    def setUp(self):
        # 1. Sede y configuraciones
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

        # 2. Médico, paciente y datos personales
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
        self.paciente = CustomUser.objects.create_user(
            email='paciente.test@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.PACIENTE
        )
        self.persona_paciente = Persona.objects.create(
            user=self.paciente,
            nombres='Lucía',
            apellido_paterno='Quispe',
            tipo_documento='CI',
            numero_documento='7654321',
            centro_medico=self.centro
        )

        # 3. Especialidad, horario y cita (llaves foráneas PROTECT)
        self.especialidad = Especialidad.objects.create(nombre='Medicina Interna', centro_medico=self.centro)
        self.asignacion = MedicoEspecialidad.objects.create(medico=self.medico, especialidad=self.especialidad)
        self.horario = HorarioMedico.objects.create(
            medico=self.medico,
            consultorio=self.consultorio,
            dia_semana=0,
            hora_inicio=time(8, 0),
            hora_fin=time(12, 0),
            duracion_consulta=20,
            tipo_atencion='Consulta General',
            especialidad=self.especialidad,
        )
        self.cita = CitaMedica.objects.create(
            codigo_cita='FCH-BKP-001',
            numero_ficha=1,
            paciente=self.paciente,
            medico=self.medico,
            centro_medico=self.centro,
            consultorio=self.consultorio,
            horario_medico=self.horario,
            especialidad=self.especialidad,
            fecha=timezone.localdate() + timedelta(days=1),
            hora_inicio=time(9, 0),
            hora_fin=time(9, 20),
        )

        # 4. Registros previos de la bitácora de auditoría
        for i in range(3):
            LogAuditoria.objects.create(
                usuario=self.medico,
                centro_medico=self.centro,
                accion=LogAuditoria.Acciones.LOGIN,
                modulo='Autenticación',
                descripcion=f'Inicio de sesión previo #{i}',
            )

    def _estado_bd(self):
        return {
            'sedes': CentroMedico.objects.count(),
            'consultorios': Consultorio.objects.count(),
            'usuarios': CustomUser.objects.count(),
            'personas': Persona.objects.count(),
            'especialidades': Especialidad.objects.count(),
            'asignaciones': MedicoEspecialidad.objects.count(),
            'horarios': HorarioMedico.objects.count(),
            'citas': CitaMedica.objects.count(),
            'logs': LogAuditoria.objects.count(),
        }

    def test_full_backup_excludes_audit_log_and_has_full_manifest(self):
        backup = generar_backup(alcance='FULL', user=self.medico)
        _, contenido = _leer_respaldo(backup)
        items = json.loads(contenido.decode('utf-8'))
        modelos = {i['model'] for i in items}

        self.assertNotIn('auditoria.logauditoria', modelos)
        self.assertIn('clinica.citamedica', modelos)
        self.assertEqual(items[0]['model'], 'respaldos.manifiesto')
        self.assertEqual(items[0]['fields']['alcance'], 'FULL')

    def test_full_backup_and_restore(self):
        backup = generar_backup(alcance='FULL', formato='JSON_PRETTY', user=self.medico)
        self.assertTrue(backup.pk)
        self.assertTrue(backup.tamano_bytes > 0)

        archivo, _ = _leer_respaldo(backup)
        antes = self._estado_bd()
        total = restaurar_backup(archivo, user=self.medico)
        self.assertTrue(total > 0)

        # (a) La restauración FULL deja exactamente los mismos registros (logs aparte)
        despues = self._estado_bd()
        for clave in antes:
            if clave != 'logs':
                self.assertEqual(antes[clave], despues[clave], clave)
        cita = CitaMedica.objects.get(pk=self.cita.pk)
        self.assertEqual(cita.codigo_cita, 'FCH-BKP-001')
        self.assertEqual(cita.paciente_id, self.paciente.pk)
        self.assertEqual(cita.medico_id, self.medico.pk)
        self.assertEqual(cita.consultorio_id, self.consultorio.pk)
        self.assertEqual(cita.horario_medico_id, self.horario.pk)
        self.assertTrue(MedicoEspecialidad.objects.filter(pk=self.asignacion.pk).exists())
        self.assertEqual(Persona.objects.get(pk=self.persona.pk).nombres, 'Carlos')
        self.assertEqual(ContactoEmergencia.objects.count(), 1)

    def test_restore_reverts_changes_made_after_backup(self):
        backup = generar_backup(alcance='FULL', user=self.medico)
        archivo, _ = _leer_respaldo(backup)

        # Cambios posteriores al respaldo
        Consultorio.objects.filter(pk=self.consultorio.pk).update(nombre='Consultorio Modificado')
        Especialidad.objects.create(nombre='Especialidad Extra', centro_medico=self.centro)

        restaurar_backup(archivo, user=self.medico)

        self.assertEqual(Consultorio.objects.get(pk=self.consultorio.pk).nombre, 'Consultorio 101')
        self.assertFalse(Especialidad.objects.filter(nombre='Especialidad Extra').exists())

    def test_restore_keeps_audit_logs_and_adds_restore_event(self):
        backup = generar_backup(alcance='FULL', user=self.medico)
        archivo, _ = _leer_respaldo(backup)

        ids_previos = set(LogAuditoria.objects.values_list('pk', flat=True))
        total_previo = len(ids_previos)

        restaurar_backup(archivo, user=self.medico)

        # (b) Ningún log previo se elimina y conservan su usuario y sede
        ids_actuales = set(LogAuditoria.objects.values_list('pk', flat=True))
        self.assertTrue(ids_previos.issubset(ids_actuales))
        for log in LogAuditoria.objects.filter(pk__in=ids_previos, modulo='Autenticación'):
            self.assertEqual(log.usuario_id, self.medico.pk)
            self.assertEqual(log.centro_medico_id, self.centro.pk)

        # Y se agrega exactamente un evento de restauración
        self.assertEqual(LogAuditoria.objects.count(), total_previo + 1)
        evento = LogAuditoria.objects.filter(accion=LogAuditoria.Acciones.BACKUP_RESTORE).get()
        self.assertEqual(evento.modulo, 'Respaldos y Restauración')
        self.assertEqual(evento.usuario_id, self.medico.pk)

    def test_backup_and_restore_preserves_soft_delete_fields(self):
        fecha_del = timezone.now()
        self.consultorio.eliminado = True
        self.consultorio.fecha_eliminacion = fecha_del
        self.consultorio.activo = False
        self.consultorio.save()

        self.medico.eliminado = True
        self.medico.fecha_eliminacion = fecha_del
        self.medico.is_active = False
        self.medico.save()

        backup = generar_backup(alcance='FULL', user=self.medico)
        archivo, _ = _leer_respaldo(backup)
        restaurar_backup(archivo, user=self.medico)

        cons_restaurado = Consultorio.objects.get(pk=self.consultorio.pk)
        self.assertTrue(cons_restaurado.eliminado)
        self.assertFalse(cons_restaurado.activo)
        self.assertIsNotNone(cons_restaurado.fecha_eliminacion)

        medico_restaurado = CustomUser.objects.get(pk=self.medico.pk)
        self.assertTrue(medico_restaurado.eliminado)
        self.assertFalse(medico_restaurado.is_active)
        self.assertIsNotNone(medico_restaurado.fecha_eliminacion)

    def test_partial_backups_are_rejected_without_touching_database(self):
        # (c) Los respaldos parciales son solo de consulta
        for alcance in ('CLINICA', 'USUARIOS', 'AUDITORIA'):
            backup = generar_backup(alcance=alcance, user=self.medico)
            archivo, _ = _leer_respaldo(backup)
            antes = self._estado_bd()
            with self.assertRaises(ValueError):
                restaurar_backup(archivo, user=self.medico)
            self.assertEqual(antes, self._estado_bd(), alcance)
            self.assertTrue(CitaMedica.objects.filter(pk=self.cita.pk).exists())

    def test_restore_rejects_disallowed_model(self):
        malicious_json = b'[{"model": "sessions.session", "pk": "abc", "fields": {}}]'
        archivo = io.BytesIO(malicious_json)
        archivo.name = 'malicioso.json'
        antes = self._estado_bd()
        with self.assertRaises(ValueError):
            restaurar_backup(archivo, user=self.medico)
        self.assertEqual(antes, self._estado_bd())

    def test_restore_rejects_audit_log_model_inside_full_file(self):
        backup = generar_backup(alcance='FULL', user=self.medico)
        _, contenido = _leer_respaldo(backup)
        items = json.loads(contenido.decode('utf-8'))
        items.append({'model': 'auditoria.logauditoria', 'pk': 9999, 'fields': {}})
        archivo = io.BytesIO(json.dumps(items).encode('utf-8'))
        archivo.name = 'full_alterado.json'
        antes = self._estado_bd()
        with self.assertRaises(ValueError):
            restaurar_backup(archivo, user=self.medico)
        self.assertEqual(antes, self._estado_bd())

    def test_restore_rejects_file_without_manifest_or_wrong_extension(self):
        backup = generar_backup(alcance='FULL', user=self.medico)
        _, contenido = _leer_respaldo(backup)
        items = [i for i in json.loads(contenido.decode('utf-8')) if i['model'] != 'respaldos.manifiesto']
        antes = self._estado_bd()

        sin_manifiesto = io.BytesIO(json.dumps(items).encode('utf-8'))
        sin_manifiesto.name = 'sin_manifiesto.json'
        with self.assertRaises(ValueError):
            restaurar_backup(sin_manifiesto, user=self.medico)

        jsonl = io.BytesIO(contenido)
        jsonl.name = 'respaldo.jsonl'
        with self.assertRaises(ValueError):
            restaurar_backup(jsonl, user=self.medico)

        self.assertEqual(antes, self._estado_bd())


class BackupViewsTest(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            email='admin.backup@centroescobar.com',
            password='password123',
            role=CustomUser.Roles.ADMIN
        )
        self.client.force_login(self.admin)

    def test_panel_only_accepts_json_files(self):
        res = self.client.get(reverse('panel_respaldos'))
        self.assertContains(res, 'accept=".json"')
        self.assertNotContains(res, 'jsonl')
        self.assertContains(res, 'respaldos completos (FULL)')

    def test_view_rejects_partial_backup_and_jsonl(self):
        CentroMedico.objects.create(nombre='Sede Vista', direccion='Calle 1', es_principal=True)
        parcial = generar_backup(alcance='CLINICA', user=self.admin)
        _, contenido = _leer_respaldo(parcial)
        total_usuarios = CustomUser.objects.count()

        res = self.client.post(reverse('panel_respaldos'), {
            'accion_type': 'restaurar',
            'archivo_backup': SimpleUploadedFile('parcial.json', contenido, content_type='application/json'),
        }, follow=True)
        self.assertContains(res, 'solo de consulta')

        res = self.client.post(reverse('panel_respaldos'), {
            'accion_type': 'restaurar',
            'archivo_backup': SimpleUploadedFile('respaldo.jsonl', contenido, content_type='application/json'),
        }, follow=True)
        self.assertContains(res, 'formato .json')

        self.assertEqual(CustomUser.objects.count(), total_usuarios)
        self.assertEqual(CentroMedico.objects.count(), 1)
        self.assertTrue(RegistroBackup.objects.exists())

    def test_view_restores_full_backup(self):
        CentroMedico.objects.create(nombre='Sede Vista', direccion='Calle 1', es_principal=True)
        completo = generar_backup(alcance='FULL', user=self.admin)
        _, contenido = _leer_respaldo(completo)
        CentroMedico.objects.create(nombre='Sede Extra', direccion='Calle 2')

        res = self.client.post(reverse('panel_respaldos'), {
            'accion_type': 'restaurar',
            'archivo_backup': SimpleUploadedFile('completo.json', contenido, content_type='application/json'),
        }, follow=True)

        self.assertContains(res, 'Restauración del respaldo completo finalizada')
        self.assertEqual(CentroMedico.objects.count(), 1)
        self.assertTrue(LogAuditoria.objects.filter(accion=LogAuditoria.Acciones.BACKUP_RESTORE).exists())
