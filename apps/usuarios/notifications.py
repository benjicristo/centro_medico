from datetime import datetime, timedelta
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from apps.usuarios.models import NotificacionUsuario

TOLERANCIA_MINUTOS = 15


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


def _calcular_ventana_cita(cita, tz_actual):
    """
    Retorna `(dt_inicio, expira_en)` para la cita.
    La tolerancia máxima de llegada es de 15 minutos desde `hora_inicio`,
    sin exceder `hora_fin` si el turno es más corto.
    """
    dt_inicio = timezone.make_aware(datetime.combine(cita.fecha, cita.hora_inicio), tz_actual)
    dt_tolerancia = dt_inicio + timedelta(minutes=TOLERANCIA_MINUTOS)
    if cita.hora_fin and cita.hora_fin > cita.hora_inicio:
        dt_fin = timezone.make_aware(datetime.combine(cita.fecha, cita.hora_fin), tz_actual)
        expira_en = min(dt_fin, dt_tolerancia)
    else:
        expira_en = dt_tolerancia
    return dt_inicio, expira_en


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
                f"ATRASO-{cita_antigua.codigo_cita}",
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
            f"ATRASO-{cita.codigo_cita}",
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


def notificar_paciente_en_triaje(cita):
    """Notifica al paciente cuando su llegada fue confirmada y pasó a Enfermería/Triaje."""
    if not cita:
        return

    NotificacionUsuario.objects.filter(
        codigo_referencia__in=[
            f"REM-HOY-{cita.codigo_cita}",
            f"REM-MANANA-{cita.codigo_cita}",
            f"ATRASO-{cita.codigo_cita}",
        ],
        leida=False,
    ).update(leida=True, fecha_lectura=timezone.now())

    ticket_url = reverse('cita_ticket_view', kwargs={'codigo_cita': cita.codigo_cita})
    crear_notificacion(
        user=cita.paciente,
        tipo=NotificacionUsuario.Tipos.CITA,
        titulo=f"Llegada confirmada · Pase a Triaje · Ficha #{cita.numero_ficha:02d}",
        mensaje="Su asistencia fue confirmada en recepción. Aguarde el llamado de Enfermería para el registro de signos vitales (Triaje).",
        url_accion=ticket_url,
        codigo_referencia=f"TRIAJE-PAC-{cita.codigo_cita}",
    )


def notificar_paciente_en_sala(cita):
    """Notifica al paciente y al médico cuando se confirma la llegada a sala de espera."""
    if not cita:
        return

    NotificacionUsuario.objects.filter(
        codigo_referencia__in=[
            f"REM-HOY-{cita.codigo_cita}",
            f"REM-MANANA-{cita.codigo_cita}",
            f"ATRASO-{cita.codigo_cita}",
        ],
        leida=False,
    ).update(leida=True, fecha_lectura=timezone.now())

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


def notificar_paciente_llamado(cita):
    """Notifica al paciente cuando es llamado en Sala de Espera para pasar a consultorio."""
    if not cita or not cita.paciente_id:
        return

    ahora = timezone.now()
    NotificacionUsuario.objects.filter(
        user=cita.paciente,
        codigo_referencia__in=[
            f"REM-HOY-{cita.codigo_cita}",
            f"REM-MANANA-{cita.codigo_cita}",
            f"ATRASO-{cita.codigo_cita}",
            f"SALA-PAC-{cita.codigo_cita}",
        ],
        leida=False,
    ).update(leida=True, fecha_lectura=ahora)

    ticket_url = reverse('cita_ticket_view', kwargs={'codigo_cita': cita.codigo_cita})
    consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio'
    piso_txt = f" (Piso {cita.consultorio.piso})" if cita.consultorio else ""
    medico_nombre = _nombre_corto(cita.medico)

    crear_notificacion(
        user=cita.paciente,
        tipo=NotificacionUsuario.Tipos.CITA,
        titulo=f"¡Es su turno! Pase a {consultorio} · Ficha #{cita.numero_ficha:02d}",
        mensaje=(
            f"Lo están llamando en sala de espera para pasar a consulta con Dr(a). {medico_nombre} "
            f"en {consultorio}{piso_txt}. Por favor acérquese con su Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita})."
        ),
        url_accion=ticket_url,
    )


