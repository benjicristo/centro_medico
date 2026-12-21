import os
from django.conf import settings
from django.db import transaction

from apps.clinica.models import CentroMedico
from .models import CustomUser, Persona


DEMO_PASSWORD_DEFAULT = os.getenv('DEMO_USER_PASSWORD', 'Demo1234!')

DEMO_ROLES_CONFIG = [
    {
        'email': 'demo.admin@centroescobar.com',
        'role': CustomUser.Roles.ADMIN,
        'is_staff': True,
        'is_superuser': True,
        'nombres': 'Superadmin',
        'apellido_paterno': 'Demo',
        'numero_documento': '9000001',
    },
    {
        'email': 'demo.medico@centroescobar.com',
        'role': CustomUser.Roles.MEDICO,
        'is_staff': False,
        'nombres': 'Médico',
        'apellido_paterno': 'Demo',
        'numero_documento': '9000002',
    },
    {
        'email': 'demo.recepcion@centroescobar.com',
        'role': CustomUser.Roles.RECEPCIONISTA,
        'is_staff': False,
        'nombres': 'Recepción',
        'apellido_paterno': 'Demo',
        'numero_documento': '9000003',
    },
    {
        'email': 'demo.enfermeria@centroescobar.com',
        'role': CustomUser.Roles.ENFERMERIA,
        'is_staff': False,
        'nombres': 'Enfermería',
        'apellido_paterno': 'Demo',
        'numero_documento': '9000004',
    },
    {
        'email': 'demo.paciente@centroescobar.com',
        'role': CustomUser.Roles.PACIENTE,
        'is_staff': False,
        'nombres': 'Paciente',
        'apellido_paterno': 'Demo',
        'numero_documento': '9000005',
    },
]


def asegurar_usuarios_demo():
    """
    Garantiza la existencia de cuentas demo dedicadas (una por rol)
    únicamente cuando DEBUG=True, sin tocar ni exponer usuarios reales.
    """
    if not settings.DEBUG:
        return []

    password_demo = os.getenv('DEMO_USER_PASSWORD', DEMO_PASSWORD_DEFAULT)
    sede_principal = (
        CentroMedico.objects.filter(activo=True, eliminado=False, es_principal=True).first()
        or CentroMedico.objects.filter(activo=True, eliminado=False).first()
    )

    cuentas = []
    with transaction.atomic():
        for cfg in DEMO_ROLES_CONFIG:
            es_super = bool(cfg.get('is_superuser', False))
            user, created = CustomUser.objects.get_or_create(
                email=cfg['email'],
                defaults={
                    'role': cfg['role'],
                    'is_staff': cfg['is_staff'],
                    'is_superuser': es_super,
                    'is_active': True,
                    'eliminado': False,
                    'email_verificado': True,
                },
            )
            changed = False
            if created or not user.check_password(password_demo):
                user.set_password(password_demo)
                changed = True
            if user.role != cfg['role']:
                user.role = cfg['role']
                changed = True
            if user.is_superuser != es_super:
                user.is_superuser = es_super
                changed = True
            if not user.is_active or user.eliminado or not user.email_verificado:
                user.is_active = True
                user.eliminado = False
                user.email_verificado = True
                changed = True
            if changed:
                user.save()

            sede_objetivo = None if es_super else sede_principal
            if not hasattr(user, 'persona'):
                num_doc = cfg['numero_documento']
                if Persona.objects.filter(
                    tipo_documento=Persona.TipoDocumento.CI,
                    numero_documento=num_doc,
                    complemento_doc=None,
                ).exists():
                    num_doc = f"DEMO{user.id}"
                Persona.objects.create(
                    user=user,
                    nombres=cfg['nombres'],
                    apellido_paterno=cfg['apellido_paterno'],
                    tipo_documento=Persona.TipoDocumento.CI,
                    numero_documento=num_doc,
                    expedido_pais='LP',
                    centro_medico=sede_objetivo,
                )
            else:
                if cfg['email'] == 'demo.medico@centroescobar.com' and user.persona.nombres != cfg['nombres'] and user.persona.nombres == 'Dr. Médico':
                    user.persona.nombres = cfg['nombres']
                    user.persona.save(update_fields=['nombres'])
                if es_super and user.persona.centro_medico_id is not None:
                    user.persona.centro_medico = None
                    user.persona.save(update_fields=['centro_medico'])
                elif not es_super and user.persona.centro_medico_id is None and sede_objetivo is not None:
                    user.persona.centro_medico = sede_objetivo
                    user.persona.save(update_fields=['centro_medico'])

            cuentas.append({
                'email': user.email,
                'role': user.role,
                'role_display': user.get_role_display(),
                'password': password_demo,
            })

    return cuentas
