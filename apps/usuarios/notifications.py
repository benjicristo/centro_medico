from datetime import datetime, timedelta
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from apps.usuarios.models import NotificacionUsuario


def crear_notificacion(user, titulo, mensaje, tipo=NotificacionUsuario.Tipos.SISTEMA, url_accion=None, codigo_referencia=None):
    """
    Crea una notificación interna en la bandeja del usuario.
    Si se especifica `codigo_referencia`, evita duplicados para el mismo usuario.
    """
    if not user or not getattr(user, 'pk', None):
        return None

    if codigo_referencia:
        notif, _ = NotificacionUsuario.objects.get_or_create(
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


def _url_reprogramar_cita(cita):
    base = reverse('agenda_reserva_default')
    return f"{base}?medico_id={cita.medico_id}&reprogramar={cita.codigo_cita}&paciente_id={cita.paciente_id}"


def notificar_cita_emitida(cita, cita_antigua=None):
    """Notifica al paciente y al médico cuando se emite una nueva ficha o se reprograma una cita."""
    if not cita:
        return

    ticket_url = reverse('cita_ticket_view', kwargs={'codigo_cita': cita.codigo_cita})
    fecha_str = cita.fecha.strftime('%d/%m/%Y')
    hora_str = cita.hora_inicio.strftime('%H:%M')
    consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio asignado'
    doctor_nombre = _nombre_corto(cita.medico)
    paciente_nombre = _nombre_corto(cita.paciente)

    # Si proviene de una reprogramación, marcar avisos previos de la cita anterior como atendidos
    if cita_antigua:
        NotificacionUsuario.objects.filter(
            codigo_referencia__in=[
                f"EXP-{cita_antigua.codigo_cita}",
                f"EXP-MED-{cita_antigua.codigo_cita}",
                f"REM-HOY-{cita_antigua.codigo_cita}",
                f"REM-MANANA-{cita_antigua.codigo_cita}",
            ],
            leida=False,
        ).update(leida=True, fecha_lectura=timezone.now())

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

    NotificacionUsuario.objects.filter(
        codigo_referencia__in=[
            f"REM-HOY-{cita.codigo_cita}",
            f"REM-MANANA-{cita.codigo_cita}",
            f"EXP-{cita.codigo_cita}",
        ],
        leida=False,
    ).update(leida=True, fecha_lectura=timezone.now())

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


def _registrar_aviso_inasistencia(cita, ahora):
    """Cierra recordatorios previos de horario y genera el aviso de cita expirada/inasistencia."""
    hora_str = cita.hora_inicio.strftime('%H:%M')
    hora_fin_str = cita.hora_fin.strftime('%H:%M') if cita.hora_fin else hora_str
    fecha_str = cita.fecha.strftime('%d/%m/%Y')
    consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio asignado'

    NotificacionUsuario.objects.filter(
        codigo_referencia__in=[
            f"REM-HOY-{cita.codigo_cita}",
            f"REM-MANANA-{cita.codigo_cita}",
        ],
        leida=False,
    ).update(leida=True, fecha_lectura=ahora)

    crear_notificacion(
        user=cita.paciente,
        tipo=NotificacionUsuario.Tipos.EXPIRADA,
        titulo=f"No pudo alcanzar su cita · Ficha #{cita.numero_ficha:02d} (Inasistencia)",
        mensaje=(
            f"El horario de su cita con Dr(a). {_nombre_corto(cita.medico)} "
            f"({fecha_str} de {hora_str} a {hora_fin_str}) en {consultorio} finalizó sin registro de llegada "
            f"y pasó a Inasistencia. Le recomendamos reprogramar su cita y emitir una nueva ficha."
        ),
        url_accion=_url_reprogramar_cita(cita),
        codigo_referencia=f"EXP-{cita.codigo_cita}",
    )

    if cita.medico_id and cita.medico_id != cita.paciente_id:
        crear_notificacion(
            user=cita.medico,
            tipo=NotificacionUsuario.Tipos.EXPIRADA,
            titulo=f"Inasistencia registrada · Ficha #{cita.numero_ficha:02d}",
            mensaje=(
                f"El paciente {_nombre_corto(cita.paciente)} no registró llegada dentro del horario "
                f"({fecha_str} {hora_str} - {hora_fin_str}) en {consultorio}."
            ),
            url_accion=reverse('citas_historial'),
            codigo_referencia=f"EXP-MED-{cita.codigo_cita}",
        )


def procesar_inasistencias_vencidas(user=None, sede=None):
    """
    Convierte automáticamente las citas en estado PROGRAMADA cuyo horario ya venció
    (últimos 30 días hasta hoy) a estado NO_ASISTIO (Inasistencia) y notifica a paciente/médico.
    """
    from apps.clinica.models import CitaMedica

    ahora = timezone.localtime(timezone.now())
    hoy = ahora.date()
    hace_30_dias = hoy - timedelta(days=30)
    tz_actual = timezone.get_current_timezone()

    qs = CitaMedica.objects.select_related(
        'paciente__persona', 'medico__persona', 'consultorio'
    ).filter(
        estado=CitaMedica.Estados.PROGRAMADA,
        fecha__gte=hace_30_dias,
        fecha__lte=hoy,
    )
    if user and getattr(user, 'pk', None):
        qs = qs.filter(Q(paciente=user) | Q(medico=user))
    elif sede:
        qs = qs.filter(Q(centro_medico=sede) | Q(consultorio__centro_medico=sede))

    procesadas = 0
    for cita in qs.order_by('fecha', 'hora_inicio')[:50]:
        dt_inicio = timezone.make_aware(datetime.combine(cita.fecha, cita.hora_inicio), tz_actual)
        if cita.hora_fin and cita.hora_fin > cita.hora_inicio:
            dt_fin = timezone.make_aware(datetime.combine(cita.fecha, cita.hora_fin), tz_actual)
        else:
            dt_fin = dt_inicio + timedelta(minutes=15)

        expira_en = max(dt_fin, dt_inicio + timedelta(minutes=15))
        if ahora <= expira_en:
            continue

        with transaction.atomic():
            actualizadas = CitaMedica.objects.filter(
                pk=cita.pk,
                estado=CitaMedica.Estados.PROGRAMADA,
            ).update(
                estado=CitaMedica.Estados.NO_ASISTIO,
                motivo_cancelacion='Inasistencia automática: el horario de atención expiró sin registro de llegada.',
            )
            if actualizadas:
                procesadas += 1
                _registrar_aviso_inasistencia(cita, ahora)

    return procesadas


def sincronizar_recordatorios_citas(user):
    """
    Procesa primero las citas expiradas como Inasistencia (NO_ASISTIO) y revisa las citas
    vigentes (hoy o mañana) o inasistencias recientes sin notificación para mantener la bandeja al día.
    """
    if not user or not getattr(user, 'pk', None):
        return 0

    from apps.clinica.models import CitaMedica

    procesar_inasistencias_vencidas(user=user)

    ahora = timezone.localtime(timezone.now())
    hoy = ahora.date()
    manana = hoy + timedelta(days=1)
    hace_30_dias = hoy - timedelta(days=30)
    tz_actual = timezone.get_current_timezone()

    citas_qs = CitaMedica.objects.select_related(
        'paciente__persona', 'medico__persona', 'consultorio'
    ).filter(
        Q(paciente=user) | Q(medico=user),
        fecha__gte=hace_30_dias,
        fecha__lte=manana,
        estado__in=[
            CitaMedica.Estados.PROGRAMADA,
            CitaMedica.Estados.EN_ESPERA,
            CitaMedica.Estados.NO_ASISTIO,
        ],
    ).order_by('-fecha', '-hora_inicio')[:25]

    creadas = 0
    for cita in citas_qs:
        ticket_url = reverse('cita_ticket_view', kwargs={'codigo_cita': cita.codigo_cita})
        hora_str = cita.hora_inicio.strftime('%H:%M')
        fecha_str = cita.fecha.strftime('%d/%m/%Y')
        consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio asignado'
        es_paciente = (cita.paciente_id == user.id)

        if cita.estado == CitaMedica.Estados.NO_ASISTIO:
            ref_exp = f"EXP-{cita.codigo_cita}" if es_paciente else f"EXP-MED-{cita.codigo_cita}"
            if not NotificacionUsuario.objects.filter(user=user, codigo_referencia=ref_exp).exists():
                _registrar_aviso_inasistencia(cita, ahora)
                creadas += 1
            continue

        dt_inicio = timezone.make_aware(datetime.combine(cita.fecha, cita.hora_inicio), tz_actual)

        # Garantizar notificación de ficha para citas vigentes
        if es_paciente:
            if not NotificacionUsuario.objects.filter(user=user, codigo_referencia=f"FICHA-{cita.codigo_cita}").exists():
                crear_notificacion(
                    user=user,
                    tipo=NotificacionUsuario.Tipos.FICHA,
                    titulo=f"Ficha Médica #{cita.numero_ficha:02d} disponible",
                    mensaje=f"Tiene una cita registrada el {fecha_str} a las {hora_str} con Dr(a). {_nombre_corto(cita.medico)} en {consultorio}.",
                    url_accion=ticket_url,
                    codigo_referencia=f"FICHA-{cita.codigo_cita}",
                )
                creadas += 1

        if cita.fecha == hoy:
            minutos_faltantes = int((dt_inicio - ahora).total_seconds() // 60)
            if minutos_faltantes <= 240:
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
                            msg = (
                                f"Su cita médica de las {hora_str} (Ficha #{cita.numero_ficha:02d}) "
                                f"está dentro del horario de atención en {consultorio}. Acérquese a recepción cuanto antes."
                            )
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
                        f"Recuerde su cita de mañana {fecha_str} a las {hora_str} "
                        f"con Dr(a). {_nombre_corto(cita.medico)} en {consultorio} (Ficha #{cita.numero_ficha:02d})."
                    ),
                    url_accion=ticket_url,
                    codigo_referencia=ref,
                )
                creadas += 1

    return creadas