def notificar_consulta_finalizada(cita, receta=None):
    """Notifica al paciente cuando su consulta médica concluye y enlaza su receta digital PDF si existe."""
    if not cita or not cita.paciente_id:
        return

    ahora = timezone.now()
    NotificacionUsuario.objects.filter(
        user=cita.paciente,
        codigo_referencia__in=[
            f"REM-HOY-{cita.codigo_cita}",
            f"REM-MANANA-{cita.codigo_cita}",
            f"ATRASO-{cita.codigo_cita}",
            f"TRIAJE-PAC-{cita.codigo_cita}",
            f"SALA-PAC-{cita.codigo_cita}",
        ],
        leida=False,
    ).update(leida=True, fecha_lectura=ahora)

    medico_nombre = _nombre_corto(cita.medico)
    if receta and getattr(receta, 'codigo_receta', None):
        url_destino = reverse('receta_pdf', kwargs={'codigo_receta': receta.codigo_receta})
        titulo = f"Consulta finalizada · Receta Digital disponible (#{cita.numero_ficha:02d})"
        mensaje = (
            f"Su consulta con Dr(a). {medico_nombre} ({cita.codigo_cita}) ha finalizado. "
            f"Puede descargar su Receta Digital ({receta.codigo_receta}) en PDF desde aquí o en su historial."
        )
    else:
        url_destino = reverse('citas_historial')
        titulo = f"Consulta médica finalizada (#{cita.numero_ficha:02d})"
        mensaje = (
            f"Su consulta con Dr(a). {medico_nombre} ({cita.codigo_cita}) fue registrada como atendida. "
            f"Puede revisarla en su historial de citas."
        )

    crear_notificacion(
        user=cita.paciente,
        tipo=NotificacionUsuario.Tipos.CITA,
        titulo=titulo,
        mensaje=mensaje,
        url_accion=url_destino,
        codigo_referencia=f"CONS-FIN-{cita.codigo_cita}",
    )


def _registrar_aviso_inasistencia(cita, ahora, expira_en=None):
    """Cierra recordatorios/avisos de atraso previos y genera el aviso de cita expirada/inasistencia."""
    hora_str = cita.hora_inicio.strftime('%H:%M')
    limite_str = expira_en.strftime('%H:%M') if expira_en else (cita.hora_fin.strftime('%H:%M') if cita.hora_fin else hora_str)
    fecha_str = cita.fecha.strftime('%d/%m/%Y')
    consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio asignado'

    NotificacionUsuario.objects.filter(
        codigo_referencia__in=[
            f"REM-HOY-{cita.codigo_cita}",
            f"REM-MANANA-{cita.codigo_cita}",
            f"ATRASO-{cita.codigo_cita}",
        ],
        leida=False,
    ).update(leida=True, fecha_lectura=ahora)

    crear_notificacion(
        user=cita.paciente,
        tipo=NotificacionUsuario.Tipos.EXPIRADA,
        titulo=f"No pudo alcanzar su cita · Ficha #{cita.numero_ficha:02d} (Inasistencia)",
        mensaje=(
            f"El horario de su cita con Dr(a). {_nombre_corto(cita.medico)} "
            f"({fecha_str} · {hora_str}, tolerancia hasta {limite_str}) en {consultorio} finalizó sin registro de llegada "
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
                f"El paciente {_nombre_corto(cita.paciente)} no registró llegada dentro del margen de tolerancia "
                f"({fecha_str} · {hora_str} a {limite_str}) en {consultorio}."
            ),
            url_accion=reverse('citas_historial'),
            codigo_referencia=f"EXP-MED-{cita.codigo_cita}",
        )


