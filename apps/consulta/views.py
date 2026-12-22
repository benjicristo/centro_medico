import json
import re
from datetime import date, timedelta
from urllib.parse import unquote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.core.paginator import Paginator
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
from apps.triaje.fuzzy_engine import calcular_edad, motor_mamdani
from apps.triaje.models import RegistroTriaje
from apps.usuarios.decorators import requiere_roles
from apps.usuarios.models import CustomUser
from apps.usuarios.notifications import (
    notificar_consulta_finalizada,
    procesar_inasistencias_vencidas,
)

from .models import ConsultaMedica, DetalleReceta, RecetaDigital
from .pdf_service import _resolver_firma_bytes, generar_receta_pdf

_DIAS_SEMANA_CORTOS = ('Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom')
_MESES_CORTOS = ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic')

_THEME_COLORS = {
    'teal': '#0f766e', 'blue': '#1d4ed8', 'rose': '#e11d48',
    'purple': '#7c3aed', 'green': '#16a34a', 'orange': '#ea580c',
    'yellow': '#ca8a04', 'slate': '#475569', 'indigo': '#4f46e5',
    'red': '#dc2626', 'cyan': '#0891b2', 'emerald': '#059669',
    'violet': '#6d28d9', 'brown': '#78350f', 'pink': '#db2777',
}


def _formatear_fecha_clinica(dt_local, hoy=None):
    """Formatea una fecha/hora localizada de manera legible para el médico sin depender de locale del SO."""
    if not dt_local:
        return ''
    hoy_ref = hoy or timezone.localdate()
    f = dt_local.date()
    dia_sem = _DIAS_SEMANA_CORTOS[f.weekday()]
    mes = _MESES_CORTOS[f.month - 1]
    hora = dt_local.strftime('%H:%M')
    if f == hoy_ref:
        return f"Hoy · {dia_sem} {f.day} {mes} · {hora}"
    if f == hoy_ref - timedelta(days=1):
        return f"Ayer · {dia_sem} {f.day} {mes} · {hora}"
    if f.year == hoy_ref.year:
        return f"{dia_sem} {f.day} {mes} · {hora}"
    return f"{dia_sem} {f.day} {mes} {f.year} · {hora}"


def _resolver_color_tema_request(request):
    """Obtiene el color hex activo del tema del usuario desde las cookies de apariencia."""
    theme = (request.COOKIES.get('cm-theme') or 'teal').strip().lower()
    if theme == 'custom':
        custom_color = unquote(request.COOKIES.get('cm-custom-color') or '').strip()
        if re.match(r'^#[0-9a-fA-F]{6}$', custom_color):
            return custom_color
    return _THEME_COLORS.get(theme, '#0f766e')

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


