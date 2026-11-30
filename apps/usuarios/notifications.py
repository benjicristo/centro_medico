from datetime import datetime, timedelta
from django.urls import reverse
from django.utils import timezone
from apps.usuarios.models import CustomUser, NotificacionUsuario


def crear_notificacion(user, titulo, mensaje, tipo=NotificacionUsuario.Tipos.SISTEMA, url_accion=None, codigo_referencia=None):
    """
    Crea una notificación interna en la bandeja del usuario.
    Si se especifica `codigo_referencia`, evita duplicados para el mismo usuario.
    """
    if not user or not getattr(user, 'pk', None):
        return None

    if codigo_referencia:
        notif, created = NotificacionUsuario.objects.get_or_create(
            user=user,
            codigo_referencia=codigo_referencia,
            defaults={
                'titulo': titulo[:160],
                'mensaje': mensaje,
                'tipo': tipo,
                'url_accion': url_accion,
            },
        )
        return notif

    return NotificacionUsuario.objects.create(
        user=user,
        titulo=titulo[:160],
        mensaje=mensaje,
        tipo=tipo,
        url_accion=url_accion,
    )


def _nombre_corto(user_obj):
    persona = getattr(user_obj, 'persona', None)
    if persona:
        return persona.get_nombre_completo()
    return getattr(user_obj, 'email', 'Usuario')


def notificar_cita_emitida(cita):
    """Notifica al paciente y al médico cuando se emite una nueva ficha o se reprograma una cita."""
    if not cita:
        return

    ticket_url = reverse('cita_ticket_view', kwargs={'codigo_cita': cita.codigo_cita})
    fecha_str = cita.fecha.strftime('%d/%m/%Y')
    hora_str = cita.hora_inicio.strftime('%H:%M')
    consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio asignado'
    doctor_nombre = _nombre_corto(cita.medico)
    paciente_nombre = _nombre_corto(cita.paciente)

    crear_notificacion(
        user=cita.paciente,
        tipo=NotificacionUsuario.Tipos.FICHA,
        titulo=f"Se generó su Ficha Médica #{cita.numero_ficha:02d}",
        mensaje=(
            f"Código {cita.codigo_cita} para el {fecha_str} a las {hora_str} con Dr(a). {doctor_nombre} "
            f"en {consultorio}. Recuerde presentarse con 15 minutos de anticipación."
        ),
        url_accion=ticket_url,
        codigo_referencia=f"FICHA-{cita.codigo_cita}",
    )

    if cita.medico_id and cita.medico_id != cita.paciente_id:
        crear_notificacion(
            user=cita.medico,
            tipo=NotificacionUsuario.Tipos.FICHA,
            titulo=f"Nueva ficha asignada (#{cita.numero_ficha:02d})",
            mensaje=(
                f"El paciente {paciente_nombre} tiene consulta agendada para el {fecha_str} "
                f"a las {hora_str} en {consultorio} (Cód. {cita.codigo_cita})."
            ),
            url_accion=ticket_url,
            codigo_referencia=f"FICHA-MED-{cita.codigo_cita}",
        )


def notificar_cita_cancelada(cita, motivo=''):
    """Notifica al paciente y al médico sobre la cancelación de una cita."""
    if not cita:
        return

    fecha_str = cita.fecha.strftime('%d/%m/%Y')
    hora_str = cita.hora_inicio.strftime('%H:%M')
    motivo_txt = f" Motivo: {motivo}." if motivo else ''

    crear_notificacion(
        user=cita.paciente,
        tipo=NotificacionUsuario.Tipos.CITA,
        titulo=f"Cita cancelada (Ficha #{cita.numero_ficha:02d})",
        mensaje=f"Su cita programada para el {fecha_str} a las {hora_str} ({cita.codigo_cita}) fue cancelada.{motivo_txt}",
        codigo_referencia=f"CANCEL-{cita.codigo_cita}",
    )

    if cita.medico_id and cita.medico_id != cita.paciente_id:
        paciente_nombre = _nombre_corto(cita.paciente)
        crear_notificacion(
            user=cita.medico,
            tipo=NotificacionUsuario.Tipos.CITA,
            titulo=f"Cita cancelada por {paciente_nombre}",
            mensaje=f"La Ficha #{cita.numero_ficha:02d} del {fecha_str} a las {hora_str} ({cita.codigo_cita}) fue cancelada.{motivo_txt}",
            codigo_referencia=f"CANCEL-MED-{cita.codigo_cita}",
        )


def notificar_paciente_en_sala(cita):
    """Notifica al paciente y al médico cuando se confirma la llegada a sala de espera."""
    if not cita:
        return

    ticket_url = reverse('cita_ticket_view', kwargs={'codigo_cita': cita.codigo_cita})
    consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio'
    paciente_nombre = _nombre_corto(cita.paciente)

    crear_notificacion(
        user=cita.paciente,
        tipo=NotificacionUsuario.Tipos.CITA,
        titulo=f"Llegada confirmada · Ficha #{cita.numero_ficha:02d}",
        mensaje=f"Su asistencia fue confirmada en recepción. Aguarde en sala para ser llamado en {consultorio}.",
        url_accion=ticket_url,
        codigo_referencia=f"SALA-PAC-{cita.codigo_cita}",
    )

    if cita.medico_id and cita.medico_id != cita.paciente_id:
        crear_notificacion(
            user=cita.medico,
            tipo=NotificacionUsuario.Tipos.CITA,
            titulo=f"Paciente en sala (#{cita.numero_ficha:02d})",
            mensaje=f"{paciente_nombre} ya registró su llegada y espera atención en {consultorio}.",
            url_accion=ticket_url,
            codigo_referencia=f"SALA-MED-{cita.codigo_cita}",
        )


