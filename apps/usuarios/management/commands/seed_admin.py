from django.core.management.base import BaseCommand
from django.contrib.sessions.models import Session
from django.db import connection
from apps.usuarios.models import (
    CustomUser, Persona, ContactoEmergencia,
    PreferenciaUsuario, NotificacionUsuario,
)
from apps.clinica.models import (
    CentroMedico, CentroMedicoTelefono, PisoEstablecimiento, Consultorio, TipoConsultorio,
    ReportHeaderConfig, TicketConfig, Especialidad, MedicoEspecialidad,
    HorarioMedico, HorarioNoDisponible, CitaMedica,
)
from apps.auditoria.models import LogAuditoria
from apps.respaldos.models import RegistroBackup


class Command(BaseCommand):
    help = 'Deja la base de datos como nueva con únicamente el Superadministrador inicial (admin@gmail.com)'

    def handle(self, *args, **options):
        ADMIN_EMAIL = 'admin@gmail.com'
        ADMIN_PASSWORD = 'admin123'

        self.stdout.write(self.style.WARNING("Limpiando la base de datos por completo..."))

        if connection.vendor == 'mysql':
            with connection.cursor() as cursor:
                cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
                cursor.execute("DROP TABLE IF EXISTS tblpaciente;")

        CitaMedica.objects.all().delete()
        MedicoEspecialidad.objects.all().delete()
        HorarioNoDisponible.objects.all().delete()
        HorarioMedico.objects.all().delete()
        NotificacionUsuario.objects.all().delete()
        PreferenciaUsuario.objects.all().delete()
        ContactoEmergencia.objects.all().delete()
        Consultorio.objects.all().delete()
        TipoConsultorio.objects.all().delete()
        Especialidad.objects.all().delete()
        PisoEstablecimiento.objects.all().delete()
        LogAuditoria.objects.all().delete()
        RegistroBackup.objects.all().delete()
        Session.objects.all().delete()
        Persona.objects.all().delete()
        CustomUser.objects.all().delete()
        TicketConfig.objects.all().delete()
        ReportHeaderConfig.objects.all().delete()
        CentroMedicoTelefono.objects.all().delete()
        CentroMedico.objects.all().delete()

        if connection.vendor == 'mysql':
            with connection.cursor() as cursor:
                cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")

        # Crear Superadministrador global sin sede fija (para que configure el primer establecimiento)
        user = CustomUser.objects.create_superuser(
            email=ADMIN_EMAIL.lower(),
            password=ADMIN_PASSWORD,
            role=CustomUser.Roles.ADMIN,
            email_verificado=True,
        )

        Persona.objects.create(
            user=user,
            nombres='Superadministrador',
            apellido_paterno='Sistema',
            tipo_documento='CI',
            numero_documento='1000000',
            expedido_pais='LP',
            centro_medico=None,
            telefono_principal='70000000',
        )

        self.stdout.write(self.style.SUCCESS(
            f"¡Sistema limpio como nuevo! Único usuario registrado: '{ADMIN_EMAIL}' (Superadministrador)."
        ))
