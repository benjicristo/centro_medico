import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Case, F, IntegerField, Q, Value, When
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.auditoria.models import LogAuditoria
from apps.auditoria.services import registrar_log_auditoria
from apps.clinica.helpers import formatear_nombre_doctor, obtener_sede_activa
from apps.clinica.models import CitaMedica
from apps.clinica.realtime import notificar_cita_en_sala_espera
from apps.triaje.fuzzy_engine import calcular_edad
from apps.triaje.models import RegistroTriaje
from apps.usuarios.decorators import requiere_roles
from apps.usuarios.models import CustomUser
from apps.usuarios.notifications import (
    notificar_consulta_finalizada,
    procesar_inasistencias_vencidas,
)

from .models import ConsultaMedica, DetalleReceta, RecetaDigital
from .pdf_service import generar_receta_pdf

_ESTADOS_NO_ATENDIBLES = {
    CitaMedica.Estados.CANCELADA,
    CitaMedica.Estados.NO_ASISTIO,
    CitaMedica.Estados.REPROGRAMADA,
}


def _obtener_relacion_segura(obj, attr_name):
    try:
        return getattr(obj, attr_name)
    except (ObjectDoesNotExist, AttributeError):
        return None


def _es_admin(user):
    return bool(user.is_superuser or getattr(user, 'role', '') == CustomUser.Roles.ADMIN)


def _puede_atender_cita(user, cita):
    if _es_admin(user):
        return True
    return getattr(user, 'role', '') == CustomUser.Roles.MEDICO and cita.medico_id == user.id


def _parse_body(request):
    if request.content_type and 'application/json' in request.content_type and request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
            if isinstance(data, dict):
                return data
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


def _parse_bool(valor):
    if isinstance(valor, bool):
        return valor
    return str(valor).strip().lower() in ('1', 'true', 'si', 'sí', 'yes', 'on')


def _serializar_cita_consulta(cita):
    persona = getattr(cita.paciente, 'persona', None)
    paciente_nombre = persona.get_nombre_completo() if persona else cita.paciente.email
    documento = persona.get_documento_formateado() if persona else 'Sin documento'
    edad = calcular_edad(persona.fecha_nacimiento) if (persona and persona.fecha_nacimiento) else None

    med_persona = getattr(cita.medico, 'persona', None)
    medico_nombre = med_persona.get_nombre_completo() if med_persona else cita.medico.email
    servicio = cita.especialidad.nombre if cita.especialidad else (cita.tipo_atencion or 'Consulta General')
    consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio General'
    piso = f"Piso {cita.consultorio.piso}" if cita.consultorio else ''

    triaje = _obtener_relacion_segura(cita, 'registro_triaje')
    consulta = _obtener_relacion_segura(cita, 'consulta_medica')
    receta = _obtener_relacion_segura(consulta, 'receta_digital') if consulta else None

    item = {
        'codigo_cita': cita.codigo_cita,
        'numero_ficha': cita.numero_ficha,
        'ficha_label': f"#{cita.numero_ficha:02d}",
        'paciente': paciente_nombre,
        'documento': documento,
        'edad': edad,
        'servicio': servicio,
        'medico_id': cita.medico_id,
        'medico': formatear_nombre_doctor(medico_nombre),
        'consultorio': consultorio,
        'piso': piso,
        'hora_inicio': cita.hora_inicio.strftime('%H:%M'),
        'hora_llegada': timezone.localtime(cita.fecha_confirmacion_llegada).strftime('%H:%M') if cita.fecha_confirmacion_llegada else '',
        'estado': cita.estado,
        'estado_display': cita.get_estado_display(),
        'tiene_triaje': bool(triaje),
        'tiene_borrador': bool(consulta and consulta.es_borrador),
        'tiene_consulta': bool(consulta),
        'diagnostico_resumen': (consulta.diagnostico[:110] + '…') if (consulta and len(consulta.diagnostico) > 110) else (consulta.diagnostico if consulta else ''),
        'hora_atencion': timezone.localtime(consulta.fecha_actualizacion).strftime('%H:%M') if consulta else '',
        'codigo_receta': receta.codigo_receta if receta else None,
        'url_atender': reverse('atender_consulta', kwargs={'codigo_cita': cita.codigo_cita}),
        'url_receta_pdf': reverse('receta_pdf', kwargs={'codigo_receta': receta.codigo_receta}) if receta else None,
    }

    if triaje:
        item.update({
            'nivel_prioridad': triaje.nivel_prioridad,
            'nivel_prioridad_display': triaje.get_nivel_prioridad_display(),
            'puntaje_difuso': float(triaje.puntaje_difuso) if triaje.puntaje_difuso is not None else None,
            'alerta_diastolica': triaje.alerta_diastolica,
            'presion': f"{triaje.presion_sistolica}/{triaje.presion_diastolica}",
            'spo2': triaje.saturacion_oxigeno,
            'temperatura': float(triaje.temperatura),
        })
    else:
        item.update({
            'nivel_prioridad': None,
            'nivel_prioridad_display': 'Sin Triaje',
            'puntaje_difuso': None,
            'alerta_diastolica': False,
            'presion': None,
            'spo2': None,
            'temperatura': None,
        })
    return item