def sincronizar_recordatorios_citas(user):
    """
    Revisa las citas próximas (hoy o mañana) del usuario y genera recordatorios
    automáticos sin duplicar registros para ayudar a llegar a tiempo.
    """
    if not user or not getattr(user, 'pk', None):
        return 0

    from django.db.models import Q
    from apps.clinica.models import CitaMedica

    ahora = timezone.localtime(timezone.now())
    hoy = ahora.date()
    manana = hoy + timedelta(days=1)

    citas_proximas = CitaMedica.objects.select_related(
        'paciente__persona', 'medico__persona', 'consultorio'
    ).filter(
        Q(paciente=user) | Q(medico=user),
        fecha__gte=hoy,
        fecha__lte=manana,
        estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA],
    ).order_by('fecha', 'hora_inicio')[:15]

    creadas = 0
    for cita in citas_proximas:
        ticket_url = reverse('cita_ticket_view', kwargs={'codigo_cita': cita.codigo_cita})
        hora_str = cita.hora_inicio.strftime('%H:%M')
        consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio asignado'
        es_paciente = (cita.paciente_id == user.id)

        # Garantizar ficha generada si es anterior a esta función
        if es_paciente:
            if not NotificacionUsuario.objects.filter(user=user, codigo_referencia=f"FICHA-{cita.codigo_cita}").exists():
                crear_notificacion(
                    user=user,
                    tipo=NotificacionUsuario.Tipos.FICHA,
                    titulo=f"Ficha Médica #{cita.numero_ficha:02d} disponible",
                    mensaje=f"Tiene una cita registrada el {cita.fecha.strftime('%d/%m/%Y')} a las {hora_str} con Dr(a). {_nombre_corto(cita.medico)} en {consultorio}.",
                    url_accion=ticket_url,
                    codigo_referencia=f"FICHA-{cita.codigo_cita}",
                )
                creadas += 1

        if cita.fecha == hoy:
            dt_cita = timezone.make_aware(
                datetime.combine(cita.fecha, cita.hora_inicio),
                timezone.get_current_timezone(),
            )
            minutos_faltantes = int((dt_cita - ahora).total_seconds() // 60)

            if -15 <= minutos_faltantes <= 240:
                ref = f"REM-HOY-{cita.codigo_cita}"
                if not NotificacionUsuario.objects.filter(user=user, codigo_referencia=ref).exists():
                    if es_paciente:
                        if minutos_faltantes > 0:
                            aviso_tiempo = f"en {minutos_faltantes} min" if minutos_faltantes < 60 else f"a las {hora_str}"
                            msg = (
                                f"Su cita médica (Ficha #{cita.numero_ficha:02d}) es hoy {aviso_tiempo} "
                                f"con Dr(a). {_nombre_corto(cita.medico)} en {consultorio}. "
                                f"Vaya alistándose para llegar a tiempo."
                            )
                        else:
                            msg = f"Su cita médica de las {hora_str} (Ficha #{cita.numero_ficha:02d}) está en horario de atención en {consultorio}."
                        crear_notificacion(
                            user=user,
                            tipo=NotificacionUsuario.Tipos.RECORDATORIO,
                            titulo=f"Su cita es hoy a las {hora_str} · ¡Prepárese!",
                            mensaje=msg,
                            url_accion=ticket_url,
                            codigo_referencia=ref,
                        )
                    else:
                        crear_notificacion(
                            user=user,
                            tipo=NotificacionUsuario.Tipos.RECORDATORIO,
                            titulo=f"Consulta próxima hoy a las {hora_str}",
                            mensaje=f"Tiene consulta agendada con {_nombre_corto(cita.paciente)} (Ficha #{cita.numero_ficha:02d}) en {consultorio}.",
                            url_accion=ticket_url,
                            codigo_referencia=ref,
                        )
                    creadas += 1
        elif cita.fecha == manana and es_paciente:
            ref = f"REM-MANANA-{cita.codigo_cita}"
            if not NotificacionUsuario.objects.filter(user=user, codigo_referencia=ref).exists():
                crear_notificacion(
                    user=user,
                    tipo=NotificacionUsuario.Tipos.RECORDATORIO,
                    titulo=f"Recordatorio: Cita mañana a las {hora_str}",
                    mensaje=(
                        f"Recuerde su cita de mañana {cita.fecha.strftime('%d/%m/%Y')} a las {hora_str} "
                        f"con Dr(a). {_nombre_corto(cita.medico)} en {consultorio} (Ficha #{cita.numero_ficha:02d})."
                    ),
                    url_accion=ticket_url,
                    codigo_referencia=ref,
                )
                creadas += 1

    return creadas
