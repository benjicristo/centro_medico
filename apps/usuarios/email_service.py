import logging
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.contrib.auth.tokens import default_token_generator

logger = logging.getLogger(__name__)

def generar_enlace_verificacion(request, user):
    """
    Genera el enlace firmado y único para verificar el correo electrónico del paciente.
    """
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    path = reverse('verificar_correo_paciente', kwargs={'uidb64': uid, 'token': token})
    if request:
        return request.build_absolute_uri(path)
    return f"http://localhost:8000{path}"


def enviar_correo_verificacion(request, user):
    """
    Envía el correo de verificación de cuenta al paciente.
    Retorna (True, None) si tuvo éxito o (False, mensaje_error).
    """
    if not user.email:
        return False, "El usuario no tiene una dirección de correo electrónico registrada."

    try:
        enlace = generar_enlace_verificacion(request, user)
        nombre_destinatario = user.email
        if hasattr(user, 'persona') and user.persona:
            nombre_destinatario = user.persona.get_nombre_completo() or user.persona.nombres

        asunto = "Confirma tu correo electrónico - Centro Médico Escóbar"
        contexto = {
            'usuario': user,
            'nombre': nombre_destinatario,
            'enlace_verificacion': enlace,
        }

        # Renderizar versión HTML y texto plano
        cuerpo_html = render_to_string('usuarios/emails/verificar_correo.html', contexto)
        cuerpo_texto = (
            f"Hola {nombre_destinatario},\n\n"
            f"Por favor verifica tu correo electrónico para activar tus notificaciones y recibir tus tickets de atención médica en el Centro Médico Escóbar.\n\n"
            f"Haz clic o copia el siguiente enlace en tu navegador:\n{enlace}\n\n"
            f"Si tú no solicitaste este registro, por favor ignora este mensaje."
        )

        email = EmailMultiAlternatives(
            subject=asunto,
            body=cuerpo_texto,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[user.email]
        )
        email.attach_alternative(cuerpo_html, "text/html")
        email.send(fail_silently=False)
        return True, None
    except Exception as e:
        logger.error(f"Error enviando correo de verificación a {user.email}: {e}")
        return False, str(e)


def enviar_ticket_cita_email(request, cita):
    """
    Envía el comprobante digital de la ficha médica al correo del paciente (si tiene correo válido).
    """
    paciente_user = cita.paciente
    if not paciente_user or not paciente_user.email:
        return False, "El paciente no tiene un correo registrado."

    try:
        from apps.clinica.models import TicketConfig
        config_ticket = TicketConfig.get_solo()

        nombre_paciente = paciente_user.email
        if hasattr(paciente_user, 'persona') and paciente_user.persona:
            nombre_paciente = paciente_user.persona.get_nombre_completo()

        asunto = f"Ficha Médica #{cita.numero_ficha:02d} - {cita.fecha.strftime('%d/%m/%Y')} {cita.hora_inicio.strftime('%H:%M')} | Centro Médico"

        path_qr = reverse('cita_verificar_qr_view', kwargs={'codigo_cita': cita.codigo_cita})
        if request:
            url_verificacion_qr = request.build_absolute_uri(path_qr)
        else:
            url_verificacion_qr = f"http://localhost:8000{path_qr}"

        contexto = {
            'cita': cita,
            'nombre_paciente': nombre_paciente,
            'config_ticket': config_ticket,
            'url_qr': url_verificacion_qr,
        }

        cuerpo_html = render_to_string('clinica/emails/ticket_cita.html', contexto)
        cuerpo_texto = (
            f"Estimado(a) {nombre_paciente},\n\n"
            f"Se ha emitido con éxito su Ficha de Atención Médica Nº {cita.numero_ficha:02d}.\n\n"
            f"Detalles de la Cita:\n"
            f"- Código: {cita.codigo_cita}\n"
            f"- Especialidad / Servicio: {cita.tipo_atencion}\n"
            f"- Médico: Dr. {cita.medico.persona.get_nombre_completo() if hasattr(cita.medico, 'persona') else cita.medico.email}\n"
            f"- Consultorio: {cita.consultorio.nombre if cita.consultorio else 'Por asignar'} (Piso {cita.consultorio.piso if cita.consultorio else '-'})\n"
            f"- Fecha: {cita.fecha.strftime('%d/%m/%Y')}\n"
            f"- Hora: {cita.hora_inicio.strftime('%H:%M')} a {cita.hora_fin.strftime('%H:%M')}\n\n"
            f"Por favor presentarse 15 minutos antes en el mostrador de recepción con este ticket o su carnet de identidad.\n"
            f"Ver ticket en línea: {url_verificacion_qr}"
        )

        email = EmailMultiAlternatives(
            subject=asunto,
            body=cuerpo_texto,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[paciente_user.email]
        )
        email.attach_alternative(cuerpo_html, "text/html")
        email.send(fail_silently=False)
        return True, None
    except Exception as e:
        logger.error(f"Error enviando ticket por correo de cita {cita.codigo_cita}: {e}")
        return False, str(e)