def _construir_payload_consulta(request):
    sede_actual = obtener_sede_activa(request)
    hoy = timezone.localdate()
    user = request.user
    es_admin = _es_admin(user)

    procesar_inasistencias_vencidas(
        user=user if not es_admin else None,
        sede=sede_actual if es_admin else None,
    )

    filtro_base = Q(fecha=hoy)
    if sede_actual:
        filtro_base &= (Q(centro_medico=sede_actual) | Q(consultorio__centro_medico=sede_actual))

    medico_filter_id = None
    if es_admin:
        raw_med = request.GET.get('medico_id', '').strip()
        if raw_med.isdigit():
            medico_filter_id = int(raw_med)
            filtro_base &= Q(medico_id=medico_filter_id)
    else:
        filtro_base &= Q(medico=user)

    orden_prioridad = Case(
        When(registro_triaje__nivel_prioridad=RegistroTriaje.NivelesPrioridad.URGENTE, then=Value(0)),
        When(registro_triaje__nivel_prioridad=RegistroTriaje.NivelesPrioridad.PREFERENTE, then=Value(1)),
        When(registro_triaje__nivel_prioridad=RegistroTriaje.NivelesPrioridad.NORMAL, then=Value(2)),
        default=Value(3),
        output_field=IntegerField(),
    )

    base_qs = (
        CitaMedica.objects.select_related(
            'paciente__persona',
            'medico__persona',
            'consultorio',
            'especialidad',
            'registro_triaje',
            'consulta_medica__receta_digital',
        )
        .filter(filtro_base)
    )

    en_atencion_qs = base_qs.filter(
        estado=CitaMedica.Estados.EN_ATENCION
    ).order_by(orden_prioridad, F('registro_triaje__puntaje_difuso').desc(nulls_last=True), 'fecha_confirmacion_llegada', 'hora_inicio')

    en_espera_qs = base_qs.filter(
        estado=CitaMedica.Estados.EN_ESPERA
    ).order_by(orden_prioridad, F('registro_triaje__puntaje_difuso').desc(nulls_last=True), 'fecha_confirmacion_llegada', 'hora_inicio', 'numero_ficha')

    atendidas_qs = base_qs.filter(
        estado=CitaMedica.Estados.ATENDIDA
    ).order_by('-consulta_medica__fecha_actualizacion', '-hora_inicio')

    en_atencion = [_serializar_cita_consulta(c) for c in en_atencion_qs]
    en_espera = [_serializar_cita_consulta(c) for c in en_espera_qs]
    atendidas_hoy = [_serializar_cita_consulta(c) for c in atendidas_qs]

    urgentes = sum(1 for item in en_espera + en_atencion if item.get('nivel_prioridad') == RegistroTriaje.NivelesPrioridad.URGENTE)

    return {
        'sede_id': sede_actual.id if sede_actual else None,
        'sede_nombre': sede_actual.nombre if sede_actual else 'Centro Médico Escóbar',
        'fecha': hoy.strftime('%d/%m/%Y'),
        'hora_servidor': timezone.localtime(timezone.now()).strftime('%H:%M:%S'),
        'medico_filter_id': medico_filter_id,
        'en_atencion': en_atencion,
        'en_espera': en_espera,
        'atendidas_hoy': atendidas_hoy,
        'conteos': {
            'en_espera': len(en_espera),
            'urgentes': urgentes,
            'en_atencion': len(en_atencion),
            'atendidas_hoy': len(atendidas_hoy),
        },
    }


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
def consola_consulta(request):
    """Consola priorizada de Consulta Externa en tiempo real."""
    sede_actual = obtener_sede_activa(request)
    es_admin = _es_admin(request.user)
    payload = _construir_payload_consulta(request)

    medicos_sede = []
    if es_admin:
        filtro_med = Q(role=CustomUser.Roles.MEDICO, is_active=True)
        if sede_actual:
            filtro_med &= Q(centro_medico=sede_actual)
        medicos_sede = list(
            CustomUser.objects.select_related('persona').filter(filtro_med).order_by('persona__nombres', 'email')
        )

    return render(request, 'consulta/consola.html', {
        'sede_actual': sede_actual,
        'es_admin': es_admin,
        'medicos_sede': medicos_sede,
        'consulta_data': payload,
        'consulta_data_json': json.dumps(payload, ensure_ascii=False),
        'hoy': timezone.localdate(),
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
def api_cola_consulta(request):
    """API JSON de la cola priorizada de consulta externa."""
    payload = _construir_payload_consulta(request)
    return JsonResponse({
        'ok': True,
        'mensaje': 'Cola de consulta actualizada.',
        'data': payload,
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
def atender_consulta(request, codigo_cita):
    """
    Ficha clínica de atención médica ambulatoria (dos columnas).
    Realiza transición atómica a EN_ATENCION si el paciente está en espera o mediante pase directo auditado.
    """
    cita = get_object_or_404(
        CitaMedica.objects.select_related(
            'paciente__persona',
            'medico__persona',
            'consultorio__centro_medico',
            'centro_medico',
            'especialidad',
        ),
        codigo_cita=codigo_cita,
    )

    if not _puede_atender_cita(request.user, cita):
        return HttpResponseForbidden('No tiene autorización para atender esta cita médica.')

    if cita.estado in _ESTADOS_NO_ATENDIBLES:
        messages.error(request, f"La cita {cita.codigo_cita} no puede atenderse porque se encuentra en estado '{cita.get_estado_display()}'.")
        return redirect('consola_consulta')

    pase_directo = False
    if cita.estado in (
        CitaMedica.Estados.EN_ESPERA,
        CitaMedica.Estados.EN_ESPERA_TRIAJE,
        CitaMedica.Estados.PROGRAMADA,
    ):
        with transaction.atomic():
            cita_lock = CitaMedica.objects.select_for_update().get(pk=cita.pk)
            if cita_lock.estado in (
                CitaMedica.Estados.EN_ESPERA,
                CitaMedica.Estados.EN_ESPERA_TRIAJE,
                CitaMedica.Estados.PROGRAMADA,
            ):
                estado_previo = cita_lock.estado
                pase_directo = estado_previo in (
                    CitaMedica.Estados.EN_ESPERA_TRIAJE,
                    CitaMedica.Estados.PROGRAMADA,
                )
                cita_lock.estado = CitaMedica.Estados.EN_ATENCION
                if not cita_lock.fecha_confirmacion_llegada:
                    cita_lock.fecha_confirmacion_llegada = timezone.now()
                    cita_lock.save(update_fields=['estado', 'fecha_confirmacion_llegada', 'fecha_actualizacion'])
                else:
                    cita_lock.save(update_fields=['estado', 'fecha_actualizacion'])
                cita = cita_lock

                desc = (
                    f"Inicio de consulta por pase directo (omitido triaje) para Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita})."
                    if pase_directo
                    else f"Inicio de consulta médica para Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita})."
                )
                registrar_log_auditoria(
                    request=request,
                    accion=LogAuditoria.Acciones.MODIFICACION,
                    modulo='Consulta Externa',
                    descripcion=desc,
                    metadatos={
                        'codigo_cita': cita.codigo_cita,
                        'estado_anterior': estado_previo,
                        'nuevo_estado': cita.estado,
                        'pase_directo': pase_directo,
                    },
                )
                notificar_cita_en_sala_espera(cita, evento='consulta_iniciada')

    triaje = _obtener_relacion_segura(cita, 'registro_triaje')
    consulta = _obtener_relacion_segura(cita, 'consulta_medica')
    receta = _obtener_relacion_segura(consulta, 'receta_digital') if consulta else None
    detalles_receta = list(receta.detalles.all().order_by('orden', 'id')) if receta else []

    consultas_anteriores_qs = (
        ConsultaMedica.objects.select_related(
            'cita__especialidad',
            'cita__consultorio',
            'medico__persona',
            'receta_digital',
        )
        .prefetch_related('receta_digital__detalles')
        .filter(cita__paciente_id=cita.paciente_id, es_borrador=False)
        .exclude(cita_id=cita.id)
        .order_by('-fecha_atencion')[:12]
    )

    historial_cronologico = []
    for c_prev in consultas_anteriores_qs:
        r_prev = _obtener_relacion_segura(c_prev, 'receta_digital')
        m_persona = getattr(c_prev.medico, 'persona', None)
        med_nom = formatear_nombre_doctor(m_persona.get_nombre_completo() if m_persona else c_prev.medico.email)
        servicio_prev = c_prev.cita.especialidad.nombre if c_prev.cita.especialidad else (c_prev.cita.tipo_atencion or 'Consulta General')
        meds_prev = [
            {
                'medicamento': d.medicamento,
                'concentracion': d.concentracion,
                'dosis': d.dosis,
                'frecuencia': d.frecuencia,
                'duracion': d.duracion,
                'cantidad': d.cantidad,
            }
            for d in (r_prev.detalles.all() if r_prev else [])
        ]
        historial_cronologico.append({
            'id': c_prev.id,
            'fecha': timezone.localtime(c_prev.fecha_atencion).strftime('%d/%m/%Y'),
            'hora': timezone.localtime(c_prev.fecha_atencion).strftime('%H:%M'),
            'codigo_cita': c_prev.cita.codigo_cita,
            'servicio': servicio_prev,
            'medico': med_nom,
            'motivo': c_prev.motivo_consulta,
            'anamnesis': c_prev.anamnesis,
            'eva': c_prev.escala_dolor_eva,
            'examen_fisico': c_prev.examen_fisico,
            'diagnostico': c_prev.diagnostico,
            'indicaciones': c_prev.indicaciones,
            'codigo_receta': r_prev.codigo_receta if r_prev else None,
            'url_receta_pdf': reverse('receta_pdf', kwargs={'codigo_receta': r_prev.codigo_receta}) if r_prev else None,
            'medicamentos': meds_prev,
        })

    paciente_persona = getattr(cita.paciente, 'persona', None)
    edad = calcular_edad(paciente_persona.fecha_nacimiento) if (paciente_persona and paciente_persona.fecha_nacimiento) else None
    med_persona = getattr(cita.medico, 'persona', None)
    medico_nombre = formatear_nombre_doctor(med_persona.get_nombre_completo() if med_persona else cita.medico.email)
    servicio = cita.especialidad.nombre if cita.especialidad else (cita.tipo_atencion or 'Consulta General')
    solo_lectura = (cita.estado == CitaMedica.Estados.ATENDIDA)

    detalles_iniciales = [
        {
            'medicamento': d.medicamento,
            'concentracion': d.concentracion,
            'dosis': d.dosis,
            'frecuencia': d.frecuencia,
            'duracion': d.duracion,
            'cantidad': d.cantidad,
        }
        for d in detalles_receta
    ]

    sintomas_chips = [
        'Fiebre',
        'Cefalea',
        'Tos seca',
        'Odinofagia',
        'Disnea',
        'Dolor abdominal',
        'Náuseas / Vómitos',
        'Mareos',
        'Mialgias',
        'Fatiga',
    ]

    return render(request, 'consulta/atender.html', {
        'cita': cita,
        'paciente_persona': paciente_persona,
        'paciente_edad': edad,
        'medico_nombre': medico_nombre,
        'servicio': servicio,
        'triaje': triaje,
        'consulta': consulta,
        'receta': receta,
        'solo_lectura': solo_lectura,
        'pase_directo': pase_directo,
        'detalles_iniciales_json': json.dumps(detalles_iniciales, ensure_ascii=False),
        'historial_cronologico': historial_cronologico,
        'historial_cronologico_json': json.dumps(historial_cronologico, ensure_ascii=False),
        'sintomas_chips': sintomas_chips,
    })


def _validar_medicamentos(raw_meds):
    if raw_meds is None:
        return [], None
    if not isinstance(raw_meds, list):
        return None, 'La lista de medicamentos no tiene un formato válido.'

    limpios = []
    for idx, item in enumerate(raw_meds, start=1):
        if not isinstance(item, dict):
            return None, f'El medicamento en la fila {idx} tiene formato inválido.'
        medicamento = str(item.get('medicamento', '')).strip()
        if not medicamento:
            continue
        concentracion = str(item.get('concentracion', '')).strip()[:80]
        dosis = str(item.get('dosis', '')).strip()[:80]
        frecuencia = str(item.get('frecuencia', '')).strip()[:80]
        duracion = str(item.get('duracion', '')).strip()[:80]
        raw_cant = str(item.get('cantidad', '1')).strip()

        if not dosis:
            return None, f'Debe indicar la dosis para "{medicamento}" (fila {idx}).'
        if not frecuencia:
            return None, f'Debe indicar la frecuencia para "{medicamento}" (fila {idx}).'
        try:
            cantidad = int(raw_cant)
        except ValueError:
            return None, f'La cantidad de "{medicamento}" debe ser un número entero.'
        if cantidad < 1 or cantidad > 999:
            return None, f'La cantidad de "{medicamento}" debe estar entre 1 y 999.'

        limpios.append({
            'medicamento': medicamento[:150],
            'concentracion': concentracion,
            'dosis': dosis,
            'frecuencia': frecuencia,
            'duracion': duracion,
            'cantidad': cantidad,
        })
    return limpios, None


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
@require_POST
def api_guardar_consulta(request, codigo_cita):
    """
    Guarda la nota clínica y prescripción como borrador (es_borrador=True)
    o finaliza la atención médica (ATENDIDA), generando receta digital y notificando al paciente.
    """
    data = _parse_body(request)
    es_borrador = _parse_bool(data.get('es_borrador', False))

    motivo_consulta = str(data.get('motivo_consulta', '')).strip()
    anamnesis = str(data.get('anamnesis', '')).strip()
    examen_fisico = str(data.get('examen_fisico', '')).strip()
    diagnostico = str(data.get('diagnostico', '')).strip()
    indicaciones = str(data.get('indicaciones', '')).strip()
    observaciones = str(data.get('observaciones', '')).strip()
    indicaciones_receta = str(data.get('indicaciones_receta', '')).strip()

    raw_eva = str(data.get('escala_dolor_eva', '')).strip()
    escala_dolor_eva = None
    if raw_eva != '':
        try:
            escala_dolor_eva = int(raw_eva)
        except ValueError:
            return JsonResponse({'ok': False, 'mensaje': 'La escala de dolor EVA debe ser un número entero entre 1 y 10.'}, status=400)
        if escala_dolor_eva < 1 or escala_dolor_eva > 10:
            return JsonResponse({'ok': False, 'mensaje': 'La escala de dolor EVA debe estar entre 1 y 10.'}, status=400)

    if not es_borrador:
        if not motivo_consulta:
            return JsonResponse({'ok': False, 'mensaje': 'El motivo de consulta es obligatorio para finalizar la atención.'}, status=400)
        if not diagnostico:
            return JsonResponse({'ok': False, 'mensaje': 'El diagnóstico clínico es obligatorio para finalizar la atención.'}, status=400)

    raw_meds = data.get('medicamentos', [])
    if isinstance(raw_meds, str):
        try:
            raw_meds = json.loads(raw_meds)
        except ValueError:
            raw_meds = []

    medicamentos, err_meds = _validar_medicamentos(raw_meds)
    if err_meds:
        return JsonResponse({'ok': False, 'mensaje': err_meds}, status=400)

    with transaction.atomic():
        cita = get_object_or_404(
            CitaMedica.objects.select_for_update().select_related(
                'paciente__persona', 'medico__persona', 'consultorio', 'especialidad'
            ),
            codigo_cita=codigo_cita,
        )

        if not _puede_atender_cita(request.user, cita):
            return JsonResponse({'ok': False, 'mensaje': 'No tiene autorización para guardar esta consulta.'}, status=403)

        if cita.estado in _ESTADOS_NO_ATENDIBLES:
            return JsonResponse({
                'ok': False,
                'mensaje': f"No se puede registrar una consulta para una cita en estado '{cita.get_estado_display()}'.",
            }, status=400)

        consulta, creada = ConsultaMedica.objects.update_or_create(
            cita=cita,
            defaults={
                'medico': request.user if request.user.role == CustomUser.Roles.MEDICO else cita.medico,
                'motivo_consulta': motivo_consulta,
                'anamnesis': anamnesis,
                'escala_dolor_eva': escala_dolor_eva,
                'examen_fisico': examen_fisico,
                'diagnostico': diagnostico,
                'indicaciones': indicaciones,
                'observaciones': observaciones,
                'es_borrador': es_borrador,
            },
        )

        receta_obj = _obtener_relacion_segura(consulta, 'receta_digital')
        if medicamentos or indicaciones_receta:
            receta_obj, _ = RecetaDigital.objects.update_or_create(
                consulta=consulta,
                defaults={'indicaciones_generales': indicaciones_receta},
            )
            receta_obj.detalles.all().delete()
            DetalleReceta.objects.bulk_create([
                DetalleReceta(
                    receta=receta_obj,
                    orden=idx,
                    medicamento=m['medicamento'],
                    concentracion=m['concentracion'],
                    dosis=m['dosis'],
                    frecuencia=m['frecuencia'],
                    duracion=m['duracion'],
                    cantidad=m['cantidad'],
                )
                for idx, m in enumerate(medicamentos, start=1)
            ])
        elif receta_obj is not None:
            receta_obj.indicaciones_generales = ''
            receta_obj.save(update_fields=['indicaciones_generales'])
            receta_obj.detalles.all().delete()

        estado_anterior = cita.estado
        if not es_borrador:
            cita.estado = CitaMedica.Estados.ATENDIDA
            cita.save(update_fields=['estado', 'fecha_actualizacion'])
            notificar_consulta_finalizada(cita, receta=receta_obj if (medicamentos or indicaciones_receta) else None)
            notificar_cita_en_sala_espera(cita, evento='consulta_finalizada')
            desc_log = f"Finalización de consulta médica para Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita})."
            if receta_obj and (medicamentos or indicaciones_receta):
                desc_log += f" Receta emitida: {receta_obj.codigo_receta}."
            accion_log = LogAuditoria.Acciones.CREACION if creada else LogAuditoria.Acciones.MODIFICACION
        else:
            if cita.estado in (CitaMedica.Estados.EN_ESPERA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.PROGRAMADA):
                cita.estado = CitaMedica.Estados.EN_ATENCION
                cita.save(update_fields=['estado', 'fecha_actualizacion'])
                notificar_cita_en_sala_espera(cita, evento='consulta_iniciada')
            desc_log = f"Guardado de borrador clínico para Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita})."
            accion_log = LogAuditoria.Acciones.CREACION if creada else LogAuditoria.Acciones.MODIFICACION

        registrar_log_auditoria(
            request=request,
            accion=accion_log,
            modulo='Consulta Externa',
            descripcion=desc_log,
            metadatos={
                'codigo_cita': cita.codigo_cita,
                'estado_anterior': estado_anterior,
                'nuevo_estado': cita.estado,
                'es_borrador': es_borrador,
                'cantidad_medicamentos': len(medicamentos),
                'codigo_receta': receta_obj.codigo_receta if (receta_obj and (medicamentos or indicaciones_receta)) else None,
            },
        )

    tiene_receta_activa = bool(receta_obj and (medicamentos or indicaciones_receta))
    mensaje = (
        'Borrador clínico guardado correctamente.'
        if es_borrador
        else (
            f'Consulta finalizada y Receta Digital {receta_obj.codigo_receta} generada.'
            if tiene_receta_activa
            else 'Consulta médica finalizada correctamente.'
        )
    )

    return JsonResponse({
        'ok': True,
        'mensaje': mensaje,
        'data': {
            'codigo_cita': cita.codigo_cita,
            'estado': cita.estado,
            'es_borrador': es_borrador,
            'consulta_id': consulta.id,
            'codigo_receta': receta_obj.codigo_receta if tiene_receta_activa else None,
            'url_receta_pdf': reverse('receta_pdf', kwargs={'codigo_receta': receta_obj.codigo_receta}) if tiene_receta_activa else None,
            'url_consola': reverse('consola_consulta'),
        },
    })


@login_required
def receta_pdf_view(request, codigo_receta):
    """
    Descarga / visualización en línea de la Receta Digital en PDF.
    Acceso estricto: Admin/Superuser, Paciente titular, o Médico tratante/asignado.
    """
    receta = get_object_or_404(
        RecetaDigital.objects.select_related(
            'consulta__cita__paciente__persona',
            'consulta__cita__medico__persona',
            'consulta__medico__persona',
            'consulta__cita__consultorio__centro_medico',
            'consulta__cita__centro_medico',
            'consulta__cita__especialidad',
        ).prefetch_related('detalles'),
        codigo_receta=codigo_receta,
    )
    consulta = receta.consulta
    cita = consulta.cita
    user = request.user

    autorizado = (
        _es_admin(user)
        or user.id == cita.paciente_id
        or user.id == consulta.medico_id
        or user.id == cita.medico_id
    )
    if not autorizado:
        return HttpResponseForbidden('No tiene permiso para acceder a esta receta médica.')

    pdf_bytes = generar_receta_pdf(receta)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="receta_{receta.codigo_receta}.pdf"'
    return response
