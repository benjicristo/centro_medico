import json
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.auditoria.models import LogAuditoria
from apps.auditoria.services import registrar_log_auditoria
from apps.clinica.helpers import formatear_nombre_doctor, obtener_sede_activa
from apps.clinica.models import CitaMedica
from apps.clinica.realtime import notificar_cita_en_sala_espera
from apps.usuarios.decorators import requiere_roles
from apps.usuarios.models import CustomUser
from apps.usuarios.notifications import (
    notificar_paciente_en_sala,
    procesar_inasistencias_vencidas,
)

from .fuzzy_engine import calcular_edad, motor_mamdani
from .models import RegistroTriaje

_PRIORIDADES_VALIDAS = {
    RegistroTriaje.NivelesPrioridad.NORMAL,
    RegistroTriaje.NivelesPrioridad.PREFERENTE,
    RegistroTriaje.NivelesPrioridad.URGENTE,
}


def _obtener_triaje_seguro(cita):
    try:
        return cita.registro_triaje
    except (ObjectDoesNotExist, AttributeError):
        return None


def _parse_body(request):
    if request.content_type and 'application/json' in request.content_type and request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
            if isinstance(data, dict):
                return data
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


def _validar_signos_vitales(data):
    """
    Parsea y valida rangos clínicos de constantes vitales y antropometría opcional.
    Retorna `(valores_dict, error_str)`.
    """
    def parse_int(campo, etiqueta, minimo, maximo):
        raw = str(data.get(campo, '')).strip()
        if raw == '':
            return None, f'El campo "{etiqueta}" es obligatorio.'
        try:
            val = int(float(raw.replace(',', '.')))
            if float(raw.replace(',', '.')) != val:
                return None, f'"{etiqueta}" debe ser un número entero.'
        except ValueError:
            return None, f'"{etiqueta}" debe ser un valor numérico válido.'
        if val < minimo or val > maximo:
            return None, f'"{etiqueta}" debe estar entre {minimo} y {maximo}.'
        return val, None

    def parse_decimal(campo, etiqueta, minimo, maximo, obligatorio=True, decimales='0.1'):
        raw = str(data.get(campo, '')).strip().replace(',', '.')
        if raw == '':
            if obligatorio:
                return None, f'El campo "{etiqueta}" es obligatorio.'
            return None, None
        try:
            val = Decimal(raw).quantize(Decimal(decimales), rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError):
            return None, f'"{etiqueta}" debe ser un valor numérico válido.'
        if val < Decimal(str(minimo)) or val > Decimal(str(maximo)):
            return None, f'"{etiqueta}" debe estar entre {minimo} y {maximo}.'
        return val, None

    pas, err = parse_int('presion_sistolica', 'Presión Sistólica (mmHg)', 50, 260)
    if err:
        return None, err

    pad, err = parse_int('presion_diastolica', 'Presión Diastólica (mmHg)', 30, 180)
    if err:
        return None, err

    if pas <= pad:
        return None, 'La presión sistólica debe ser estrictamente mayor que la diastólica.'

    fc, err = parse_int('frecuencia_cardiaca', 'Frecuencia Cardíaca (lpm)', 30, 220)
    if err:
        return None, err

    fr, err = parse_int('frecuencia_respiratoria', 'Frecuencia Respiratoria (rpm)', 6, 60)
    if err:
        return None, err

    temp, err = parse_decimal('temperatura', 'Temperatura Corporal (°C)', '32.0', '43.0', obligatorio=True, decimales='0.1')
    if err:
        return None, err

    spo2, err = parse_int('saturacion_oxigeno', 'Saturación de Oxígeno SpO2 (%)', 50, 100)
    if err:
        return None, err

    peso, err = parse_decimal('peso_kg', 'Peso (kg)', '1.00', '350.00', obligatorio=False, decimales='0.01')
    if err:
        return None, err

    talla, err = parse_decimal('talla_cm', 'Talla (cm)', '30.00', '250.00', obligatorio=False, decimales='0.01')
    if err:
        return None, err

    imc = None
    if peso is not None and talla is not None and talla > 0:
        talla_m = talla / Decimal('100')
        imc = float((peso / (talla_m * talla_m)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))

    return {
        'presion_sistolica': pas,
        'presion_diastolica': pad,
        'frecuencia_cardiaca': fc,
        'frecuencia_respiratoria': fr,
        'temperatura': temp,
        'saturacion_oxigeno': spo2,
        'peso_kg': peso,
        'talla_cm': talla,
        'imc': imc,
    }, None