def procesar_inasistencias_vencidas(user=None, sede=None):
    """
    Convierte automáticamente:
      1. Citas en PROGRAMADA cuyo margen de tolerancia (15 min) ya venció -> NO_ASISTIO.
      2. Citas de días pasados (fecha < hoy) que quedaron en EN_ESPERA o EN_ATENCION -> NO_ASISTIO.
    """
    from apps.clinica.models import CitaMedica

    ahora = timezone.localtime(timezone.now())
    hoy = ahora.date()
    hace_30_dias = hoy - timedelta(days=30)
    tz_actual = timezone.get_current_timezone()

    filtro_scope = Q()
    if user and getattr(user, 'pk', None):
        filtro_scope = Q(paciente=user) | Q(medico=user)
    elif sede:
        filtro_scope = Q(centro_medico=sede) | Q(consultorio__centro_medico=sede)

    qs = CitaMedica.objects.select_related(
        'paciente__persona', 'medico__persona', 'consultorio'
    ).filter(
        filtro_scope,
        estado=CitaMedica.Estados.PROGRAMADA,
        fecha__gte=hace_30_dias,
        fecha__lte=hoy,
    )

    procesadas = 0
    for cita in qs.order_by('fecha', 'hora_inicio')[:50]:
        _, expira_en = _calcular_ventana_cita(cita, tz_actual)
        if ahora <= expira_en:
            continue

        with transaction.atomic():
            actualizadas = CitaMedica.objects.filter(
                pk=cita.pk,
                estado=CitaMedica.Estados.PROGRAMADA,
            ).update(
                estado=CitaMedica.Estados.NO_ASISTIO,
                motivo_cancelacion='Inasistencia automática: superó el margen de tolerancia sin registro de llegada.',
            )
            if actualizadas:
                procesadas += 1
                _registrar_aviso_inasistencia(cita, ahora, expira_en=expira_en)

    # Cerrar citas de jornadas anteriores que quedaron abiertas en sala o atención
    qs_rezagadas = CitaMedica.objects.select_related(
        'paciente__persona', 'medico__persona', 'consultorio'
    ).filter(
        filtro_scope,
        estado__in=[CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA, CitaMedica.Estados.EN_ATENCION],
        fecha__gte=hace_30_dias,
        fecha__lt=hoy,
    )
    for cita in qs_rezagadas.order_by('fecha', 'hora_inicio')[:50]:
        _, expira_en = _calcular_ventana_cita(cita, tz_actual)
        with transaction.atomic():
            actualizadas = CitaMedica.objects.filter(
                pk=cita.pk,
                estado__in=[CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA, CitaMedica.Estados.EN_ATENCION],
            ).update(
                estado=CitaMedica.Estados.NO_ASISTIO,
                motivo_cancelacion='Jornada finalizada sin completar atención (cierre automático).',
            )
            if actualizadas:
                procesadas += 1
                _registrar_aviso_inasistencia(cita, ahora, expira_en=expira_en)

    return procesadas


def sincronizar_recordatorios_citas(user):
    """
    Procesa primero las citas expiradas como Inasistencia (NO_ASISTIO) y revisa las citas
    vigentes (antes de la cita o en ventana de tolerancia de 15 min) o inasistencias recientes.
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
            CitaMedica.Estados.EN_ESPERA_TRIAJE,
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
        dt_inicio, expira_en = _calcular_ventana_cita(cita, tz_actual)

        if cita.estado == CitaMedica.Estados.NO_ASISTIO:
            ref_exp = f"EXP-{cita.codigo_cita}" if es_paciente else f"EXP-MED-{cita.codigo_cita}"
            if not NotificacionUsuario.objects.filter(user=user, codigo_referencia=ref_exp).exists():
                _registrar_aviso_inasistencia(cita, ahora, expira_en=expira_en)
                creadas += 1
            continue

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
            # A) Ventana de atraso / tolerancia (ya pasó hora_inicio, aún no vence expira_en, sin check-in)
            if es_paciente and cita.estado == CitaMedica.Estados.PROGRAMADA and dt_inicio < ahora <= expira_en:
                NotificacionUsuario.objects.filter(
                    user=user,
                    codigo_referencia=f"REM-HOY-{cita.codigo_cita}",
                    leida=False,
                ).update(leida=True, fecha_lectura=ahora)

                ref_atraso = f"ATRASO-{cita.codigo_cita}"
                if not NotificacionUsuario.objects.filter(user=user, codigo_referencia=ref_atraso).exists():
                    limite_str = expira_en.strftime('%H:%M')
                    crear_notificacion(
                        user=user,
                        tipo=NotificacionUsuario.Tipos.RECORDATORIO,
                        titulo=f"Su cita de las {hora_str} ya inició · En tolerancia",
                        mensaje=(
                            f"Tiene hasta las {limite_str} de tolerancia para registrar su llegada en recepción "
                            f"({consultorio}) antes de que su Ficha #{cita.numero_ficha:02d} pase a Inasistencia."
                        ),
                        url_accion=ticket_url,
                        codigo_referencia=ref_atraso,
                    )
                    creadas += 1
                continue

            # B) Recordatorio previo antes de la hora_inicio (hasta 4 horas antes)
            minutos_faltantes = int((dt_inicio - ahora).total_seconds() // 60)
            if 0 <= minutos_faltantes <= 240:
                ref = f"REM-HOY-{cita.codigo_cita}"
                if not NotificacionUsuario.objects.filter(user=user, codigo_referencia=ref).exists():
                    if es_paciente:
                        crear_notificacion(
                            user=user,
                            tipo=NotificacionUsuario.Tipos.RECORDATORIO,
                            titulo=f"Su cita es hoy a las {hora_str} · ¡Prepárese!",
                            mensaje=(
                                f"Su cita médica (Ficha #{cita.numero_ficha:02d}) es hoy a las {hora_str} "
                                f"con Dr(a). {_nombre_corto(cita.medico)} en {consultorio}. "
                                f"Vaya alistándose para llegar a tiempo."
                            ),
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