def _serializar_resumen_triaje(triaje):
    if not triaje:
        return None
    return {
        'presion': f"{triaje.presion_sistolica}/{triaje.presion_diastolica}",
        'frecuencia_cardiaca': triaje.frecuencia_cardiaca,
        'frecuencia_respiratoria': triaje.frecuencia_respiratoria,
        'temperatura': float(triaje.temperatura),
        'saturacion_oxigeno': triaje.saturacion_oxigeno,
        'peso_kg': float(triaje.peso_kg) if triaje.peso_kg is not None else None,
        'talla_cm': float(triaje.talla_cm) if triaje.talla_cm is not None else None,
        'imc': triaje.imc,
        'puntaje_difuso': float(triaje.puntaje_difuso) if triaje.puntaje_difuso is not None else None,
        'nivel_prioridad': triaje.nivel_prioridad,
        'nivel_prioridad_display': triaje.get_nivel_prioridad_display(),
        'alerta_diastolica': triaje.alerta_diastolica,
        'estado_signos': motor_mamdani.clasificar_signos(
            triaje.presion_sistolica,
            triaje.presion_diastolica,
            triaje.frecuencia_cardiaca,
            triaje.frecuencia_respiratoria,
            float(triaje.temperatura),
            triaje.saturacion_oxigeno,
            edad=triaje.edad_paciente,
        ),
    }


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
        'fecha_iso': cita.fecha.isoformat(),
        'hora_inicio': cita.hora_inicio.strftime('%H:%M'),
        'hora_fin': cita.hora_fin.strftime('%H:%M') if cita.hora_fin else '',
        'hora_llegada': timezone.localtime(cita.fecha_confirmacion_llegada).strftime('%H:%M') if cita.fecha_confirmacion_llegada else '',
        'motivo_consulta': (cita.motivo_consulta or '')[:260],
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
            'frecuencia_cardiaca': triaje.frecuencia_cardiaca,
            'frecuencia_respiratoria': triaje.frecuencia_respiratoria,
            'spo2': triaje.saturacion_oxigeno,
            'temperatura': float(triaje.temperatura),
            'peso_kg': float(triaje.peso_kg) if triaje.peso_kg is not None else None,
            'talla_cm': float(triaje.talla_cm) if triaje.talla_cm is not None else None,
            'imc': triaje.imc,
            'estado_signos': motor_mamdani.clasificar_signos(
                triaje.presion_sistolica,
                triaje.presion_diastolica,
                triaje.frecuencia_cardiaca,
                triaje.frecuencia_respiratoria,
                float(triaje.temperatura),
                triaje.saturacion_oxigeno,
                edad=triaje.edad_paciente,
            ),
        })
    else:
        item.update({
            'nivel_prioridad': None,
            'nivel_prioridad_display': 'Sin Triaje',
            'puntaje_difuso': None,
            'alerta_diastolica': False,
            'presion': None,
            'frecuencia_cardiaca': None,
            'frecuencia_respiratoria': None,
            'spo2': None,
            'temperatura': None,
            'peso_kg': None,
            'talla_cm': None,
            'imc': None,
            'estado_signos': None,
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
        filtro_med = Q(role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False)
        if sede_actual:
            filtro_med &= Q(persona__centro_medico=sede_actual)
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
def historial_consulta(request):
    """Historial paginado de consultas externas (finalizadas y borradores) con modal de detalle y Receta PDF."""
    sede_actual = obtener_sede_activa(request)
    user = request.user
    es_admin = _es_admin(user)

    qs = (
        ConsultaMedica.objects.select_related(
            'cita__paciente__persona',
            'cita__medico__persona',
            'cita__consultorio',
            'cita__especialidad',
            'cita__registro_triaje',
            'medico__persona',
            'receta_digital',
        )
        .prefetch_related('receta_digital__detalles')
    )
    if sede_actual:
        qs = qs.filter(Q(cita__centro_medico=sede_actual) | Q(cita__consultorio__centro_medico=sede_actual))

    medico_id = request.GET.get('medico_id', '').strip()
    if es_admin:
        if medico_id.isdigit():
            qs = qs.filter(medico_id=int(medico_id))
    else:
        qs = qs.filter(medico=user)

    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(
            Q(cita__codigo_cita__icontains=q)
            | Q(diagnostico__icontains=q)
            | Q(motivo_consulta__icontains=q)
            | Q(cita__paciente__email__icontains=q)
            | Q(cita__paciente__persona__nombres__icontains=q)
            | Q(cita__paciente__persona__apellido_paterno__icontains=q)
            | Q(cita__paciente__persona__apellido_materno__icontains=q)
            | Q(cita__paciente__persona__numero_documento__icontains=q)
        )

    estado_filter = request.GET.get('estado', '').strip().upper()
    if estado_filter == 'FINALIZADA':
        qs = qs.filter(es_borrador=False)
    elif estado_filter == 'BORRADOR':
        qs = qs.filter(es_borrador=True)

    fecha_desde = request.GET.get('fecha_desde', '').strip()
    if fecha_desde:
        qs = qs.filter(fecha_atencion__date__gte=fecha_desde)

    fecha_hasta = request.GET.get('fecha_hasta', '').strip()
    if fecha_hasta:
        qs = qs.filter(fecha_atencion__date__lte=fecha_hasta)

    qs = qs.order_by('-fecha_actualizacion')

    try:
        per_page = int(request.GET.get('per_page', 10))
        if per_page not in (10, 25, 50):
            per_page = 10
    except (ValueError, TypeError):
        per_page = 10

    paginator = Paginator(qs, per_page)
    page_obj = paginator.get_page(request.GET.get('page'))

    detalles_json = []
    for cons in page_obj.object_list:
        cita = cons.cita
        p_pac = getattr(cita.paciente, 'persona', None)
        p_med = getattr(cons.medico, 'persona', None)
        receta = _obtener_relacion_segura(cons, 'receta_digital')
        fecha_loc = timezone.localtime(cons.fecha_actualizacion)
        meds = [
            {
                'medicamento': d.medicamento,
                'concentracion': d.concentracion,
                'dosis': d.dosis,
                'frecuencia': d.frecuencia,
                'duracion': d.duracion,
                'cantidad': d.cantidad,
            }
            for d in (receta.detalles.all() if receta else [])
        ]
        detalles_json.append({
            'id': cons.id,
            'codigo_cita': cita.codigo_cita,
            'ficha_label': f"#{cita.numero_ficha:02d}",
            'fecha': fecha_loc.strftime('%d/%m/%Y'),
            'hora': fecha_loc.strftime('%H:%M'),
            'paciente': p_pac.get_nombre_completo() if p_pac else cita.paciente.email,
            'documento': p_pac.get_documento_formateado() if p_pac else 'Sin documento',
            'medico': formatear_nombre_doctor(p_med.get_nombre_completo() if p_med else cons.medico.email),
            'servicio': cita.especialidad.nombre if cita.especialidad else (cita.tipo_atencion or 'Consulta General'),
            'consultorio': cita.consultorio.nombre if cita.consultorio else 'Consultorio General',
            'es_borrador': cons.es_borrador,
            'motivo': cons.motivo_consulta,
            'anamnesis': cons.anamnesis,
            'eva': cons.escala_dolor_eva,
            'examen_fisico': cons.examen_fisico,
            'diagnostico': cons.diagnostico,
            'indicaciones': cons.indicaciones,
            'observaciones': cons.observaciones,
            'codigo_receta': receta.codigo_receta if receta else None,
            'url_receta_pdf': reverse('receta_pdf', kwargs={'codigo_receta': receta.codigo_receta}) if receta else None,
            'url_atender': reverse('atender_consulta', kwargs={'codigo_cita': cita.codigo_cita}),
            'medicamentos': meds,
            'triaje': _serializar_resumen_triaje(_obtener_relacion_segura(cita, 'registro_triaje')),
        })

    medicos_sede = []
    if es_admin:
        filtro_med = Q(role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False)
        if sede_actual:
            filtro_med &= Q(persona__centro_medico=sede_actual)
        medicos_sede = list(
            CustomUser.objects.select_related('persona').filter(filtro_med).order_by('persona__nombres', 'email')
        )

    return render(request, 'consulta/historial.html', {
        'sede_actual': sede_actual,
        'es_admin': es_admin,
        'medicos_sede': medicos_sede,
        'page_obj': page_obj,
        'per_page': per_page,
        'detalles_json': json.dumps(detalles_json, ensure_ascii=False),
        'filtros': {
            'q': q,
            'medico_id': medico_id,
            'estado': estado_filter,
            'fecha_desde': fecha_desde,
            'fecha_hasta': fecha_hasta,
        },
        'hay_filtros': any([q, medico_id, estado_filter, fecha_desde, fecha_hasta]),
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


def _parse_fecha_iso_param(raw_val, default_date):
    txt = str(raw_val or '').strip()[:10]
    if not txt:
        return default_date
    try:
        return date.fromisoformat(txt)
    except ValueError:
        return default_date


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
def api_calendario_consulta(request):
    """
    Endpoint acotado por rango de fechas (máx. 370 días para Día/Semana/Mes/Año)
    para la vista FullCalendar de Consulta Externa.
    """
    sede_actual = obtener_sede_activa(request)
    hoy = timezone.localdate()
    user = request.user
    es_admin = _es_admin(user)

    fecha_inicio = _parse_fecha_iso_param(request.GET.get('start'), hoy - timedelta(days=7))
    fecha_fin = _parse_fecha_iso_param(request.GET.get('end'), hoy + timedelta(days=7))
    if fecha_fin < fecha_inicio:
        fecha_fin = fecha_inicio
    if (fecha_fin - fecha_inicio).days > 370:
        fecha_fin = fecha_inicio + timedelta(days=370)

    filtro_base = Q(
        fecha__gte=fecha_inicio,
        fecha__lte=fecha_fin,
        estado__in=[
            CitaMedica.Estados.EN_ESPERA,
            CitaMedica.Estados.EN_ATENCION,
            CitaMedica.Estados.ATENDIDA,
        ],
    )
    if sede_actual:
        filtro_base &= (Q(centro_medico=sede_actual) | Q(consultorio__centro_medico=sede_actual))

    if es_admin:
        raw_med = request.GET.get('medico_id', '').strip()
        if raw_med.isdigit():
            filtro_base &= Q(medico_id=int(raw_med))
    else:
        filtro_base &= Q(medico=user)

    qs = (
        CitaMedica.objects.select_related(
            'paciente__persona',
            'medico__persona',
            'consultorio',
            'especialidad',
            'registro_triaje',
            'consulta_medica__receta_digital',
        )
        .filter(filtro_base)
        .order_by('fecha', 'hora_inicio', 'numero_ficha')
    )

    eventos = []
    for cita in qs[:500]:
        item = _serializar_cita_consulta(cita)
        start_str = f"{item['fecha_iso']}T{item['hora_inicio']}:00"
        end_str = f"{item['fecha_iso']}T{item['hora_fin']}:00" if item['hora_fin'] else None

        prio = item.get('nivel_prioridad') or 'SIN_TRIAJE'
        if item['tiene_borrador']:
            categoria = 'BORRADOR'
        elif item['estado'] == CitaMedica.Estados.EN_ATENCION:
            categoria = 'EN_ATENCION'
        elif item['estado'] == CitaMedica.Estados.ATENDIDA:
            categoria = 'ATENDIDA'
        elif prio == RegistroTriaje.NivelesPrioridad.URGENTE:
            categoria = 'URGENTE'
        elif prio == RegistroTriaje.NivelesPrioridad.PREFERENTE:
            categoria = 'PREFERENTE'
        else:
            categoria = 'NORMAL'

        evento = {
            'id': item['codigo_cita'],
            'title': f"{item['ficha_label']} · {item['paciente']}",
            'start': start_str,
            'extendedProps': {
                'consulta_item': item,
                'categoria': categoria,
                'prioridad_color': prio,
            },
        }
        if end_str:
            evento['end'] = end_str
        eventos.append(evento)

    return JsonResponse(eventos, safe=False)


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

    hoy = timezone.localdate()
    consultas_anteriores_qs = (
        ConsultaMedica.objects.select_related(
            'cita__especialidad',
            'cita__consultorio',
            'cita__registro_triaje',
            'medico__persona',
            'receta_digital',
        )
        .prefetch_related('receta_digital__detalles')
        .filter(
            Q(cita__paciente_id=cita.paciente_id)
            & (Q(es_borrador=False) | Q(cita_id=cita.id) | Q(cita__estado=CitaMedica.Estados.EN_ATENCION))
        )
        .order_by('-fecha_atencion')[:30]
    )

    historial_cronologico = []
    tiene_actual_en_historial = False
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
        dt_loc = timezone.localtime(c_prev.fecha_atencion)
        es_actual = (c_prev.cita_id == cita.id)
        if es_actual:
            tiene_actual_en_historial = True
        historial_cronologico.append({
            'id': c_prev.id,
            'fecha': dt_loc.strftime('%d/%m/%Y'),
            'hora': dt_loc.strftime('%H:%M'),
            'fecha_humana': _formatear_fecha_clinica(dt_loc, hoy),
            'ficha_label': f"#{c_prev.cita.numero_ficha:02d}",
            'codigo_cita': c_prev.cita.codigo_cita,
            'servicio': servicio_prev,
            'medico': med_nom,
            'motivo': c_prev.motivo_consulta,
            'anamnesis': c_prev.anamnesis,
            'eva': c_prev.escala_dolor_eva,
            'examen_fisico': c_prev.examen_fisico,
            'diagnostico': c_prev.diagnostico,
            'indicaciones': c_prev.indicaciones,
            'es_actual': es_actual,
            'es_borrador': bool(c_prev.es_borrador),
            'es_en_curso': (c_prev.cita.estado == CitaMedica.Estados.EN_ATENCION),
            'tiene_receta': bool(r_prev),
            'codigo_receta': r_prev.codigo_receta if r_prev else None,
            'url_receta_pdf': reverse('receta_pdf', kwargs={'codigo_receta': r_prev.codigo_receta}) if r_prev else None,
            'url_atender': reverse('atender_consulta', kwargs={'codigo_cita': c_prev.cita.codigo_cita}),
            'medicamentos': meds_prev,
            'triaje': _serializar_resumen_triaje(_obtener_relacion_segura(c_prev.cita, 'registro_triaje')),
        })

    paciente_persona = getattr(cita.paciente, 'persona', None)
    edad = calcular_edad(paciente_persona.fecha_nacimiento) if (paciente_persona and paciente_persona.fecha_nacimiento) else None
    med_persona = getattr(cita.medico, 'persona', None)
    medico_nombre = formatear_nombre_doctor(med_persona.get_nombre_completo() if med_persona else cita.medico.email)
    servicio = cita.especialidad.nombre if cita.especialidad else (cita.tipo_atencion or 'Consulta General')
    solo_lectura = (cita.estado == CitaMedica.Estados.ATENDIDA)

    if not tiene_actual_en_historial:
        ahora_loc = timezone.localtime(timezone.now())
        historial_cronologico.insert(0, {
            'id': None,
            'fecha': ahora_loc.strftime('%d/%m/%Y'),
            'hora': ahora_loc.strftime('%H:%M'),
            'fecha_humana': _formatear_fecha_clinica(ahora_loc, hoy),
            'ficha_label': f"#{cita.numero_ficha:02d}",
            'codigo_cita': cita.codigo_cita,
            'servicio': servicio,
            'medico': medico_nombre,
            'motivo': '',
            'anamnesis': '',
            'eva': None,
            'examen_fisico': '',
            'diagnostico': 'Consulta en curso (sin guardar aún)',
            'indicaciones': '',
            'es_actual': True,
            'es_borrador': True,
            'es_en_curso': (cita.estado == CitaMedica.Estados.EN_ATENCION),
            'tiene_receta': False,
            'codigo_receta': None,
            'url_receta_pdf': None,
            'url_atender': None,
            'medicamentos': [],
            'triaje': None,
        })

    medico_obj_firma = getattr((consulta.medico if consulta else cita.medico), 'persona', None)
    medico_tiene_firma = bool(_resolver_firma_bytes(getattr(medico_obj_firma, 'firma_digital', None)))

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
        'medico_tiene_firma': medico_tiene_firma,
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

    theme_color = _resolver_color_tema_request(request)
    raw_firma = (request.GET.get('firma') or '').strip().lower()
    incluir_firma = raw_firma not in ('0', 'false', 'no', 'off')

    pdf_bytes = generar_receta_pdf(receta, theme_color=theme_color, incluir_firma=incluir_firma)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="receta_{receta.codigo_receta}.pdf"'
    return response
