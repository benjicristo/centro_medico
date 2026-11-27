from django.core.management.base import BaseCommand
from django.contrib.sessions.models import Session
from apps.usuarios.models import CustomUser, Persona, ContactoEmergencia
from apps.clinica.models import (
    CentroMedico, CentroMedicoTelefono, Consultorio, TipoConsultorio,
    ReportHeaderConfig, TicketConfig, Especialidad, MedicoEspecialidad,
    HorarioMedico, HorarioNoDisponible, CitaMedica,
)
from apps.auditoria.models import LogAuditoria
from apps.respaldos.models import RegistroBackup

class Command(BaseCommand):
    help = 'Limpia la base de datos y recrea únicamente la cuenta de Administrador deseada (admin@gmail.com)'

    def handle(self, *args, **options):
        ADMIN_EMAIL = 'admin@gmail.com'
        ADMIN_PASSWORD = 'admin123'

        self.stdout.write(self.style.WARNING("Limpiando la base de datos por completo..."))

        # 1. Eliminar todos los registros de tablas dependientes respetando PROTECT
        CitaMedica.objects.all().delete()
        MedicoEspecialidad.objects.all().delete()
        HorarioNoDisponible.objects.all().delete()
        HorarioMedico.objects.all().delete()
        ContactoEmergencia.objects.all().delete()
        Consultorio.objects.all().delete()
        TipoConsultorio.objects.all().delete()
        Especialidad.objects.all().delete()
        LogAuditoria.objects.all().delete()
        RegistroBackup.objects.all().delete()
        Session.objects.all().delete()
        Persona.objects.all().delete()
        CustomUser.objects.all().delete()
        TicketConfig.objects.all().delete()
        ReportHeaderConfig.objects.all().delete()
        CentroMedicoTelefono.objects.all().delete()
        CentroMedico.objects.all().delete()

        # 2. Crear Sede Médica Principal y su teléfono normalizado
        centro = CentroMedico.objects.create(
            nombre='Centro Médico Principal',
            nit='123456789',
            direccion='Av. Principal #100, Zona Central',
            email='contacto@centroescobar.com',
            es_principal=True,
            activo=True
        )
        CentroMedicoTelefono.objects.create(
            centro_medico=centro,
            numero='70000000',
            tipo=CentroMedicoTelefono.Tipos.PRINCIPAL,
            es_principal=True
        )

        # 3. Crear Superusuario Administrador Único
        user = CustomUser.objects.create_superuser(
            email=ADMIN_EMAIL.lower(),
            password=ADMIN_PASSWORD,
            role=CustomUser.Roles.ADMIN
        )

        # 4. Crear Perfil Persona para el Administrador
        Persona.objects.create(
            user=user,
            nombres='Administrador',
            apellido_paterno='Sistema',
            tipo_documento='CI',
            numero_documento='1000000',
            expedido_pais='LP',
            centro_medico=centro,
            telefono_principal='70000000'
        )

        # 5. Inicializar encabezado de reportes de la sede principal
        ReportHeaderConfig.get_solo(sede=centro)

        self.stdout.write(self.style.SUCCESS(f"¡Base de datos limpiada! Único superusuario registrado: '{ADMIN_EMAIL}'"))
