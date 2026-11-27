import re
from datetime import date, datetime
from django.db import transaction
from django.utils import timezone

from apps.auditoria.models import LogAuditoria
from apps.auditoria.services import registrar_log_auditoria
from .email_service import enviar_correo_verificacion, es_correo_real_verificable
from .models import ContactoEmergencia, CustomUser, Persona, generar_email_provisional_paciente


class PacienteRegistroError(Exception):
    """Error de validación de dominio al registrar o actualizar un paciente."""

    def __init__(self, mensaje, paciente_existente=None, status_code=400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.paciente_existente = paciente_existente
        self.status_code = status_code


def _parse_fecha_nacimiento(val):
    if not val:
        return None
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, datetime):
        return val.date()
    try:
        return datetime.strptime(str(val).strip(), '%Y-%m-%d').date()
    except ValueError as exc:
        raise PacienteRegistroError('La fecha de nacimiento debe tener formato YYYY-MM-DD.') from exc


def registrar_o_actualizar_paciente(
    data,
    *,
    persona_obj=None,
    foto_perfil=None,
    sede_activa=None,
    request=None,
    modulo_auditoria='Usuarios - Registro de Pacientes',
    manage_emergencia=False,
    usar_unusable_si_sin_password=False,
):
    """
    Servicio unificado para el alta y edición de pacientes (CustomUser + Persona + ContactoEmergencia).
    Centraliza validaciones de dominio, email provisional, auditoría y envío de verificación.
    """
    edit_mode = bool(persona_obj and persona_obj.pk)
    user_obj = persona_obj.user if edit_mode else None

    nombres = re.sub(r'\s+', ' ', (data.get('nombres') or '').strip())
    if not nombres:
        raise PacienteRegistroError('El nombre del paciente es obligatorio.')
    if not re.match(r"^[A-Za-zÁÉÍÓÚáéíóúÑñÜü\s\.'\-]+$", nombres):
        raise PacienteRegistroError('Los nombres solo pueden contener letras, espacios y caracteres válidos.')

    apellido_paterno = re.sub(r'\s+', ' ', (data.get('apellido_paterno') or '').strip()) or None
    apellido_materno = re.sub(r'\s+', ' ', (data.get('apellido_materno') or '').strip()) or None

    numero_doc = (data.get('numero_documento') or '').strip()
    if not numero_doc:
        raise PacienteRegistroError('El número de documento de identidad es obligatorio.')
    if not re.match(r'^[0-9A-Za-z\-]+$', numero_doc):
        raise PacienteRegistroError('El número de documento contiene caracteres no válidos.')

    tipo_doc = (data.get('tipo_documento') or Persona.TipoDocumento.CI).strip()
    expedido = (data.get('expedido_pais') or '').strip() or None
    complemento = (data.get('complemento_doc') or '').strip() or None
    genero = (data.get('genero') or 'M').strip()
    departamento_residencia = (data.get('departamento_residencia') or '').strip() or None
    telefono_principal = (data.get('telefono_principal') or data.get('telefono') or '').strip() or None
    telefono_secundario = (data.get('telefono_secundario') or '').strip() or None
    direccion_residencia = (data.get('direccion_residencia') or '').strip() or None
    latitud_residencia = data.get('latitud_residencia')
    longitud_residencia = data.get('longitud_residencia')
    fecha_nac = _parse_fecha_nacimiento(data.get('fecha_nacimiento'))

    if fecha_nac and fecha_nac > timezone.localdate():
        raise PacienteRegistroError('La fecha de nacimiento no puede ser una fecha futura.')

    # Validar documento duplicado
    dup_doc_qs = Persona.objects.filter(numero_documento=numero_doc).select_related('user')
    if edit_mode:
        dup_doc_qs = dup_doc_qs.exclude(pk=persona_obj.pk)
    existente = dup_doc_qs.first()
    if existente:
        u = existente.user
        if u and u.eliminado:
            raise PacienteRegistroError(
                'Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.'
            )
        raise PacienteRegistroError(
            f'Ya existe un paciente registrado con el documento {numero_doc}: {existente.get_nombre_completo()}.',
            paciente_existente={
                'id': u.id if u else None,
                'nombre_completo': existente.get_nombre_completo(),
                'ci': existente.get_documento_formateado(),
                'telefono': existente.telefono_principal or '',
                'email': u.email if u else '',
            },
        )

    email_ingresado = (data.get('email') or '').strip().lower()
    if email_ingresado:
        dup_email_qs = CustomUser.objects.filter(email=email_ingresado)
        if user_obj:
            dup_email_qs = dup_email_qs.exclude(pk=user_obj.pk)
        usuario_existente = dup_email_qs.first()
        if usuario_existente:
            if usuario_existente.eliminado:
                raise PacienteRegistroError(
                    'Ya existe un registro con este dato en la Papelera. Puede restaurarlo desde el módulo correspondiente.'
                )
            raise PacienteRegistroError(f'El correo {email_ingresado} ya pertenece a otro usuario.')

    password = data.get('password')
    email_cambio = False
    estaba_verificado = False

    with transaction.atomic():
        if edit_mode:
            email_anterior = (user_obj.email or '').lower().strip()
            estaba_verificado = bool(user_obj.email_verificado)
            if email_ingresado:
                email_nuevo = email_ingresado
            elif not email_anterior.endswith('@centroescobar.com'):
                email_nuevo = generar_email_provisional_paciente(numero_doc, exclude_user_id=user_obj.pk)
            else:
                email_nuevo = email_anterior

            email_cambio = email_nuevo != email_anterior
            if email_cambio:
                user_obj.email = email_nuevo
                user_obj.email_verificado = False
                user_obj.fecha_verificacion_email = None
            elif user_obj.role == CustomUser.Roles.PACIENTE and email_nuevo.endswith('@centroescobar.com') and user_obj.email_verificado:
                user_obj.email_verificado = False
                user_obj.fecha_verificacion_email = None

            if password:
                user_obj.set_password(password)
            user_obj.save()
        else:
            email_final = email_ingresado or generar_email_provisional_paciente(numero_doc)
            if usar_unusable_si_sin_password and not password:
                user_obj = CustomUser(
                    email=email_final,
                    role=CustomUser.Roles.PACIENTE,
                    is_active=True,
                )
                user_obj.set_unusable_password()
                user_obj.save()
            else:
                default_pwd = password or numero_doc or '12345'
                user_obj = CustomUser.objects.create_user(
                    email=email_final,
                    password=default_pwd,
                    role=CustomUser.Roles.PACIENTE,
                    is_active=True,
                )

        persona = persona_obj if edit_mode else Persona(user=user_obj)
        persona.user = user_obj
        persona.nombres = nombres
        persona.apellido_paterno = apellido_paterno
        persona.apellido_materno = apellido_materno
        persona.tipo_documento = tipo_doc
        persona.numero_documento = numero_doc
        persona.expedido_pais = expedido
        persona.complemento_doc = complemento
        persona.fecha_nacimiento = fecha_nac
        persona.genero = genero
        persona.telefono_principal = telefono_principal

        if 'departamento_residencia' in data:
            persona.departamento_residencia = departamento_residencia
        if 'telefono_secundario' in data:
            persona.telefono_secundario = telefono_secundario
        if 'direccion_residencia' in data:
            persona.direccion_residencia = direccion_residencia
        if 'latitud_residencia' in data:
            persona.latitud_residencia = latitud_residencia
        if 'longitud_residencia' in data:
            persona.longitud_residencia = longitud_residencia
        if foto_perfil is not None:
            persona.foto_perfil = foto_perfil

        centro_medico_data = data.get('centro_medico')
        if centro_medico_data is not None:
            persona.centro_medico = centro_medico_data
        if sede_activa and (not persona.centro_medico or edit_mode):
            persona.centro_medico = sede_activa

        persona.save()

        if manage_emergencia:
            emerg_nombres = (data.get('emergencia_nombres') or '').strip()
            if emerg_nombres:
                ContactoEmergencia.objects.update_or_create(
                    persona=persona,
                    defaults={
                        'nombres': emerg_nombres,
                        'apellido_paterno': data.get('emergencia_apellido_paterno', ''),
                        'apellido_materno': data.get('emergencia_apellido_materno', ''),
                        'parentesco': data.get('emergencia_parentesco', ''),
                        'telefono': data.get('emergencia_telefono', ''),
                    },
                )
            elif edit_mode and hasattr(persona, 'contacto_emergencia'):
                persona.contacto_emergencia.delete()

        accion_log = LogAuditoria.Acciones.MODIFICACION if edit_mode else LogAuditoria.Acciones.CREACION
        metadatos_log = {'paciente_id': user_obj.id, 'ci': persona.numero_documento}
        if edit_mode and email_cambio:
            metadatos_log['email_modificado'] = True
            metadatos_log['verificacion_revocada'] = estaba_verificado

        registrar_log_auditoria(
            request,
            accion=accion_log,
            modulo=modulo_auditoria,
            descripcion=f"{'Modificó' if edit_mode else 'Registró'} al paciente {persona.get_nombre_completo()} (Doc: {persona.get_documento_formateado()})",
            metadatos=metadatos_log,
        )

    correo_enviado = False
    debe_enviar_verificacion = (not edit_mode or email_cambio) and es_correo_real_verificable(user_obj.email)
    if debe_enviar_verificacion:
        try:
            correo_enviado, _ = enviar_correo_verificacion(request, user_obj)
        except Exception:
            correo_enviado = False

    return {
        'user': user_obj,
        'persona': persona,
        'edit_mode': edit_mode,
        'email_cambio': email_cambio,
        'estaba_verificado': estaba_verificado,
        'correo_enviado': correo_enviado,
        'debe_enviar_verificacion': debe_enviar_verificacion,
    }