def _serializar_cita_triaje(cita):
    persona = getattr(cita.paciente, 'persona', None)
    paciente_nombre = persona.get_nombre_completo() if persona else cita.paciente.email
    documento = persona.get_documento_formateado() if persona else 'Sin documento'
    fecha_nac = persona.fecha_nacimiento if persona else None
    edad = calcular_edad(fecha_nac) if fecha_nac else None
    genero = persona.get_genero_display() if (persona and getattr(persona, 'genero', None)) else 'No especificado'

    med_persona = getattr(cita.medico, 'persona', None)
    medico_nombre = med_persona.get_nombre_completo() if med_persona else cita.medico.email
    servicio = cita.especialidad.nombre if cita.especialidad else (cita.tipo_atencion or 'Consulta General')
    consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio General'
    piso = f"Piso {cita.consultorio.piso}" if cita.consultorio else ''

    triaje = _obtener_triaje_seguro(cita)
    item = {
        'codigo_cita': cita.codigo_cita,
        'numero_ficha': cita.numero_ficha,
        'ficha_label': f"#{cita.numero_ficha:02d}",
        'paciente': paciente_nombre,
        'documento': documento,
        'edad': edad,
        'es_menor_edad': (edad is not None and edad < 18),
        'genero': genero,
        'servicio': servicio,
        'medico': formatear_nombre_doctor(medico_nombre),
        'consultorio': consultorio,
        'piso': piso,
        'fecha_iso': cita.fecha.isoformat(),
        'hora_inicio': cita.hora_inicio.strftime('%H:%M'),
        'hora_fin': cita.hora_fin.strftime('%H:%M') if cita.hora_fin else '',
        'hora_llegada': timezone.localtime(cita.fecha_confirmacion_llegada).strftime('%H:%M') if cita.fecha_confirmacion_llegada else '',
        'estado': cita.estado,
        'estado_display': cita.get_estado_display(),
        'tiene_triaje': bool(triaje),
        'puede_editar': cita.estado in (
            CitaMedica.Estados.EN_ESPERA_TRIAJE,
            CitaMedica.Estados.PROGRAMADA,
            CitaMedica.Estados.EN_ESPERA,
        ),
    }

    if triaje:
        item.update({
            'presion_sistolica': triaje.presion_sistolica,
            'presion_diastolica': triaje.presion_diastolica,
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
            'nivel_sugerido_motor': triaje.nivel_sugerido_motor,
            'prioridad_manual': triaje.prioridad_manual,
            'motivo_ajuste_manual': triaje.motivo_ajuste_manual,
            'alerta_diastolica': triaje.alerta_diastolica,
            'observaciones': triaje.observaciones,
            'hora_triaje': timezone.localtime(triaje.fecha_registro).strftime('%H:%M'),
            'es_menor_edad': triaje.es_menor_edad,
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
    return item


def _construir_payload_triaje(request):
    sede_actual = obtener_sede_activa(request)
    hoy = timezone.localdate()
    procesar_inasistencias_vencidas(sede=sede_actual)

    filtro_sede = (
        Q(centro_medico=sede_actual) | Q(consultorio__centro_medico=sede_actual)
        if sede_actual else Q()
    )

    citas_triaje_qs = (
        CitaMedica.objects.select_related(
            'paciente__persona',
            'medico__persona',
            'consultorio',
            'especialidad',
            'registro_triaje',
        )
        .filter(filtro_sede, fecha=hoy, estado=CitaMedica.Estados.EN_ESPERA_TRIAJE)
        .order_by('fecha_confirmacion_llegada', 'hora_inicio', 'numero_ficha')
    )

    realizados_qs = (
        CitaMedica.objects.select_related(
            'paciente__persona',
            'medico__persona',
            'consultorio',
            'especialidad',
            'registro_triaje',
        )
        .filter(filtro_sede, fecha=hoy, registro_triaje__isnull=False)
        .order_by('-registro_triaje__fecha_registro')
    )

    en_triaje = [_serializar_cita_triaje(c) for c in citas_triaje_qs]
    realizados_hoy = [_serializar_cita_triaje(c) for c in realizados_qs]

    urgentes = sum(1 for item in realizados_hoy if item.get('nivel_prioridad') == RegistroTriaje.NivelesPrioridad.URGENTE)
    preferentes = sum(1 for item in realizados_hoy if item.get('nivel_prioridad') == RegistroTriaje.NivelesPrioridad.PREFERENTE)
    normales = sum(1 for item in realizados_hoy if item.get('nivel_prioridad') == RegistroTriaje.NivelesPrioridad.NORMAL)

    return {
        'sede_nombre': sede_actual.nombre if sede_actual else 'Centro Médico Escóbar',
        'fecha': hoy.strftime('%d/%m/%Y'),
        'hora_servidor': timezone.localtime(timezone.now()).strftime('%H:%M:%S'),
        'en_triaje': en_triaje,
        'realizados_hoy': realizados_hoy,
        'conteos': {
            'en_triaje': len(en_triaje),
            'urgentes': urgentes,
            'preferentes': preferentes,
            'normales': normales,
            'realizados_hoy': len(realizados_hoy),
        },
    }


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.ENFERMERIA)
def estacion_triaje(request):
    """Vista principal de la Estación de Triaje en Enfermería."""
    sede_actual = obtener_sede_activa(request)
    payload = _construir_payload_triaje(request)
    return render(request, 'triaje/estacion.html', {
        'sede_actual': sede_actual,
        'triaje_data': payload,
        'triaje_data_json': json.dumps(payload, ensure_ascii=False),
        'hoy': timezone.localdate(),
        'editar_codigo': request.GET.get('editar', '').strip(),
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.ENFERMERIA)
def historial_triaje(request):
    """Historial paginado de evaluaciones de triaje con filtros y modal de ficha clínica."""
    sede_actual = obtener_sede_activa(request)
    hoy = timezone.localdate()

    qs = RegistroTriaje.objects.select_related(
        'cita__paciente__persona',
        'cita__medico__persona',
        'cita__consultorio',
        'cita__especialidad',
        'enfermero__persona',
    )
    if sede_actual:
        qs = qs.filter(Q(cita__centro_medico=sede_actual) | Q(cita__consultorio__centro_medico=sede_actual))

    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(
            Q(cita__codigo_cita__icontains=q)
            | Q(cita__paciente__email__icontains=q)
            | Q(cita__paciente__persona__nombres__icontains=q)
            | Q(cita__paciente__persona__apellido_paterno__icontains=q)
            | Q(cita__paciente__persona__apellido_materno__icontains=q)
            | Q(cita__paciente__persona__numero_documento__icontains=q)
        )

    prioridad = request.GET.get('prioridad', '').strip().upper()
    if prioridad in _PRIORIDADES_VALIDAS:
        qs = qs.filter(nivel_prioridad=prioridad)

    enfermero_id = request.GET.get('enfermero_id', '').strip()
    if enfermero_id.isdigit():
        qs = qs.filter(enfermero_id=int(enfermero_id))

    fecha_desde = request.GET.get('fecha_desde', '').strip()
    if fecha_desde:
        qs = qs.filter(fecha_registro__date__gte=fecha_desde)

    fecha_hasta = request.GET.get('fecha_hasta', '').strip()
    if fecha_hasta:
        qs = qs.filter(fecha_registro__date__lte=fecha_hasta)

    qs = qs.order_by('-fecha_registro')

    try:
        per_page = int(request.GET.get('per_page', 10))
        if per_page not in (10, 25, 50):
            per_page = 10
    except (ValueError, TypeError):
        per_page = 10

    paginator = Paginator(qs, per_page)
    page_obj = paginator.get_page(request.GET.get('page'))

    detalles_json = []
    for reg in page_obj.object_list:
        cita = reg.cita
        p_pac = getattr(cita.paciente, 'persona', None)
        p_enf = getattr(reg.enfermero, 'persona', None)
        p_med = getattr(cita.medico, 'persona', None)
        puede_editar = (
            cita.fecha == hoy
            and cita.estado in (CitaMedica.Estados.EN_ESPERA, CitaMedica.Estados.EN_ESPERA_TRIAJE)
        )
        fecha_loc = timezone.localtime(reg.fecha_registro)
        detalles_json.append({
            'id': reg.id,
            'codigo_cita': cita.codigo_cita,
            'ficha_label': f"#{cita.numero_ficha:02d}",
            'fecha': fecha_loc.strftime('%d/%m/%Y'),
            'hora': fecha_loc.strftime('%H:%M'),
            'paciente': p_pac.get_nombre_completo() if p_pac else cita.paciente.email,
            'documento': p_pac.get_documento_formateado() if p_pac else 'Sin documento',
            'edad': reg.edad_paciente,
            'es_menor_edad': reg.es_menor_edad,
            'enfermero': p_enf.get_nombre_completo() if p_enf else reg.enfermero.email,
            'medico': formatear_nombre_doctor(p_med.get_nombre_completo() if p_med else cita.medico.email),
            'servicio': cita.especialidad.nombre if cita.especialidad else (cita.tipo_atencion or 'Consulta General'),
            'consultorio': cita.consultorio.nombre if cita.consultorio else 'Consultorio General',
            'presion': f"{reg.presion_sistolica}/{reg.presion_diastolica}",
            'frecuencia_cardiaca': reg.frecuencia_cardiaca,
            'frecuencia_respiratoria': reg.frecuencia_respiratoria,
            'temperatura': float(reg.temperatura),
            'saturacion_oxigeno': reg.saturacion_oxigeno,
            'peso_kg': float(reg.peso_kg) if reg.peso_kg is not None else None,
            'talla_cm': float(reg.talla_cm) if reg.talla_cm is not None else None,
            'imc': reg.imc,
            'puntaje_difuso': float(reg.puntaje_difuso) if reg.puntaje_difuso is not None else None,
            'nivel_prioridad': reg.nivel_prioridad,
            'nivel_prioridad_display': reg.get_nivel_prioridad_display(),
            'nivel_sugerido_motor': reg.nivel_sugerido_motor,
            'prioridad_manual': reg.prioridad_manual,
            'alerta_diastolica': reg.alerta_diastolica,
            'motivo_ajuste_manual': reg.motivo_ajuste_manual,
            'observaciones': reg.observaciones,
            'estado_cita': cita.get_estado_display(),
            'puede_editar': puede_editar,
            'estado_signos': motor_mamdani.clasificar_signos(
                reg.presion_sistolica,
                reg.presion_diastolica,
                reg.frecuencia_cardiaca,
                reg.frecuencia_respiratoria,
                float(reg.temperatura),
                reg.saturacion_oxigeno,
                edad=reg.edad_paciente,
            ),
        })

    filtro_enf = Q(role__in=[CustomUser.Roles.ENFERMERIA, CustomUser.Roles.ADMIN], is_active=True, eliminado=False)
    if sede_actual:
        filtro_enf &= Q(persona__centro_medico=sede_actual)
    enfermeros = list(
        CustomUser.objects.select_related('persona').filter(filtro_enf).order_by('persona__nombres', 'email')
    )

    return render(request, 'triaje/historial.html', {
        'sede_actual': sede_actual,
        'page_obj': page_obj,
        'per_page': per_page,
        'enfermeros': enfermeros,
        'detalles_json': json.dumps(detalles_json, ensure_ascii=False),
        'filtros': {
            'q': q,
            'prioridad': prioridad,
            'enfermero_id': enfermero_id,
            'fecha_desde': fecha_desde,
            'fecha_hasta': fecha_hasta,
        },
        'hay_filtros': any([q, prioridad, enfermero_id, fecha_desde, fecha_hasta]),
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.ENFERMERIA)
def api_cola_triaje(request):
    """Retorna la cola actual de pacientes en espera de triaje y los registrados hoy."""
    payload = _construir_payload_triaje(request)
    return JsonResponse({
        'ok': True,
        'mensaje': 'Cola de triaje actualizada.',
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
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.ENFERMERIA)
def api_calendario_triaje(request):
    """
    Endpoint acotado por rango de fechas (máx. 45 días) para la vista FullCalendar
    en Cola de Triaje / Evaluados.
    """
    sede_actual = obtener_sede_activa(request)
    hoy = timezone.localdate()
    fecha_inicio = _parse_fecha_iso_param(request.GET.get('start'), hoy - timedelta(days=7))
    fecha_fin = _parse_fecha_iso_param(request.GET.get('end'), hoy + timedelta(days=7))
    if fecha_fin < fecha_inicio:
        fecha_fin = fecha_inicio
    if (fecha_fin - fecha_inicio).days > 45:
        fecha_fin = fecha_inicio + timedelta(days=45)

    filtro_sede = (
        Q(centro_medico=sede_actual) | Q(consultorio__centro_medico=sede_actual)
        if sede_actual else Q()
    )
    qs = (
        CitaMedica.objects.select_related(
            'paciente__persona',
            'medico__persona',
            'consultorio',
            'especialidad',
            'registro_triaje',
        )
        .filter(
            filtro_sede,
            fecha__gte=fecha_inicio,
            fecha__lte=fecha_fin,
        )
        .filter(Q(estado=CitaMedica.Estados.EN_ESPERA_TRIAJE) | Q(registro_triaje__isnull=False))
        .order_by('fecha', 'hora_inicio', 'numero_ficha')
    )

    eventos = []
    for cita in qs[:300]:
        item = _serializar_cita_triaje(cita)
        start_str = f"{item['fecha_iso']}T{item['hora_inicio']}:00"
        end_str = f"{item['fecha_iso']}T{item['hora_fin']}:00" if item['hora_fin'] else None
        prio = item.get('nivel_prioridad') if item.get('tiene_triaje') else 'PENDIENTE'
        titulo = f"{item['ficha_label']} · {item['paciente']}"
        evento = {
            'id': item['codigo_cita'],
            'title': titulo,
            'start': start_str,
            'extendedProps': {
                'triaje_item': item,
                'categoria': prio,
            },
        }
        if end_str:
            evento['end'] = end_str
        eventos.append(evento)

    return JsonResponse(eventos, safe=False)


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.ENFERMERIA)
@require_POST
def api_evaluar_triaje(request):
    """
    Evalúa en vivo (sin guardar en BD) las constantes vitales mediante MotorDifusoMamdani.
    """
    data = _parse_body(request)
    valores, error = _validar_signos_vitales(data)
    if error:
        return JsonResponse({'ok': False, 'mensaje': error, 'data': {}}, status=400)

    edad = None
    codigo_cita = str(data.get('codigo_cita', '')).strip()
    if codigo_cita:
        cita = CitaMedica.objects.select_related('paciente__persona').filter(codigo_cita=codigo_cita).first()
        if cita and hasattr(cita.paciente, 'persona') and cita.paciente.persona:
            edad = calcular_edad(cita.paciente.persona.fecha_nacimiento)
    elif str(data.get('edad', '')).strip().isdigit():
        edad = int(str(data.get('edad')).strip())

    resultado = motor_mamdani.evaluar(
        presion_sistolica=valores['presion_sistolica'],
        presion_diastolica=valores['presion_diastolica'],
        frecuencia_cardiaca=valores['frecuencia_cardiaca'],
        frecuencia_respiratoria=valores['frecuencia_respiratoria'],
        temperatura=valores['temperatura'],
        saturacion_oxigeno=valores['saturacion_oxigeno'],
        edad=edad,
    )
    resultado['imc'] = valores['imc']
    resultado['edad'] = edad

    return JsonResponse({
        'ok': True,
        'mensaje': 'Evaluación difusa completada.',
        'data': resultado,
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.ENFERMERIA)
@require_POST
@transaction.atomic
def api_registrar_triaje(request, codigo_cita):
    """
    Registra (o actualiza) el triaje de una cita, calcula la prioridad clínica con
    MotorDifusoMamdani (o manual en < 18 años / ajuste justificado en adultos),
    transiciona la cita a EN_ESPERA y emite actualización en tiempo real vía WebSockets.
    """
    data = _parse_body(request)
    valores, error = _validar_signos_vitales(data)
    if error:
        return JsonResponse({'ok': False, 'mensaje': error, 'data': {}}, status=400)

    cita = get_object_or_404(
        CitaMedica.objects.select_for_update().select_related(
            'paciente__persona', 'medico__persona', 'consultorio'
        ),
        codigo_cita=codigo_cita,
    )

    sede_actual = obtener_sede_activa(request)
    sede_cita_id = cita.centro_medico_id or (cita.consultorio.centro_medico_id if cita.consultorio else None)
    if sede_actual and sede_cita_id and sede_cita_id != sede_actual.id:
        return JsonResponse({'ok': False, 'mensaje': 'La ficha seleccionada pertenece a otra sede.', 'data': {}}, status=403)

    if cita.estado not in (
        CitaMedica.Estados.EN_ESPERA_TRIAJE,
        CitaMedica.Estados.PROGRAMADA,
        CitaMedica.Estados.EN_ESPERA,
    ):
        return JsonResponse({
            'ok': False,
            'mensaje': f'No se puede registrar triaje para una cita en estado {cita.get_estado_display()}.',
            'data': {},
        }, status=400)

    persona = getattr(cita.paciente, 'persona', None)
    edad = calcular_edad(persona.fecha_nacimiento) if (persona and persona.fecha_nacimiento) else None
    es_menor = (edad is not None and edad < 18)

    nivel_manual = str(data.get('nivel_prioridad_manual', '')).strip().upper()
    usar_manual = str(data.get('usar_prioridad_manual', '')).strip().lower() in ('1', 'true', 'yes', 'on', 'si', 'sí')
    motivo_ajuste = str(data.get('motivo_ajuste_manual', '')).strip()[:255]
    observaciones = str(data.get('observaciones', '')).strip()

    if es_menor:
        if nivel_manual not in _PRIORIDADES_VALIDAS:
            return JsonResponse({
                'ok': False,
                'mensaje': 'Para pacientes menores de 18 años debe seleccionar manualmente la prioridad (Normal, Preferente o Urgente).',
                'data': {},
            }, status=400)
        puntaje_difuso = None
        nivel_sugerido = None
        nivel_final = nivel_manual
        prioridad_manual = True
        alerta_diastolica = False
    else:
        resultado = motor_mamdani.evaluar(
            presion_sistolica=valores['presion_sistolica'],
            presion_diastolica=valores['presion_diastolica'],
            frecuencia_cardiaca=valores['frecuencia_cardiaca'],
            frecuencia_respiratoria=valores['frecuencia_respiratoria'],
            temperatura=valores['temperatura'],
            saturacion_oxigeno=valores['saturacion_oxigeno'],
            edad=edad,
        )
        puntaje_difuso = Decimal(str(resultado['puntaje_difuso'])).quantize(Decimal('0.01'))
        nivel_sugerido = resultado['nivel_sugerido_motor']
        alerta_diastolica = bool(resultado['alerta_diastolica'])

        if usar_manual and nivel_manual in _PRIORIDADES_VALIDAS and nivel_manual != nivel_sugerido:
            if not motivo_ajuste:
                return JsonResponse({
                    'ok': False,
                    'mensaje': 'Debe indicar una breve justificación clínica al modificar manualmente la prioridad sugerida por el motor.',
                    'data': {},
                }, status=400)
            nivel_final = nivel_manual
            prioridad_manual = True
        else:
            nivel_final = nivel_sugerido
            prioridad_manual = False
            motivo_ajuste = ''

    triaje, creado = RegistroTriaje.objects.update_or_create(
        cita=cita,
        defaults={
            'enfermero': request.user,
            'presion_sistolica': valores['presion_sistolica'],
            'presion_diastolica': valores['presion_diastolica'],
            'frecuencia_cardiaca': valores['frecuencia_cardiaca'],
            'frecuencia_respiratoria': valores['frecuencia_respiratoria'],
            'temperatura': valores['temperatura'],
            'saturacion_oxigeno': valores['saturacion_oxigeno'],
            'peso_kg': valores['peso_kg'],
            'talla_cm': valores['talla_cm'],
            'edad_paciente': edad,
            'es_menor_edad': es_menor,
            'prioridad_manual': prioridad_manual,
            'alerta_diastolica': alerta_diastolica,
            'puntaje_difuso': puntaje_difuso,
            'nivel_sugerido_motor': nivel_sugerido,
            'nivel_prioridad': nivel_final,
            'motivo_ajuste_manual': motivo_ajuste,
            'observaciones': observaciones,
        },
    )

    cita.estado = CitaMedica.Estados.EN_ESPERA
    campos = ['estado', 'fecha_actualizacion']
    if not cita.fecha_confirmacion_llegada:
        cita.fecha_confirmacion_llegada = timezone.now()
        campos.append('fecha_confirmacion_llegada')
    cita.save(update_fields=campos)

    registrar_log_auditoria(
        request,
        accion=LogAuditoria.Acciones.CREACION if creado else LogAuditoria.Acciones.MODIFICACION,
        modulo='Triaje en Enfermería',
        descripcion=(
            f"{'Registró' if creado else 'Actualizó'} triaje de Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita}) "
            f"- Prioridad: {triaje.get_nivel_prioridad_display()}"
            f"{f' (z*={triaje.puntaje_difuso})' if triaje.puntaje_difuso is not None else ' (Manual <18 años)'}"
        ),
        metadatos={
            'codigo_cita': cita.codigo_cita,
            'nivel_prioridad': triaje.nivel_prioridad,
            'nivel_sugerido_motor': triaje.nivel_sugerido_motor,
            'puntaje_difuso': float(triaje.puntaje_difuso) if triaje.puntaje_difuso is not None else None,
            'alerta_diastolica': triaje.alerta_diastolica,
            'es_menor_edad': triaje.es_menor_edad,
            'prioridad_manual': triaje.prioridad_manual,
            'motivo_ajuste_manual': triaje.motivo_ajuste_manual,
        },
    )

    notificar_paciente_en_sala(cita)
    notificar_cita_en_sala_espera(cita, evento='triaje_completado')

    z_txt = f" (z* = {triaje.puntaje_difuso})" if triaje.puntaje_difuso is not None else " (Clasificación Manual)"
    return JsonResponse({
        'ok': True,
        'mensaje': (
            f"Triaje guardado para Ficha #{cita.numero_ficha:02d}: "
            f"{triaje.get_nivel_prioridad_display()}{z_txt}. Enviada a Consulta Externa."
        ),
        'data': _construir_payload_triaje(request),
    })
