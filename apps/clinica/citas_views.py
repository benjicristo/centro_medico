import json
import re
import uuid
import hmac
import io
import base64
from collections import defaultdict
from datetime import datetime, date, time, timedelta

try:
    import qrcode
except ImportError:
    qrcode = None

from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.utils import timezone
from django.db import transaction
from django.db.models import Q, Count, Max, Prefetch
from django.db.models.functions import Coalesce
from django.core.exceptions import ObjectDoesNotExist
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.conf import settings

from apps.usuarios.models import CustomUser, Persona
from apps.usuarios.decorators import requiere_roles
from apps.usuarios.notifications import (
    notificar_cita_cancelada,
    notificar_cita_emitida,
    notificar_paciente_en_sala,
    notificar_paciente_en_triaje,
    notificar_paciente_llamado,
    procesar_inasistencias_vencidas,
)
from apps.auditoria.services import registrar_log_auditoria
from apps.auditoria.models import LogAuditoria
from apps.usuarios.email_service import enviar_ticket_cita_email, enviar_correo_verificacion

from .models import (
    CentroMedico, Consultorio, HorarioMedico, HorarioNoDisponible,
    TicketConfig, CitaMedica, Especialidad, MedicoEspecialidad
)
from .helpers import obtener_sede_activa, obtener_host_qr, obtener_url_qr, generar_ticket_png, formatear_nombre_doctor
from .realtime import notificar_cita_en_sala_espera


def _filtro_sede_citas(sede):
    """Retorna el filtro Q de citas pertenecientes a una sede médica."""
    if not sede:
        return Q()
    return Q(centro_medico=sede) | Q(consultorio__centro_medico=sede)


def _filtrar_pacientes_sede(qs, sede):
    """Filtra pacientes adscritos a la sede activa o con citas registradas en ella."""
    if not sede:
        return qs
    pacientes_con_citas_sede = CitaMedica.objects.filter(_filtro_sede_citas(sede)).values('paciente_id')
    return qs.filter(Q(persona__centro_medico=sede) | Q(id__in=pacientes_con_citas_sede))


def _medicos_activos_sede(sede):
    """Retorna el queryset de médicos activos vinculados a la sede o con horarios en ella."""
    qs = CustomUser.objects.filter(role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False).select_related('persona')
    if sede:
        qs = qs.filter(
            Q(persona__centro_medico=sede) | Q(horarios_atencion__consultorio__centro_medico=sede)
        ).distinct()
    return qs


def formatear_dias_semana_cns(dias_list):
    """Retorna abreviatura estilo CNS Sucre: L-M-M-J-V"""
    abrev = {0: 'L', 1: 'M', 2: 'M', 3: 'J', 4: 'V', 5: 'S', 6: 'D'}
    dias_ordenados = sorted(set(dias_list))
    if not dias_ordenados:
        return "L-V"
    return "-".join(abrev[d] for d in dias_ordenados)


def limpiar_servicio_nombre(t):
    """Normaliza nombres de servicio evitando encoding roto."""
    if not t:
        return ""
    t_clean = t.strip()
    if 'pediat' in t_clean.lower():
        return 'Pediatría'
    if 'general' in t_clean.lower() or 'familiar' in t_clean.lower() or 'externa' in t_clean.lower():
        return 'Consulta General'
    return t_clean.title()


def obtener_slug_servicio(nombre):
    """Genera slug seguro para el servicio."""
    if 'pediat' in nombre.lower():
        return 'pediatria'
    if 'general' in nombre.lower() or 'familiar' in nombre.lower() or 'externa' in nombre.lower():
        return 'consulta-general'
    slug = nombre.lower().replace(' ', '-').replace('á', 'a').replace('é', 'e').replace('í', 'i').replace('ó', 'o').replace('ú', 'u')
    return slug


def obtener_paciente_activo(request):
    """
    Identifica y sincroniza el paciente activo en la sesión del flujo de Agenda Médica.
    - Si el usuario autenticado es PACIENTE: se retorna a sí mismo automáticamente.
    - Si es Admin o Recepcionista (Ventanilla):
        * Si viene ?cambiar_paciente=1: limpia la sesión y retorna (None, None).
        * Si viene ?paciente_id=XYZ: valida, fija en sesión y retorna el paciente.
        * Si ya existe session['agenda_paciente_id']: lo recupera y retorna.
        * Si no hay paciente seleccionado aún: retorna (None, None).
    """
    user = request.user
    rol = getattr(user, 'role', '')

    if rol == CustomUser.Roles.PACIENTE:
        p_obj = getattr(user, 'persona', None)
        paciente_dict = {
            'id': user.id,
            'nombre_completo': p_obj.get_nombre_completo() if p_obj else user.email,
            'ci': p_obj.get_documento_formateado() if p_obj else 'Sin documento',
            'telefono': p_obj.telefono_principal if p_obj else '',
            'email': user.email,
            'email_verificado': user.email_verificado,
            'tipo_titular': 'TITULAR'
        }
        return user, paciente_dict

    if rol not in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA] and not user.is_superuser:
        return None, None

    # Opción de limpiar paciente
    if request.GET.get('cambiar_paciente'):
        request.session.pop('agenda_paciente_id', None)
        return None, None

    paciente_id = request.GET.get('paciente_id')
    if paciente_id:
        try:
            paciente_id = int(paciente_id)
            request.session['agenda_paciente_id'] = paciente_id
        except (ValueError, TypeError):
            pass
    else:
        paciente_id = request.session.get('agenda_paciente_id')

    if paciente_id:
        p_user = CustomUser.objects.filter(
            id=paciente_id,
            role=CustomUser.Roles.PACIENTE,
            is_active=True,
            eliminado=False,
        ).select_related('persona').first()
        if p_user:
            p_obj = getattr(p_user, 'persona', None)
            paciente_dict = {
                'id': p_user.id,
                'nombre_completo': p_obj.get_nombre_completo() if p_obj else p_user.email,
                'ci': p_obj.get_documento_formateado() if p_obj else 'Sin documento',
                'telefono': p_obj.telefono_principal if p_obj else '',
                'email': p_user.email,
                'email_verificado': p_user.email_verificado,
                'tipo_titular': 'VENTANILLA'
            }
            return p_user, paciente_dict
        else:
            request.session.pop('agenda_paciente_id', None)

    return None, None


# ==============================================================================
# 1. PANTALLAS CNS SUCRE: HUB, SERVICIOS Y RESERVA DE CONSULTA
# ==============================================================================

@login_required
def agenda_hub(request):
    """
    Pantalla Hub Principal de Agenda Médica (Estilo Caja Nacional de Salud - Sucre).
    Flujo Ventanilla:
      - Si es Administrador / Recepcionista:
          * Si aún no hay paciente seleccionado: Despliega el widget prominente de Búsqueda de Paciente.
          * Una vez seleccionado el paciente: Muestra su tarjeta activa y personaliza los accesos del Hub.
      - Si es Paciente: Muestra su portal personal directo.
    """
    user = request.user
    rol = getattr(user, 'role', '')
    is_paciente = (rol == CustomUser.Roles.PACIENTE)
    is_admin_recep = (rol in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA] or user.is_superuser)
    sede_actual = obtener_sede_activa(request)
    hoy = timezone.localdate()

    paciente_user, paciente_seleccionado = obtener_paciente_activo(request)
    if not is_admin_recep and not is_paciente and not paciente_seleccionado:
        return redirect('sala_espera')

    procesar_inasistencias_vencidas(
        user=user if is_paciente else None,
        sede=sede_actual if not is_paciente else None,
    )

    # Filtro estricto por sede activa para el aislamiento operativo
    filtro_sede_citas = _filtro_sede_citas(sede_actual)

    # Conteo de citas activas del paciente seleccionado o personales en esta sede
    total_pendientes = 0
    if is_paciente:
        total_pendientes = CitaMedica.objects.filter(
            paciente=user,
            estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA]
        ).filter(filtro_sede_citas).count()
    elif paciente_user:
        total_pendientes = CitaMedica.objects.filter(
            paciente=paciente_user,
            estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA]
        ).filter(filtro_sede_citas).count()

    # Total de citas hoy en la sede activa (para acceso directo a sala de espera)
    total_hoy_sala = CitaMedica.objects.filter(
        fecha=hoy,
        estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA]
    ).filter(filtro_sede_citas).count()

    # Lista de pacientes activos disponibles para atención (excluye papelera e inactivos)
    pacientes_activos = []
    total_pacientes_activos = 0
    medicos_hoy_count = 0
    if is_admin_recep and not paciente_seleccionado:
        activos_qs = CustomUser.objects.filter(
            role=CustomUser.Roles.PACIENTE,
            is_active=True,
            eliminado=False,
        ).select_related('persona', 'persona__centro_medico')

        if sede_actual:
            filtro_citas_paciente_sede = (
                Q(citas_paciente__centro_medico=sede_actual)
                | Q(citas_paciente__consultorio__centro_medico=sede_actual)
            )
            activos_qs = _filtrar_pacientes_sede(activos_qs, sede_actual).annotate(
                total_citas=Count('citas_paciente', filter=filtro_citas_paciente_sede),
            ).order_by('-date_joined')
        else:
            activos_qs = activos_qs.annotate(
                total_citas=Count('citas_paciente')
            ).order_by('-date_joined')

        total_pacientes_activos = activos_qs.count()

        for p in activos_qs[:18]:
            persona = getattr(p, 'persona', None)
            sede_p = getattr(persona, 'centro_medico', None) if persona else None
            pacientes_activos.append({
                'id': p.id,
                'nombre_completo': persona.get_nombre_completo() if persona else p.email,
                'ci': persona.get_documento_formateado() if persona else 'Sin documento',
                'telefono': persona.telefono_principal if persona else '',
                'email': p.email,
                'sede_nombre': sede_p.nombre if sede_p else 'Sin sede asignada',
                'total_citas': p.total_citas,
            })

        # Médicos en turno hoy en consultorios de esta sede física
        horarios_hoy = HorarioMedico.objects.filter(
            activo=True,
            dia_semana=hoy.weekday()
        )
        if sede_actual:
            horarios_hoy = horarios_hoy.filter(consultorio__centro_medico=sede_actual)
        medicos_hoy_count = horarios_hoy.values('medico_id').distinct().count()

    context = {
        'sede_actual': sede_actual,
        'total_pendientes': total_pendientes,
        'total_hoy_sala': total_hoy_sala,
        'medicos_hoy_count': medicos_hoy_count,
        'is_paciente': is_paciente,
        'is_admin_recep': is_admin_recep,
        'paciente_seleccionado': paciente_seleccionado,
        'pacientes_activos': pacientes_activos,
        'pacientes_recientes': pacientes_activos,
        'total_pacientes_activos': total_pacientes_activos,
        'rol': rol,
    }
    return render(request, 'clinica/agenda/hub.html', context)


@login_required
def agenda_servicios(request):
    """
    Pantalla de Selección de Servicios y Especialidades.
    Catálogo unificado en tarjetas M3:
    1. Consulta General (Medicina General y Consulta Externa).
    2. Especialidades Médicas que tienen médicos autorizados asignados (medicos_count > 0).
    """
    user = request.user
    rol = getattr(user, 'role', '')
    is_paciente = (rol == CustomUser.Roles.PACIENTE)
    is_admin_recep = (rol in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA] or user.is_superuser)
    sede_actual = obtener_sede_activa(request)

    paciente_user, paciente_seleccionado = obtener_paciente_activo(request)

    # Requisito estricto: En ventanilla, sí o sí se debe escoger al paciente primero
    if is_admin_recep and not paciente_user:
        messages.warning(request, "Debe seleccionar un paciente en ventanilla antes de acceder a la emisión de citas y servicios.")
        return redirect('agenda_hub')

    # 1. Servicio Base: Consulta General
    medicos_activos_prefetch = Prefetch(
        'medicos',
        queryset=CustomUser.objects.filter(
            role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False
        ).select_related('persona'),
        to_attr='medicos_activos',
    )
    esp_general = Especialidad.objects.filter(slug='consulta-general', eliminado=False).prefetch_related(medicos_activos_prefetch).first()
    if not esp_general:
        esp_general, _ = Especialidad.objects.get_or_create(
            slug='consulta-general',
            defaults={
                'nombre': 'Consulta General',
                'codigo': 'GEN',
                'color': '#059669',
                'icono': 'fa-solid fa-stethoscope',
                'descripcion': 'Evaluación médica integral, medicina general, diagnóstico preventivo y derivación a especialidades.',
                'activo': True,
                'eliminado': False,
                'centro_medico': sede_actual
            }
        )
        esp_general.medicos_activos = list(
            esp_general.medicos.filter(role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False).select_related('persona')
        )

    # Precargar todos los horarios activos de la sede en una sola consulta ORM para evitar N+1
    horarios_sede_qs = HorarioMedico.objects.filter(
        activo=True, medico__is_active=True, medico__eliminado=False
    ).select_related('consultorio', 'especialidad', 'medico__persona')
    if sede_actual:
        horarios_sede_qs = horarios_sede_qs.filter(consultorio__centro_medico=sede_actual)
    horarios_sede = list(horarios_sede_qs)

    horarios_por_medico = defaultdict(list)
    for h in horarios_sede:
        horarios_por_medico[h.medico_id].append(h)

    # Horarios de Consulta General filtrados en memoria
    horarios_gen = [
        h for h in horarios_sede
        if h.especialidad_id == esp_general.id
        or 'general' in (h.tipo_atencion or '').lower()
        or 'externa' in (h.tipo_atencion or '').lower()
    ]
    medicos_gen_ids = {h.medico_id for h in horarios_gen}

    if not horarios_gen and medicos_gen_ids:
        pass
    medicos_general_base = list(getattr(esp_general, 'medicos_activos', []))
    if sede_actual:
        medicos_general = [
            m for m in medicos_general_base
            if (getattr(getattr(m, 'persona', None), 'centro_medico_id', None) == sede_actual.id)
            or (m.id in medicos_gen_ids)
        ]
        if not medicos_general and medicos_gen_ids:
            vistos = set()
            for h in horarios_gen:
                if h.medico_id not in vistos:
                    vistos.add(h.medico_id)
                    medicos_general.append(h.medico)
    else:
        medicos_general = medicos_general_base

    if not horarios_gen and medicos_general:
        meds_general_ids = {m.id for m in medicos_general}
        horarios_gen = [h for h in horarios_sede if h.medico_id in meds_general_ids]

    dias_gen = [h.dia_semana for h in horarios_gen]
    dias_gen_str = formatear_dias_semana_cns(dias_gen) if dias_gen else "Sin atención en esta sede"
    consultorios_gen = sorted({
        h.consultorio.nombre.strip()
        for h in horarios_gen
        if h.consultorio and not h.consultorio.eliminado and (h.consultorio.nombre or '').strip()
    })
    consultorio_gen_str = ", ".join(consultorios_gen) if consultorios_gen else ("Consultorio " + (sede_actual.nombre if sede_actual else "General"))

    servicios_lista = []

    # Añadir Consulta General siempre como servicio base predeterminado
    if esp_general and esp_general.activo and not esp_general.eliminado:
        servicios_lista.append({
            'id': esp_general.id,
            'nombre': 'Consulta General',
            'subtitulo': 'Medicina General y Consulta Externa',
            'badge_tipo': 'Medicina General · Atención Primaria',
            'descripcion': esp_general.descripcion or 'Evaluación médica integral, triaje, diagnóstico preventivo y órdenes de atención clínica.',
            'slug': 'consulta-general',
            'icono': esp_general.icono or 'fa-solid fa-stethoscope',
            'color': esp_general.color or '#059669',
            'medicos': medicos_general,
            'medicos_count': len(medicos_general),
            'tiene_horarios': bool(horarios_gen),
            'dias_str': dias_gen_str,
            'consultorio_str': consultorio_gen_str,
            'es_consulta_general': True
        })

    # 2. Catálogo de Especialidades Médicas (precargado, cero consultas dentro del bucle)
    especialidades_qs = (
        Especialidad.objects.filter(activo=True, eliminado=False)
        .exclude(slug='consulta-general')
        .prefetch_related(medicos_activos_prefetch)
        .order_by('nombre')
    )
    if sede_actual:
        especialidades_qs = especialidades_qs.filter(Q(centro_medico=sede_actual) | Q(centro_medico__isnull=True))

    for esp in especialidades_qs:
        meds_base = list(getattr(esp, 'medicos_activos', []))
        if not meds_base:
            continue

        meds_base_ids = {m.id for m in meds_base}
        h_meds = [h for mid in meds_base_ids for h in horarios_por_medico.get(mid, [])]

        esp_nombre_lower = (esp.nombre or '').strip().lower()
        h_esp = [
            h for h in h_meds
            if h.especialidad_id == esp.id or (h.tipo_atencion or '').strip().lower() == esp_nombre_lower
        ]
        h_activos = h_esp if h_esp else h_meds

        med_ids_activos = {h.medico_id for h in h_activos}
        if sede_actual:
            meds = [
                m for m in meds_base
                if (getattr(getattr(m, 'persona', None), 'centro_medico_id', None) == sede_actual.id)
                or (m.id in med_ids_activos)
            ]
            if not meds and med_ids_activos:
                vistos = set()
                for h in h_activos:
                    if h.medico_id not in vistos:
                        vistos.add(h.medico_id)
                        meds.append(h.medico)
        else:
            meds = meds_base

        if not meds:
            continue

        tiene_disponibilidad = bool(h_activos)
        dias_esp = [h.dia_semana for h in h_activos] if tiene_disponibilidad else []
        consultorios_esp = sorted({
            h.consultorio.nombre.strip()
            for h in h_activos
            if h.consultorio and not h.consultorio.eliminado and (h.consultorio.nombre or '').strip()
        }) if tiene_disponibilidad else []

        if consultorios_esp:
            consultorio_esp_str = ", ".join(consultorios_esp)
        elif tiene_disponibilidad:
            consultorio_esp_str = f"Consultorio ({sede_actual.nombre if sede_actual else 'General'})"
        else:
            consultorio_esp_str = "Consultorio por asignar"

        dias_str = formatear_dias_semana_cns(dias_esp) if dias_esp else "Sin turnos registrados en esta sede"

        servicios_lista.append({
            'id': esp.id,
            'nombre': esp.nombre,
            'subtitulo': f'Especialidad Clínica en {esp.nombre}',
            'badge_tipo': 'Especialidad Médica',
            'slug': esp.slug,
            'codigo': esp.codigo,
            'descripcion': esp.descripcion or f'Atención clínica especializada en {esp.nombre}.',
            'icono': esp.icono or 'fa-solid fa-user-doctor',
            'color': esp.color or '#059669',
            'medicos': meds,
            'medicos_count': len(meds),
            'tiene_horarios': tiene_disponibilidad,
            'dias_str': dias_str,
            'consultorio_str': consultorio_esp_str,
            'es_consulta_general': False
        })

    consulta_general = next((s for s in servicios_lista if s.get('es_consulta_general')), None)
    especialidades_lista = [s for s in servicios_lista if not s.get('es_consulta_general')]

    context = {
        'sede_actual': sede_actual,
        'servicios_lista': servicios_lista,
        'consulta_general': consulta_general,
        'especialidades_lista': especialidades_lista,
        'is_paciente': is_paciente,
        'is_admin_recep': is_admin_recep,
        'paciente_seleccionado': paciente_seleccionado
    }
    return render(request, 'clinica/agenda/servicios.html', context)


@login_required
def agenda_reserva(request, servicio='consulta-general'):
    """
    Pantalla interactiva de Reserva y Emisión de Ficha Médica.
    Como el paciente ya fue seleccionado previamente al ingresar a Agenda Médica,
    la pantalla inicia directamente con el paciente asignado y se enfoca en:
    1. Tarjeta Disponibilidad de Atención: Consultorio, Médico de turno y horario semanal.
    2. Mini Calendario Mensual con círculos verdes y grilla de turnos y cupos disponibles.
    """
    user = request.user
    rol = getattr(user, 'role', '')
    is_paciente = (rol == CustomUser.Roles.PACIENTE)
    is_recepcionista = (rol == CustomUser.Roles.RECEPCIONISTA)
    is_admin = (rol == CustomUser.Roles.ADMIN or user.is_superuser)

    sede_actual = obtener_sede_activa(request)

    # Recuperar el paciente activo ya seleccionado al inicio
    paciente_user, paciente_fijo = obtener_paciente_activo(request)

    # En ventanilla, sí o sí se debe tener un paciente seleccionado
    is_admin_recep = (is_admin or is_recepcionista)
    if is_admin_recep and not paciente_user:
        messages.warning(request, "Debe seleccionar un paciente en ventanilla antes de emitir la ficha médica.")
        return redirect('agenda_hub')

    # Normalizar nombre y slug del servicio
    if not servicio or 'general' in servicio or 'familiar' in servicio or 'externa' in servicio:
        servicio_slug = 'consulta-general'
        servicio_nombre = 'Consulta General'
        esp_obj = Especialidad.objects.filter(slug='consulta-general').prefetch_related('medicos__persona').first()
    else:
        esp_obj = Especialidad.objects.filter(slug=servicio).prefetch_related('medicos__persona').first()
        if not esp_obj:
            esp_obj = Especialidad.objects.filter(nombre__iexact=servicio.replace('-', ' ')).prefetch_related('medicos__persona').first()
        if esp_obj:
            servicio_slug = esp_obj.slug
            servicio_nombre = esp_obj.nombre
        else:
            servicio_nombre = limpiar_servicio_nombre(servicio.replace('-', ' '))
            servicio_slug = obtener_slug_servicio(servicio_nombre)

    # Buscar turnos activos del centro médico estrictamente en la sede actual
    horarios_qs = HorarioMedico.objects.filter(activo=True)
    if sede_actual:
        horarios_qs = horarios_qs.filter(consultorio__centro_medico=sede_actual)

    # Filtrar horarios del servicio específico
    if servicio_slug == 'consulta-general':
        h_servicio = horarios_qs.filter(
            Q(tipo_atencion__icontains='general') | Q(tipo_atencion__icontains='externa') | Q(tipo_atencion__icontains='familiar')
        )
        if esp_obj:
            h_servicio = h_servicio | horarios_qs.filter(especialidad=esp_obj)
    elif esp_obj:
        h_esp = horarios_qs.filter(Q(especialidad=esp_obj) | Q(tipo_atencion__iexact=esp_obj.nombre))
        if h_esp.exists():
            h_servicio = h_esp
        elif esp_obj.medicos.exists():
            h_servicio = horarios_qs.filter(medico__in=esp_obj.medicos.all())
        else:
            h_servicio = horarios_qs.none()
    else:
        h_servicio = horarios_qs.filter(tipo_atencion__icontains=servicio_nombre)

    if not esp_obj and not h_servicio.exists():
        h_servicio = horarios_qs

    # Obtener médicos asignados a esta especialidad o servicio en ESTA sede
    if esp_obj and esp_obj.medicos.exists():
        medicos_qs = esp_obj.medicos.filter(is_active=True, eliminado=False).select_related('persona')
        if sede_actual:
            medicos_qs = medicos_qs.filter(
                Q(persona__centro_medico=sede_actual) | Q(horarios_atencion__consultorio__centro_medico=sede_actual)
            ).distinct()
    else:
        medicos_ids_servicio = list(h_servicio.values_list('medico_id', flat=True).distinct())
        medicos_qs = CustomUser.objects.filter(id__in=medicos_ids_servicio, role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False).select_related('persona')
    
    if not medicos_qs.exists() and 'medicos_ids_servicio' in locals() and medicos_ids_servicio:
        medicos_qs = CustomUser.objects.filter(id__in=medicos_ids_servicio, role=CustomUser.Roles.MEDICO, is_active=True).select_related('persona')

    # Construir lista de médicos precargando horarios para evitar consultas N+1
    horarios_todos_list = list(horarios_qs.select_related('consultorio').order_by('dia_semana', 'hora_inicio'))
    horarios_serv_list = list(h_servicio.select_related('consultorio').order_by('dia_semana', 'hora_inicio'))

    horarios_todos_por_med = defaultdict(list)
    for hm in horarios_todos_list:
        horarios_todos_por_med[hm.medico_id].append(hm)

    horarios_serv_por_med = defaultdict(list)
    for hm in horarios_serv_list:
        horarios_serv_por_med[hm.medico_id].append(hm)

    medicos_lista = []
    for m in medicos_qs:
        p = getattr(m, 'persona', None)
        nombre_med_raw = p.get_nombre_completo() if p else m.email
        nombre_med = re.sub(r'^(dr|dra)\.?\s+', '', (nombre_med_raw or '').strip(), flags=re.IGNORECASE).strip() or nombre_med_raw
        foto_med = p.foto_perfil.url if (p and p.foto_perfil) else None

        h_med = horarios_serv_por_med.get(m.id) or horarios_todos_por_med.get(m.id, [])
        primer_h = next((hm for hm in h_med if hm.consultorio_id), h_med[0] if h_med else None)
        consultorio_txt = primer_h.consultorio_display if primer_h else (f"Consultorio ({sede_actual.nombre})" if sede_actual else 'CONSULTORIO 101')

        dias = [hm.dia_semana for hm in h_med]
        dias_str = formatear_dias_semana_cns(dias) if dias else "Sin turnos en esta sede"

        franjas_set = {
            f"{hm.hora_inicio.strftime('%H:%M')} - {hm.hora_fin.strftime('%H:%M')}"
            for hm in h_med
            if hm.hora_inicio and hm.hora_fin
        }
        franjas_ordenadas = sorted(franjas_set)
        franjas_str = " y ".join(franjas_ordenadas) if franjas_ordenadas else 'Horario no definido'
        horario_completo = f"{franjas_str} ({dias_str})" if dias else dias_str

        medicos_lista.append({
            'id': m.id,
            'nombre': nombre_med,
            'foto': foto_med,
            'consultorio': consultorio_txt,
            'horario': horario_completo,
            'dias_str': dias_str,
        })

    # Médico preseleccionado
    medico_id_param = request.GET.get('medico_id')
    medico_seleccionado = None
    if medico_id_param:
        for m in medicos_lista:
            if str(m['id']) == str(medico_id_param):
                medico_seleccionado = m
                break
    if not medico_seleccionado and medicos_lista:
        medico_seleccionado = medicos_lista[0]

    # Agendas activas configuradas para el médico seleccionado en la sede activa (desde caché en memoria)
    agendas_medico = []
    if medico_seleccionado:
        h_all_med = horarios_todos_por_med.get(medico_seleccionado['id'], [])

        agendas_map = {}
        for h in h_all_med:
            t_nom = (h.tipo_atencion or 'Consulta General').strip()
            if t_nom not in agendas_map:
                agendas_map[t_nom] = {
                    'nombre': t_nom,
                    'color': getattr(h, 'color_efectivo', h.color or '#0b8043'),
                    'consultorio': h.consultorio_display,
                    'turnos_count': 0,
                    'total_cupos': 0
                }
            agendas_map[t_nom]['turnos_count'] += 1
            agendas_map[t_nom]['total_cupos'] += h.total_cupos
        agendas_medico = list(agendas_map.values())

    # Soporte para Reprogramación de Cita existente
    reprogramar_code = request.GET.get('reprogramar')
    cita_reprogramar = None
    if reprogramar_code:
        cita_reprogramar = CitaMedica.objects.filter(codigo_cita=reprogramar_code).select_related('paciente__persona', 'medico__persona').first()
        if cita_reprogramar:
            if is_paciente and cita_reprogramar.paciente_id != user.id:
                cita_reprogramar = None
            elif not is_paciente and not is_admin_recep:
                cita_reprogramar = None
            elif not is_paciente and is_admin_recep:
                p_obj = getattr(cita_reprogramar.paciente, 'persona', None)
                paciente_fijo = {
                    'id': cita_reprogramar.paciente.id,
                    'nombre_completo': p_obj.get_nombre_completo() if p_obj else cita_reprogramar.paciente.email,
                    'ci': p_obj.get_documento_formateado() if p_obj else 'Sin documento',
                    'telefono': p_obj.telefono_principal if p_obj else '',
                    'tipo_titular': 'REPROGRAMACIÓN'
                }

    ticket_cfg = TicketConfig.get_solo(sede=sede_actual)
    hoy = timezone.localdate()

    context = {
        'servicio_slug': servicio_slug,
        'servicio_nombre': servicio_nombre,
        'medicos_lista': medicos_lista,
        'medico_seleccionado': medico_seleccionado,
        'agendas_medico': agendas_medico,
        'paciente_fijo': paciente_fijo,
        'cita_reprogramar': cita_reprogramar,
        'is_paciente': is_paciente,
        'puede_seleccionar_paciente': (is_recepcionista or is_admin),
        'sede_actual': sede_actual,
        'ticket_cfg': ticket_cfg,
        'hoy_str': hoy.strftime('%Y-%m-%d'),
        'hoy_anio': hoy.year,
        'hoy_mes': hoy.month,
        'hoy_dia': hoy.day
    }
    return render(request, 'clinica/agenda/reserva_consulta.html', context)


@login_required
def citas_emision(request):
    """Alias de compatibilidad que redirige a la reserva de consulta general."""
    return agenda_reserva(request, servicio='consulta-general')


# ==============================================================================
# 2. APIS: BÚSQUEDA Y REGISTRO RÁPIDO DE PACIENTES (RECEPCIÓN Y ADMIN)
# ==============================================================================

@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA)
def api_buscar_pacientes(request):
    """
    API JSON para búsqueda reactiva de pacientes por C.I. o Nombre/Apellidos.
    Restringida a Recepcionista y Administrador.
    """
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'ok': True, 'pacientes': []})

    sede_actual = obtener_sede_activa(request)
    qs = CustomUser.objects.filter(
        role=CustomUser.Roles.PACIENTE,
        is_active=True,
        eliminado=False,
    ).select_related('persona', 'persona__centro_medico')

    # Filtrar por documento, nombres o apellidos
    qs = qs.filter(
        Q(persona__numero_documento__icontains=q) |
        Q(persona__nombres__icontains=q) |
        Q(persona__apellido_paterno__icontains=q) |
        Q(persona__apellido_materno__icontains=q) |
        Q(email__icontains=q)
    )

    if sede_actual:
        qs = qs.annotate(
            es_sede_actual=Count('persona', filter=Q(persona__centro_medico=sede_actual)),
        ).order_by('-es_sede_actual', '-date_joined')
    else:
        qs = qs.order_by('-date_joined')

    qs = qs[:12]

    pacientes = []
    for u in qs:
        p = getattr(u, 'persona', None)
        sede_p = getattr(p, 'centro_medico', None) if p else None
        nombre = p.get_nombre_completo() if p else u.email
        ci_str = p.get_documento_formateado() if p else 'Sin documento'
        tel_str = p.telefono_principal if p else ''
        pacientes.append({
            'id': u.id,
            'nombre_completo': nombre,
            'ci': ci_str,
            'numero_documento': p.numero_documento if p else '',
            'telefono': tel_str,
            'email': u.email,
            'email_verificado': u.email_verificado,
            'genero': p.get_genero_display() if p else 'No especificado',
            'sede_nombre': sede_p.nombre if sede_p else 'Sin sede asignada',
            'es_sede_actual': bool(sede_actual and sede_p and sede_p.id == sede_actual.id),
        })

    return JsonResponse({'ok': True, 'pacientes': pacientes})


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA)
@require_POST
def api_registrar_paciente_rapido(request):
    """
    API JSON para registrar un nuevo paciente al instante desde la ventanilla de recepción.
    Delega en el servicio unificado `registrar_o_actualizar_paciente`.
    """
    from apps.usuarios.services import PacienteRegistroError, registrar_o_actualizar_paciente

    try:
        body = json.loads(request.body.decode('utf-8'))
    except Exception:
        body = request.POST

    try:
        resultado = registrar_o_actualizar_paciente(
            body,
            sede_activa=obtener_sede_activa(request),
            request=request,
            modulo_auditoria='Recepción - Registro Rápido de Paciente',
            manage_emergencia=False,
            usar_unusable_si_sin_password=True,
        )
        nuevo_user = resultado['user']
        persona = resultado['persona']
        return JsonResponse({
            'ok': True,
            'mensaje': f'Paciente {persona.get_nombre_completo()} registrado con éxito.',
            'paciente': {
                'id': nuevo_user.id,
                'nombre_completo': persona.get_nombre_completo(),
                'ci': persona.get_documento_formateado(),
                'numero_documento': persona.numero_documento,
                'telefono': persona.telefono_principal or '',
                'email': nuevo_user.email,
                'email_verificado': nuevo_user.email_verificado
            }
        })
    except PacienteRegistroError as e:
        payload = {'ok': False, 'mensaje': e.mensaje}
        if e.paciente_existente:
            payload['paciente_existente'] = e.paciente_existente
        return JsonResponse(payload, status=e.status_code)
    except Exception as e:
        return JsonResponse({'ok': False, 'mensaje': f'Error al registrar paciente: {str(e)}'}, status=500)


# ==============================================================================
# 3. APIS: FULLCALENDAR EVENTOS Y GENERADOR DE CUPOS DEL DÍA
# ==============================================================================

@login_required
def api_citas_calendario_eventos(request):
    """
    Provee eventos para FullCalendar / Mini Calendario según el médico seleccionado, servicio y rango visible.
    Filtra estrictamente por el servicio seleccionado y excluye atenciones de emergencia.
    Calcula por cada día:
    - Cantidad total de cupos teóricos según turnos semanales del servicio
    - Cantidad de citas ya reservadas
    - Bloqueos de ausencias o permisos (HorarioNoDisponible)
    Retorna eventos coloreados: Verde (disponibilidad), Rojo (agotado), Gris (bloqueado/pasado).
    """
    medico_id = request.GET.get('medico_id')
    servicio_param = (request.GET.get('servicio') or '').strip()
    agenda_param = (request.GET.get('agenda') or '').strip()

    if not medico_id:
        return JsonResponse([], safe=False)

    try:
        medico = CustomUser.objects.get(id=medico_id, role=CustomUser.Roles.MEDICO, is_active=True)
    except (CustomUser.DoesNotExist, ValueError):
        return JsonResponse([], safe=False)

    start_str = request.GET.get('start', '')
    end_str = request.GET.get('end', '')
    sede_actual = obtener_sede_activa(request)

    try:
        start_date = datetime.fromisoformat(start_str.split('T')[0]).date() if start_str else (timezone.localdate() - timedelta(days=7))
        end_date = datetime.fromisoformat(end_str.split('T')[0]).date() if end_str else (timezone.localdate() + timedelta(days=45))
    except Exception:
        start_date = timezone.localdate() - timedelta(days=7)
        end_date = timezone.localdate() + timedelta(days=45)

    schedules = HorarioMedico.objects.filter(medico=medico, activo=True).select_related('consultorio', 'especialidad')
    if sede_actual:
        schedules = schedules.filter(consultorio__centro_medico=sede_actual)
    
    # Filtrar por agenda específica si se solicita
    if agenda_param and agenda_param.lower() != 'todas':
        schedules = schedules.filter(tipo_atencion__iexact=agenda_param)
    elif servicio_param and not agenda_param:
        if 'pediat' in servicio_param.lower():
            schedules_esp = schedules.filter(Q(especialidad__slug=servicio_param) | Q(tipo_atencion__icontains='pediat'))
            if schedules_esp.exists():
                schedules = schedules_esp
        elif 'general' in servicio_param.lower() or 'externa' in servicio_param.lower():
            schedules_gen = schedules.filter(
                Q(especialidad__slug='consulta-general') |
                Q(tipo_atencion__icontains='general') |
                Q(tipo_atencion__icontains='externa') |
                Q(tipo_atencion__icontains='familiar')
            )
            if schedules_gen.exists():
                schedules = schedules_gen
        else:
            schedules_esp = schedules.filter(
                Q(especialidad__slug=servicio_param) |
                Q(especialidad__nombre__iexact=servicio_param.replace('-', ' ')) |
                Q(tipo_atencion__icontains=servicio_param)
            )
            if schedules_esp.exists():
                schedules = schedules_esp

    if not schedules.exists():
        return JsonResponse([], safe=False)

    # Citas existentes en el rango
    citas_existentes = CitaMedica.objects.filter(
        medico=medico,
        fecha__gte=start_date,
        fecha__lte=end_date
    ).exclude(estado__in=[CitaMedica.Estados.CANCELADA, CitaMedica.Estados.REPROGRAMADA])
    if sede_actual:
        citas_existentes = citas_existentes.filter(Q(centro_medico=sede_actual) | Q(consultorio__centro_medico=sede_actual))

    # Pre-agrupar citas por fecha en una sola consulta SQL para evitar N+1 en el bucle
    citas_por_dia = dict(
        citas_existentes.values('fecha').annotate(total=Count('id')).values_list('fecha', 'total')
    )

    # Bloqueos de no disponibilidad
    bloqueos = HorarioNoDisponible.objects.filter(
        medico=medico,
        fecha__gte=start_date,
        fecha__lte=end_date
    )
    bloqueos_dict = {}
    for b in bloqueos:
        bloqueos_dict.setdefault(b.fecha, []).append(b)

    events = []
    hoy = timezone.localdate()
    curr = start_date

    while curr <= end_date:
        weekday = curr.weekday()
        day_schedules = [s for s in schedules if s.dia_semana == weekday]

        if day_schedules:
            # Revisar si hay bloqueo de día completo
            bloqueos_dia = bloqueos_dict.get(curr, [])
            bloqueo_completo = any(b.hora_inicio is None and b.hora_fin is None for b in bloqueos_dia)

            if bloqueo_completo:
                events.append({
                    'id': f'bloqueo_{curr}',
                    'title': f'No Disponible ({bloqueos_dia[0].motivo})',
                    'start': curr.strftime('%Y-%m-%d'),
                    'allDay': True,
                    'color': '#94a3b8',
                    'display': 'block',
                    'extendedProps': {
                        'tipo': 'no_disponible',
                        'motivo': bloqueos_dia[0].motivo,
                        'fecha': curr.strftime('%Y-%m-%d')
                    }
                })
            else:
                total_cupos_dia = sum(s.total_cupos for s in day_schedules)
                citas_dia_count = citas_por_dia.get(curr, 0)
                libres = max(0, total_cupos_dia - citas_dia_count)

                es_pasado = (curr < hoy)

                if es_pasado:
                    color_evento = '#cbd5e1'
                    titulo_evento = f'{citas_dia_count} atendidos'
                    estado_prop = 'pasado'
                elif libres > 0:
                    color_evento = '#059669' # Emerald green
                    titulo_evento = f'{libres} cupos libres'
                    estado_prop = 'disponible'
                else:
                    color_evento = '#e11d48' # Rose red
                    titulo_evento = 'Cupos agotados'
                    estado_prop = 'agotado'

                events.append({
                    'id': f'turno_dia_{curr}',
                    'title': titulo_evento,
                    'start': curr.strftime('%Y-%m-%d'),
                    'allDay': True,
                    'color': color_evento,
                    'display': 'block',
                    'extendedProps': {
                        'tipo': estado_prop,
                        'fecha': curr.strftime('%Y-%m-%d'),
                        'total_cupos': total_cupos_dia,
                        'libres': libres,
                        'reservados': citas_dia_count,
                        'es_pasado': es_pasado
                    }
                })

        curr += timedelta(days=1)

    return JsonResponse(events, safe=False)


@login_required
def api_citas_cupos_dia(request):
    """
    API JSON que entrega la lista de cupos detallados para el panel de turnos disponibles,
    clasificados por agenda / tipo de atención y organizados en bloques de horario.
    """
    medico_id = request.GET.get('medico_id')
    fecha_str = request.GET.get('fecha')
    servicio_param = (request.GET.get('servicio') or '').strip()
    agenda_param = (request.GET.get('agenda') or '').strip()
    sede_actual = obtener_sede_activa(request)

    if not medico_id or not fecha_str:
        return JsonResponse({'ok': False, 'mensaje': 'Parámetros médico y fecha son obligatorios.'}, status=400)

    try:
        fecha_obj = datetime.strptime(fecha_str, '%Y-%m-%d').date()
        medico = CustomUser.objects.get(id=medico_id, role=CustomUser.Roles.MEDICO, is_active=True)
    except (ValueError, CustomUser.DoesNotExist):
        return JsonResponse({'ok': False, 'mensaje': 'Fecha o médico inválido.'}, status=400)

    weekday = fecha_obj.weekday()
    schedules = HorarioMedico.objects.filter(
        medico=medico, dia_semana=weekday, activo=True
    ).select_related('consultorio', 'especialidad').order_by('hora_inicio')

    if sede_actual:
        schedules = schedules.filter(consultorio__centro_medico=sede_actual)

    # Si se especifica una agenda concreta (distinta de 'todas'):
    if agenda_param and agenda_param.lower() != 'todas':
        schedules = schedules.filter(tipo_atencion__iexact=agenda_param)

    if not schedules.exists():
        return JsonResponse({
            'ok': True,
            'fecha': fecha_str,
            'fecha_formateada': fecha_obj.strftime('%d/%m/%Y'),
            'total_cupos': 0,
            'total': 0,
            'disponibles': 0,
            'libres': 0,
            'agendas': [],
            'bloques': [],
            'cupos': [],
            'mensaje': 'El médico no tiene turnos configurados para este día de la semana.'
        })

    # Revisar si hay bloqueo para este día
    bloqueos = HorarioNoDisponible.objects.filter(medico=medico, fecha=fecha_obj)
    bloqueo_completo = any(b.hora_inicio is None and b.hora_fin is None for b in bloqueos)
    if bloqueo_completo:
        return JsonResponse({
            'ok': True,
            'fecha': fecha_str,
            'fecha_formateada': fecha_obj.strftime('%d/%m/%Y'),
            'total_cupos': 0,
            'total': 0,
            'disponibles': 0,
            'libres': 0,
            'agendas': [],
            'bloques': [],
            'cupos': [],
            'mensaje': f'El médico no atiende en esta fecha: {bloqueos[0].motivo}.'
        })

    # Citas ya reservadas para este médico en esta fecha
    citas_ocupadas = CitaMedica.objects.filter(
        medico=medico,
        fecha=fecha_obj
    ).exclude(estado__in=[CitaMedica.Estados.CANCELADA, CitaMedica.Estados.REPROGRAMADA])
    if sede_actual:
        citas_ocupadas = citas_ocupadas.filter(Q(centro_medico=sede_actual) | Q(consultorio__centro_medico=sede_actual))
    citas_ocupadas = citas_ocupadas.select_related('paciente__persona')

    citas_por_hora = {}
    for c in citas_ocupadas:
        hora_key = c.hora_inicio.strftime('%H:%M')
        citas_por_hora[hora_key] = c

    ahora_local = timezone.localtime(timezone.now())
    es_hoy = (fecha_obj == ahora_local.date())
    es_pasado = (fecha_obj < ahora_local.date())

    rol_usuario = getattr(request.user, 'role', '')
    es_personal = (rol_usuario in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA] or request.user.is_superuser)

    bloques_lista = []
    lista_cupos_global = []
    numero_ficha_global = 1
    conteo_agendas = {}

    for sch in schedules:
        ag_nombre = (sch.tipo_atencion or 'Consulta General').strip()
        ag_color = getattr(sch, 'color_efectivo', sch.color or '#0b8043')
        duracion = sch.duracion_consulta or 30
        receso = getattr(sch, 'receso_minutos', 0) or 0
        consultorio_txt = sch.consultorio_display

        # Etiqueta de turno
        h_ini = sch.hora_inicio
        if h_ini.hour < 12:
            turno_nombre = "Turno Mañana"
        elif h_ini.hour < 18 or (h_ini.hour == 18 and h_ini.minute <= 30):
            turno_nombre = "Turno Tarde"
        else:
            turno_nombre = "Turno Noche"

        rango_str = f"{sch.hora_inicio.strftime('%H:%M')} - {sch.hora_fin.strftime('%H:%M')}"
        turno_completo = f"{turno_nombre} ({rango_str})"

        bloque_cupos = []
        hora_actual = datetime.combine(fecha_obj, sch.hora_inicio)
        hora_limite = datetime.combine(fecha_obj, sch.hora_fin)

        while hora_actual + timedelta(minutes=duracion) <= hora_limite:
            slot_inicio = hora_actual.time()
            slot_fin = (hora_actual + timedelta(minutes=duracion)).time()
            inicio_key = slot_inicio.strftime('%H:%M')
            fin_key = slot_fin.strftime('%H:%M')

            # Evaluar bloqueo parcial
            esta_bloqueado = False
            for b in bloqueos:
                if b.hora_inicio and b.hora_fin:
                    if not (slot_fin <= b.hora_inicio or slot_inicio >= b.hora_fin):
                        esta_bloqueado = True
                        break

            # Evaluar si está ocupado
            cita_existente = citas_por_hora.get(inicio_key)

            # Evaluar si ya pasó la hora (para hoy)
            hora_ya_paso = False
            if es_pasado:
                hora_ya_paso = True
            elif es_hoy and slot_inicio <= ahora_local.time():
                hora_ya_paso = True

            # Determinar estado final del cupo
            if esta_bloqueado:
                estado_cupo = 'bloqueado'
                badge_txt = 'No disponible'
            elif cita_existente:
                estado_cupo = 'ocupado'
                badge_txt = 'Reservado'
            elif hora_ya_paso:
                estado_cupo = 'pasado'
                badge_txt = 'Horario pasado'
            else:
                estado_cupo = 'disponible'
                badge_txt = 'Disponible'

            paciente_display = None
            if cita_existente and es_personal:
                p_persona = getattr(cita_existente.paciente, 'persona', None)
                paciente_display = p_persona.get_nombre_completo() if p_persona else cita_existente.paciente.email

            cupo_item = {
                'numero_ficha': numero_ficha_global,
                'hora_inicio': inicio_key,
                'hora_fin': fin_key,
                'horario_id': sch.id,
                'tipo_atencion': ag_nombre,
                'agenda_nombre': ag_nombre,
                'agenda_color': ag_color,
                'consultorio': consultorio_txt,
                'estado': estado_cupo,
                'badge_texto': badge_txt,
                'paciente_ocupante': paciente_display,
                'codigo_cita_ocupante': cita_existente.codigo_cita if (cita_existente and es_personal) else None
            }

            bloque_cupos.append(cupo_item)
            lista_cupos_global.append(cupo_item)
            numero_ficha_global += 1
            hora_actual += timedelta(minutes=duracion + receso)

        # Estadísticas de la agenda
        if ag_nombre not in conteo_agendas:
            conteo_agendas[ag_nombre] = {
                'nombre': ag_nombre,
                'color': ag_color,
                'total_cupos': 0,
                'disponibles': 0
            }
        conteo_agendas[ag_nombre]['total_cupos'] += len(bloque_cupos)
        conteo_agendas[ag_nombre]['disponibles'] += sum(1 for c in bloque_cupos if c['estado'] == 'disponible')

        bloque_disponibles = sum(1 for c in bloque_cupos if c['estado'] == 'disponible')
        bloques_lista.append({
            'horario_id': sch.id,
            'agenda_nombre': ag_nombre,
            'agenda_color': ag_color,
            'consultorio': consultorio_txt,
            'hora_inicio': sch.hora_inicio.strftime('%H:%M'),
            'hora_fin': sch.hora_fin.strftime('%H:%M'),
            'turno_nombre': turno_nombre,
            'turno_label': turno_completo,
            'total_cupos': len(bloque_cupos),
            'disponibles': bloque_disponibles,
            'cupos': bloque_cupos
        })

    agendas_resumen = list(conteo_agendas.values())
    total_global = len(lista_cupos_global)
    disponibles_global = sum(1 for c in lista_cupos_global if c['estado'] == 'disponible')

    return JsonResponse({
        'ok': True,
        'fecha': fecha_str,
        'fecha_formateada': fecha_obj.strftime('%d/%m/%Y'),
        'total_cupos': total_global,
        'total': total_global,
        'disponibles': disponibles_global,
        'libres': disponibles_global,
        'agendas': agendas_resumen,
        'bloques': bloques_lista,
        'cupos': lista_cupos_global
    })


# ==============================================================================
# 4. API: EMISIÓN / CONFIRMACIÓN DE LA FICHA MÉDICA
# ==============================================================================

@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA, CustomUser.Roles.PACIENTE)
@require_POST
def api_citas_emitir(request):
    """
    Endpoint JSON para emitir y registrar la cita médica definitiva.
    Valida rol, propiedad al reprogramar, bloqueos (HorarioNoDisponible), horario activo,
    solapamiento de médico/paciente con select_for_update(), y envía ticket por email.
    """
    try:
        body = json.loads(request.body.decode('utf-8'))
    except Exception:
        body = request.POST

    user = request.user
    rol = getattr(user, 'role', '')
    es_paciente = (rol == CustomUser.Roles.PACIENTE)

    paciente_id = body.get('paciente_id')
    if es_paciente:
        paciente_id = user.id

    if not paciente_id:
        return JsonResponse({'ok': False, 'mensaje': 'Debe seleccionar o indicar el paciente para la ficha médica.'}, status=400)

    medico_id = body.get('medico_id')
    fecha_str = body.get('fecha')
    hora_inicio_str = body.get('hora_inicio')
    hora_fin_str = body.get('hora_fin')
    horario_id = body.get('horario_id')
    tipo_atencion = (body.get('tipo_atencion') or 'Consulta General').strip()
    motivo_consulta = (body.get('motivo_consulta') or '').strip()
    reprogramar_codigo = (body.get('reprogramar_codigo') or '').strip()

    if not all([medico_id, fecha_str, hora_inicio_str, hora_fin_str]):
        return JsonResponse({'ok': False, 'mensaje': 'Faltan datos obligatorios para la reserva de la ficha médica.'}, status=400)

    try:
        fecha_obj = datetime.strptime(fecha_str, '%Y-%m-%d').date()
        hora_inicio_obj = datetime.strptime(hora_inicio_str, '%H:%M').time()
        hora_fin_obj = datetime.strptime(hora_fin_str, '%H:%M').time()
        paciente = CustomUser.objects.get(id=paciente_id, role=CustomUser.Roles.PACIENTE, is_active=True, eliminado=False)
    except Exception as e:
        return JsonResponse({'ok': False, 'mensaje': f'Datos inválidos: {str(e)}'}, status=400)

    if hora_inicio_obj >= hora_fin_obj:
        return JsonResponse({'ok': False, 'mensaje': 'La hora de inicio debe ser anterior a la hora de fin.'}, status=400)

    # Validar que no sea fecha en el pasado
    hoy = timezone.localdate()
    ahora_hora = timezone.localtime(timezone.now()).time()
    if fecha_obj < hoy or (fecha_obj == hoy and hora_inicio_obj < ahora_hora):
        return JsonResponse({'ok': False, 'mensaje': 'No es posible emitir una ficha para una fecha u horario que ya ha transcurrido.'}, status=400)

    nueva_cita = None
    numero_ficha = 1
    codigo_cita = ''

    try:
        with transaction.atomic():
            # Bloquear la fila del médico para serializar reservas concurrentes de este profesional
            medico = CustomUser.objects.select_for_update().get(
                id=medico_id, role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False
            )

            # Validar que exista un HorarioMedico activo compatible para ese médico, día y rango horario
            weekday = fecha_obj.weekday()
            if horario_id:
                horario_base = HorarioMedico.objects.select_for_update().filter(
                    id=horario_id,
                    medico=medico,
                    dia_semana=weekday,
                    activo=True,
                    hora_inicio__lte=hora_inicio_obj,
                    hora_fin__gte=hora_fin_obj,
                ).first()
            else:
                horario_base = HorarioMedico.objects.select_for_update().filter(
                    medico=medico,
                    dia_semana=weekday,
                    activo=True,
                    hora_inicio__lte=hora_inicio_obj,
                    hora_fin__gte=hora_fin_obj,
                ).first()

            if not horario_base:
                return JsonResponse({
                    'ok': False,
                    'mensaje': 'El horario seleccionado no corresponde a un turno activo del médico para esa fecha.'
                }, status=400)

            # Validar bloqueos o ausencias del médico (día completo o parcial superpuesto)
            bloqueo_activo = HorarioNoDisponible.objects.filter(
                medico=medico,
                fecha=fecha_obj
            ).filter(
                Q(hora_inicio__isnull=True, hora_fin__isnull=True) |
                Q(hora_inicio__lt=hora_fin_obj, hora_fin__gt=hora_inicio_obj)
            ).first()
            if bloqueo_activo:
                return JsonResponse({
                    'ok': False,
                    'mensaje': f'El médico no se encuentra disponible en ese horario ({bloqueo_activo.motivo}).'
                }, status=409)

            # Si es reprogramación, validar existencia, estado y pertenencia antes de continuar
            cita_antigua = None
            if reprogramar_codigo:
                cita_antigua = CitaMedica.objects.select_for_update().filter(codigo_cita=reprogramar_codigo).first()
                if not cita_antigua:
                    return JsonResponse({'ok': False, 'mensaje': 'La cita que intenta reprogramar no existe.'}, status=404)
                if cita_antigua.paciente_id != paciente.id:
                    return JsonResponse({'ok': False, 'mensaje': 'No tiene autorización para reprogramar esta cita médica.'}, status=403)
                if cita_antigua.estado not in [CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA, CitaMedica.Estados.NO_ASISTIO]:
                    return JsonResponse({'ok': False, 'mensaje': 'La cita seleccionada ya no puede ser reprogramada en su estado actual.'}, status=400)

            consultorio_asignado = horario_base.consultorio

            # Control de concurrencia: verificar solapamiento de horarios en la agenda del médico
            conflicto_qs = CitaMedica.objects.filter(
                medico=medico,
                fecha=fecha_obj,
                hora_inicio__lt=hora_fin_obj,
                hora_fin__gt=hora_inicio_obj,
            ).exclude(estado__in=[CitaMedica.Estados.CANCELADA, CitaMedica.Estados.REPROGRAMADA])
            if cita_antigua:
                conflicto_qs = conflicto_qs.exclude(pk=cita_antigua.pk)

            if conflicto_qs.exists():
                return JsonResponse({
                    'ok': False,
                    'mensaje': f'El cupo de las {hora_inicio_str} ya fue reservado por otro paciente hace un instante. Por favor elija otro horario disponible.'
                }, status=409)

            # Evitar doble reserva del mismo paciente en el mismo bloque horario
            conflicto_paciente_qs = CitaMedica.objects.filter(
                paciente=paciente,
                fecha=fecha_obj,
                hora_inicio__lt=hora_fin_obj,
                hora_fin__gt=hora_inicio_obj,
            ).exclude(estado__in=[CitaMedica.Estados.CANCELADA, CitaMedica.Estados.REPROGRAMADA])
            if cita_antigua:
                conflicto_paciente_qs = conflicto_paciente_qs.exclude(pk=cita_antigua.pk)

            if conflicto_paciente_qs.exists():
                return JsonResponse({
                    'ok': False,
                    'mensaje': 'El paciente ya cuenta con otra cita programada en el mismo rango horario.'
                }, status=409)

            # Calcular número correlativo de ficha atómicamente con Coalesce(Max)
            max_ficha = CitaMedica.objects.filter(
                medico=medico,
                fecha=fecha_obj
            ).exclude(estado=CitaMedica.Estados.CANCELADA).aggregate(max_f=Coalesce(Max('numero_ficha'), 0))['max_f']
            numero_ficha = max_ficha + 1

            # Generar código único y token seguro
            codigo_cita = f"FCH-{fecha_obj.strftime('%Y%m%d')}-{medico.id:02d}{numero_ficha:02d}-{uuid.uuid4().hex[:4].upper()}"
            token_qr = uuid.uuid4().hex

            # Vincular la especialidad si horario_base o tipo_atencion la tiene
            especialidad_asignada = getattr(horario_base, 'especialidad', None)
            if not especialidad_asignada and horario_base and horario_base.tipo_atencion:
                especialidad_asignada = Especialidad.objects.filter(
                    Q(nombre__iexact=horario_base.tipo_atencion) |
                    Q(slug=obtener_slug_servicio(horario_base.tipo_atencion))
                ).first()
            if not especialidad_asignada:
                servicio_body = (body.get('servicio') or body.get('tipo_atencion') or '').strip()
                if servicio_body:
                    especialidad_asignada = Especialidad.objects.filter(
                        Q(slug=servicio_body) | Q(nombre__iexact=servicio_body.replace('-', ' '))
                    ).first()

            sede_actual = obtener_sede_activa(request)
            sede_cita = (consultorio_asignado.centro_medico if consultorio_asignado else None) or sede_actual

            nueva_cita = CitaMedica.objects.create(
                codigo_cita=codigo_cita,
                numero_ficha=numero_ficha,
                paciente=paciente,
                medico=medico,
                centro_medico=sede_cita,
                consultorio=consultorio_asignado,
                horario_medico=horario_base,
                especialidad=especialidad_asignada,
                fecha=fecha_obj,
                hora_inicio=hora_inicio_obj,
                hora_fin=hora_fin_obj,
                tipo_atencion=tipo_atencion,
                motivo_consulta=motivo_consulta or None,
                estado=CitaMedica.Estados.PROGRAMADA,
                qr_codigo_seguro=token_qr,
                registrado_por=user
            )

            # Si es reprogramación de una cita previa, actualizar la anterior
            if cita_antigua:
                cita_antigua.estado = CitaMedica.Estados.REPROGRAMADA
                cita_antigua.motivo_cancelacion = f'Reprogramada a nueva Ficha #{numero_ficha:02d} ({codigo_cita})'
                cita_antigua.save(update_fields=['estado', 'motivo_cancelacion'])
                registrar_log_auditoria(
                    request,
                    accion=LogAuditoria.Acciones.MODIFICACION,
                    modulo='Citas Médicas - Reprogramación',
                    descripcion=f"Reprogramó cita anterior {cita_antigua.codigo_cita} a nueva Ficha #{numero_ficha:02d} ({codigo_cita})",
                    metadatos={'anterior': cita_antigua.codigo_cita, 'nueva': codigo_cita}
                )

            # Registrar auditoría
            nombre_paciente = paciente.persona.get_nombre_completo() if hasattr(paciente, 'persona') and paciente.persona else paciente.email
            nombre_medico = medico.persona.get_nombre_completo() if hasattr(medico, 'persona') and medico.persona else medico.email
            descripcion_log = (
                f"Emitió Ficha Médica #{numero_ficha:02d} ({codigo_cita}) para el paciente {nombre_paciente} "
                f"con {formatear_nombre_doctor(nombre_medico)} el {fecha_obj.strftime('%d/%m/%Y')} a las {hora_inicio_str}."
            )
            registrar_log_auditoria(
                request,
                accion=LogAuditoria.Acciones.CREACION,
                modulo='Citas Médicas - Emisión de Ficha',
                descripcion=descripcion_log,
                metadatos={'codigo_cita': codigo_cita, 'ficha': numero_ficha, 'paciente_id': paciente.id, 'medico_id': medico.id}
            )
            notificar_cita_emitida(nueva_cita, cita_antigua=cita_antigua)
            notificar_cita_en_sala_espera(nueva_cita, evento='cita_emitida')
            if cita_antigua:
                notificar_cita_en_sala_espera(cita_antigua, evento='cita_reprogramada')

        # Envío de correo FUERA de la transacción atómica para no bloquear registros por latencia de red SMTP
        email_enviado = False
        if paciente.email and '@' in paciente.email and not paciente.email.endswith('@centroescobar.com'):
            try:
                ok_email, _ = enviar_ticket_cita_email(request, nueva_cita)
                email_enviado = ok_email
            except Exception:
                email_enviado = False

        return JsonResponse({
            'ok': True,
            'mensaje': f'Ficha de Atención Médica Nº {numero_ficha:02d} emitida con éxito.',
            'cita_id': nueva_cita.id,
            'codigo_cita': nueva_cita.codigo_cita,
            'numero_ficha': nueva_cita.numero_ficha,
            'fecha': fecha_obj.strftime('%d/%m/%Y'),
            'hora': f"{hora_inicio_str} - {hora_fin_str}",
            'ticket_url': f"/clinica/citas/ticket/{nueva_cita.codigo_cita}/",
            'email_enviado': email_enviado
        })

    except Exception as e:
        return JsonResponse({'ok': False, 'mensaje': f'Error al registrar la cita médica: {str(e)}'}, status=500)


# ==============================================================================
# 5. VISTA DE TICKET TÉRMICO E IMPRESIÓN (POS 80mm / 58mm)
# ==============================================================================

@login_required
@requiere_roles(
    CustomUser.Roles.ADMIN,
    CustomUser.Roles.RECEPCIONISTA,
    CustomUser.Roles.MEDICO,
    CustomUser.Roles.PACIENTE,
)
def cita_ticket_view(request, codigo_cita):
    """
    Muestra el comprobante de la ficha médica en formato de ticket térmico POS (80mm o 58mm).
    Genera el código QR en tiempo real para verificar el ticket y realizar el check-in.
    """
    cita = get_object_or_404(
        CitaMedica.objects.select_related('paciente__persona', 'medico__persona', 'consultorio', 'consultorio__centro_medico'),
        codigo_cita=codigo_cita
    )

    # Validar permisos: admin, recepción, médico asignado o paciente dueño
    user = request.user
    is_admin_recep = user.is_superuser or user.role in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA]
    es_dueno = (user.role == CustomUser.Roles.PACIENTE and cita.paciente_id == user.id)
    es_medico_cita = (user.role == CustomUser.Roles.MEDICO and cita.medico_id == user.id)
    if not (is_admin_recep or es_dueno or es_medico_cita):
        messages.error(request, 'No tiene autorización para visualizar este comprobante.')
        return redirect('dashboard')

    sede = cita.consultorio.centro_medico if (cita.consultorio and cita.consultorio.centro_medico) else (cita.centro_medico or obtener_sede_activa(request))
    config_ticket = TicketConfig.get_solo(sede=sede)

    # Generar URL del QR (soporta devtunnels.ms, proxies, dominios públicos y fallback a IP local LAN)
    path_verif = reverse('cita_verificar_qr_view', kwargs={'codigo_cita': cita.codigo_cita})
    qr_url = obtener_url_qr(request, path_verif, token=cita.qr_codigo_seguro)

    # Generar imagen QR en Base64
    qr_base64 = ""
    if qrcode:
        try:
            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_M,
                box_size=4,
                border=1,
            )
            qr.add_data(qr_url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            buffer = io.BytesIO()
            img.save(buffer, format="PNG")
            qr_base64 = base64.b64encode(buffer.getvalue()).decode()
        except Exception:
            qr_base64 = ""

    context = {
        'cita': cita,
        'config': config_ticket,
        'sede': sede,
        'qr_base64': qr_base64,
        'qr_url': qr_url,
        'hoy_str': timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')
    }
    return render(request, 'clinica/citas/ticket_impresion.html', context)


@login_required
@requiere_roles(
    CustomUser.Roles.ADMIN,
    CustomUser.Roles.RECEPCIONISTA,
    CustomUser.Roles.MEDICO,
    CustomUser.Roles.PACIENTE,
)
def cita_ticket_png_view(request, codigo_cita):
    """
    Descarga directamente la imagen PNG del ticket de atención médica térmica.
    Permite guardarlo en el teléfono, imprimirlo o compartirlo por WhatsApp.
    """
    cita = get_object_or_404(
        CitaMedica.objects.select_related('paciente__persona', 'medico__persona', 'consultorio', 'consultorio__centro_medico'),
        codigo_cita=codigo_cita
    )

    user = request.user
    is_admin_recep = user.is_superuser or user.role in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA]
    es_dueno = (user.role == CustomUser.Roles.PACIENTE and cita.paciente_id == user.id)
    es_medico_cita = (user.role == CustomUser.Roles.MEDICO and cita.medico_id == user.id)
    if not (is_admin_recep or es_dueno or es_medico_cita):
        messages.error(request, 'No tiene autorización para descargar este comprobante.')
        return redirect('dashboard')

    sede = cita.consultorio.centro_medico if (cita.consultorio and cita.consultorio.centro_medico) else (cita.centro_medico or obtener_sede_activa(request))
    config_ticket = TicketConfig.get_solo(sede=sede)
    
    path_verif = reverse('cita_verificar_qr_view', kwargs={'codigo_cita': cita.codigo_cita})
    qr_url = obtener_url_qr(request, path_verif, token=cita.qr_codigo_seguro)

    png_buffer = generar_ticket_png(cita, config_ticket=config_ticket, sede=sede, qr_url=qr_url, request=request)
    
    filename = f"Ficha_Medica_{cita.numero_ficha:02d}_{cita.codigo_cita}.png"
    response = HttpResponse(png_buffer.getvalue(), content_type='image/png')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response['Content-Length'] = len(png_buffer.getvalue())
    return response


# ==============================================================================
# 6. VISTA DE VERIFICACIÓN PÚBLICA Y CHECK-IN CON QR
# ==============================================================================

def cita_verificar_qr_view(request, codigo_cita):
    """
    Página de verificación que se abre al escanear el Código QR del ticket.
    Exige y valida el token seguro `?t=<qr_codigo_seguro>` con `hmac.compare_digest`.
    - Si la abre el paciente desde su teléfono: Muestra su pase digital, consultorio y cuenta regresiva.
    - Si la abre una recepcionista logueada: Muestra botón para 'Confirmar Llegada a Sala de Espera' con 1 clic.
    """
    cita = get_object_or_404(
        CitaMedica.objects.select_related('paciente__persona', 'medico__persona', 'consultorio', 'consultorio__centro_medico'),
        codigo_cita=codigo_cita
    )

    token_recibido = (request.GET.get('t') or '').strip()
    token_esperado = (cita.qr_codigo_seguro or '').strip()
    if not token_recibido or not token_esperado or not hmac.compare_digest(token_recibido, token_esperado):
        return HttpResponse('Token de verificación QR inválido o faltante.', status=403)

    es_personal = False
    if request.user.is_authenticated:
        es_personal = (request.user.role in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA, CustomUser.Roles.MEDICO] or request.user.is_superuser)

    # Acción de check-in en recepción
    if request.method == 'POST' and es_personal:
        accion = request.POST.get('accion')
        if accion == 'confirmar_llegada':
            url_qr_segura = f"{reverse('cita_verificar_qr_view', kwargs={'codigo_cita': cita.codigo_cita})}?t={token_esperado}"
            if cita.estado != CitaMedica.Estados.PROGRAMADA:
                messages.warning(request, f'La cita no puede pasar a atención porque se encuentra en estado {cita.get_estado_display()}.')
                return redirect(url_qr_segura)

            pase_directo = request.POST.get('pase_directo') == '1'
            cita.estado = CitaMedica.Estados.EN_ESPERA if pase_directo else CitaMedica.Estados.EN_ESPERA_TRIAJE
            cita.fecha_confirmacion_llegada = timezone.now()
            cita.save(update_fields=['estado', 'fecha_confirmacion_llegada'])

            if pase_directo:
                registrar_log_auditoria(
                    request,
                    accion=LogAuditoria.Acciones.MODIFICACION,
                    modulo='Recepción - Check-in QR',
                    descripcion=f"Pase directo excepcional a sala de espera (sin triaje) para Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita})",
                    metadatos={'codigo_cita': cita.codigo_cita, 'pase_directo': True, 'hora_llegada': cita.fecha_confirmacion_llegada.isoformat()}
                )
                notificar_paciente_en_sala(cita)
                messages.success(request, f'¡Pase directo confirmado! La Ficha #{cita.numero_ficha:02d} ingresó a Sala de Espera de Consulta.')
            else:
                registrar_log_auditoria(
                    request,
                    accion=LogAuditoria.Acciones.MODIFICACION,
                    modulo='Recepción - Check-in QR',
                    descripcion=f"Confirmó la llegada y derivó a Triaje la Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita})",
                    metadatos={'codigo_cita': cita.codigo_cita, 'pase_directo': False, 'hora_llegada': cita.fecha_confirmacion_llegada.isoformat()}
                )
                notificar_paciente_en_triaje(cita)
                messages.success(request, f'¡Llegada confirmada! La Ficha #{cita.numero_ficha:02d} pasó a Espera de Triaje (Enfermería).')
            notificar_cita_en_sala_espera(cita, evento='llegada_confirmada')
            return redirect(url_qr_segura)

    sede = cita.consultorio.centro_medico if (cita.consultorio and cita.consultorio.centro_medico) else (cita.centro_medico or obtener_sede_activa(request))
    config_ticket = TicketConfig.get_solo(sede=sede)
    hoy = timezone.localdate()
    es_hoy = (cita.fecha == hoy)
    dias_restantes = (cita.fecha - hoy).days

    paciente_nombre = cita.paciente.persona.get_nombre_completo() if (hasattr(cita.paciente, 'persona') and cita.paciente.persona) else cita.paciente.email
    paciente_iniciales = "".join([part[0].upper() for part in paciente_nombre.split()[:2]]) or "PA"

    # Datos institucionales para guiar al paciente
    sede_nombre = getattr(sede, 'nombre', None) or config_ticket.titulo or 'Centro Médico Escóbar'
    sede_direccion = getattr(sede, 'direccion', None) or ''
    sede_telefono = getattr(sede, 'telefono', None) or getattr(config_ticket, 'telefono', '')
    sede_nit = getattr(sede, 'nit', None) or ''
    
    # Enlace a Google Maps para navegación GPS directa
    from urllib.parse import quote_plus, urlencode
    maps_url = f"https://www.google.com/maps/search/?api=1&query={quote_plus(sede_direccion)}" if sede_direccion else None

    # Enlace directo para añadir a Google Calendar desde el móvil
    google_cal_url = None
    try:
        start_dt = datetime.combine(cita.fecha, cita.hora_inicio)
        end_dt = datetime.combine(cita.fecha, cita.hora_fin)
        dr_nombre = cita.medico.persona.get_nombre_completo() if (hasattr(cita.medico, 'persona') and cita.medico.persona) else str(cita.medico)
        consultorio_nombre = f"{cita.consultorio.nombre} (Piso {cita.consultorio.piso})" if cita.consultorio else "Centro Médico"
        
        cal_params = {
            'action': 'TEMPLATE',
            'text': f"Ficha Médica #{cita.numero_ficha:02d} - {cita.tipo_atencion} - {sede_nombre}",
            'dates': f"{start_dt.strftime('%Y%m%dT%H%M%S')}/{end_dt.strftime('%Y%m%dT%H%M%S')}",
            'details': f"Cita Médica con {formatear_nombre_doctor(dr_nombre)}.\nEspecialidad: {cita.tipo_atencion}.\nConsultorio: {consultorio_nombre}.\nDirección: {sede_direccion}.\nCódigo de cita: {cita.codigo_cita}.",
            'location': f"{sede_nombre}, {consultorio_nombre}, {sede_direccion}",
        }
        google_cal_url = f"https://calendar.google.com/calendar/render?{urlencode(cal_params)}"
    except Exception:
        google_cal_url = None

    context = {
        'cita': cita,
        'config': config_ticket,
        'sede': sede,
        'sede_nombre': sede_nombre,
        'sede_direccion': sede_direccion,
        'sede_telefono': sede_telefono,
        'sede_nit': sede_nit,
        'maps_url': maps_url,
        'es_personal': es_personal,
        'es_hoy': es_hoy,
        'dias_restantes': dias_restantes,
        'paciente_nombre': paciente_nombre,
        'paciente_iniciales': paciente_iniciales,
        'google_cal_url': google_cal_url,
        'hoy_str': timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')
    }
    return render(request, 'clinica/citas/verificar_qr.html', context)


# ==============================================================================
# 7. GESTIÓN: CITAS PROGRAMADAS (PENDIENTES) E HISTORIAL
# ==============================================================================

@login_required
@requiere_roles(
    CustomUser.Roles.ADMIN,
    CustomUser.Roles.RECEPCIONISTA,
    CustomUser.Roles.MEDICO,
    CustomUser.Roles.PACIENTE,
)
def citas_programadas(request):
    """
    Listado de citas médicas pendientes y en sala de espera.
    Para Paciente: Muestra únicamente sus citas activas.
    Para Recepcionista y Admin:
      - Modo 'paciente' (o si accion='reprogramar'):
          * Buscador de paciente por C.I. o Nombre.
          * Al elegir paciente, muestra exclusivamente las citas activas de ese paciente.
      - Modo 'hoy':
          * Muestra todas las citas citadas para hoy en la clínica para el control de sala.
          * Permite confirmar llegada con 1 clic ("Pasar a Sala"), reimprimir ticket o cancelar.
    """
    user = request.user
    rol = getattr(user, 'role', '')
    is_paciente = (rol == CustomUser.Roles.PACIENTE)
    is_admin_recep = (rol in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA] or user.is_superuser)

    sede_actual = obtener_sede_activa(request)
    filtro_sede_citas = (Q(centro_medico=sede_actual) | Q(consultorio__centro_medico=sede_actual)) if sede_actual else Q()

    procesar_inasistencias_vencidas(
        user=user if (is_paciente or rol == CustomUser.Roles.MEDICO) else None,
        sede=sede_actual if not (is_paciente or rol == CustomUser.Roles.MEDICO) else None,
    )

    base_qs = CitaMedica.objects.select_related(
        'paciente__persona',
        'medico__persona',
        'consultorio__centro_medico',
        'centro_medico',
        'consulta_medica__receta_digital',
    ).filter(
        estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA]
    )
    if sede_actual and not is_paciente:
        base_qs = base_qs.filter(filtro_sede_citas)

    paciente_user, paciente_seleccionado = obtener_paciente_activo(request)
    modo = request.GET.get('modo', '')
    accion = request.GET.get('accion', '')
    hoy = timezone.localdate()

    # La Sala de Espera de Hoy ahora cuenta con su propio apartado independiente
    if modo == 'hoy' and is_admin_recep:
        return redirect('sala_espera')

    # Métricas de hoy en la sede física activa
    total_hoy_sala = base_qs.filter(fecha=hoy).count()
    total_hoy_triaje = base_qs.filter(fecha=hoy, estado=CitaMedica.Estados.EN_ESPERA_TRIAJE).count()
    total_hoy_espera = base_qs.filter(fecha=hoy, estado=CitaMedica.Estados.EN_ESPERA).count()
    total_hoy_programada = base_qs.filter(fecha=hoy, estado=CitaMedica.Estados.PROGRAMADA).count()

    if is_paciente:
        qs = base_qs.filter(paciente=user)
        modo = 'paciente'
    elif rol == CustomUser.Roles.MEDICO:
        qs = base_qs.filter(medico=user)
        modo = 'medico'
    else:
        # Recepción y Administrador
        if modo == 'hoy':
            qs = base_qs.filter(fecha=hoy)
        elif paciente_user:
            qs = base_qs.filter(paciente=paciente_user)
            modo = 'paciente'
        else:
            # En ventanilla, sí o sí se debe tener un paciente seleccionado para citas de paciente
            messages.warning(request, "Debe seleccionar un paciente en ventanilla para gestionar o reprogramar sus citas.")
            return redirect('agenda_hub')

        # Filtros adicionales en modo 'hoy'
        if modo == 'hoy':
            medico_filter = request.GET.get('medico_id')
            if medico_filter:
                qs = qs.filter(medico_id=medico_filter)
            estado_filter = request.GET.get('estado')
            if estado_filter:
                qs = qs.filter(estado=estado_filter)

    citas_ordenadas = qs.order_by('fecha', 'hora_inicio', 'numero_ficha')

    # Paginación estándar
    try:
        per_page = int(request.GET.get('per_page', 10))
        if per_page not in [5, 10, 25, 50]:
            per_page = 10
    except (ValueError, TypeError):
        per_page = 10

    paginator = Paginator(citas_ordenadas, per_page)
    page_number = request.GET.get('page')
    try:
        citas = paginator.page(page_number)
    except PageNotAnInteger:
        citas = paginator.page(1)
    except EmptyPage:
        citas = paginator.page(paginator.num_pages)

    medicos = _medicos_activos_sede(sede_actual)

    return render(request, 'clinica/citas/programadas.html', {
        'citas': citas,
        'is_paciente': is_paciente,
        'is_admin_recep': is_admin_recep,
        'paciente_seleccionado': paciente_seleccionado,
        'modo': modo,
        'accion': accion,
        'medicos': medicos,
        'hoy': hoy,
        'total_hoy_sala': total_hoy_sala,
        'total_hoy_triaje': total_hoy_triaje,
        'total_hoy_espera': total_hoy_espera,
        'total_hoy_programada': total_hoy_programada,
        'per_page': per_page,
        'sede_actual': sede_actual
    })


@login_required
@requiere_roles(
    CustomUser.Roles.ADMIN,
    CustomUser.Roles.RECEPCIONISTA,
    CustomUser.Roles.MEDICO,
    CustomUser.Roles.PACIENTE,
)
def citas_historial(request):
    """
    Historial de citas médicas ya concluidas, canceladas o no asistidas.
    Para Paciente: Muestra su historial personal de atenciones.
    Para Recepcionista y Admin:
      - Modo 'paciente' (por defecto):
          * Buscador de paciente por C.I. o Nombre.
          * Al elegir paciente, muestra el expediente histórico de ese paciente con métricas resumidas.
      - Modo 'global':
          * Auditoría institucional de todas las citas concluidas con filtros por fecha, médico y sede activa.
    """
    user = request.user
    rol = getattr(user, 'role', '')
    is_paciente = (rol == CustomUser.Roles.PACIENTE)
    is_admin_recep = (rol in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA] or user.is_superuser)
    sede_actual = obtener_sede_activa(request)
    filtro_sede_citas = (Q(centro_medico=sede_actual) | Q(consultorio__centro_medico=sede_actual)) if sede_actual else Q()

    procesar_inasistencias_vencidas(
        user=user if (is_paciente or rol == CustomUser.Roles.MEDICO) else None,
        sede=sede_actual if not (is_paciente or rol == CustomUser.Roles.MEDICO) else None,
    )

    base_qs = CitaMedica.objects.select_related(
        'paciente__persona',
        'medico__persona',
        'consultorio__centro_medico',
        'centro_medico',
        'consulta_medica__receta_digital',
    ).filter(
        estado__in=[
            CitaMedica.Estados.ATENDIDA,
            CitaMedica.Estados.CANCELADA,
            CitaMedica.Estados.NO_ASISTIO,
            CitaMedica.Estados.REPROGRAMADA,
        ]
    )

    paciente_user, paciente_seleccionado = obtener_paciente_activo(request)
    modo = request.GET.get('modo', '')
    stats_paciente = None

    if is_paciente:
        qs = base_qs.filter(paciente=user)
        modo = 'paciente'
        stats_paciente = qs.aggregate(
            total=Count('id'),
            atendidas=Count('id', filter=Q(estado=CitaMedica.Estados.ATENDIDA)),
            canceladas=Count('id', filter=Q(estado=CitaMedica.Estados.CANCELADA)),
            inasistencias=Count('id', filter=Q(estado=CitaMedica.Estados.NO_ASISTIO)),
            reprogramadas=Count('id', filter=Q(estado=CitaMedica.Estados.REPROGRAMADA)),
        )
    elif rol == CustomUser.Roles.MEDICO:
        qs = base_qs.filter(medico=user)
        modo = 'medico'
    else:
        # Recepción y Administrador
        if modo == 'global':
            qs = base_qs
            if sede_actual and not request.GET.get('todas_sedes'):
                qs = qs.filter(filtro_sede_citas)
            # Filtros globales
            medico_filter = request.GET.get('medico_id')
            if medico_filter:
                qs = qs.filter(medico_id=medico_filter)
            estado_filter = request.GET.get('estado')
            if estado_filter:
                qs = qs.filter(estado=estado_filter)
            fecha_desde = request.GET.get('fecha_desde')
            if fecha_desde:
                qs = qs.filter(fecha__gte=fecha_desde)
            fecha_hasta = request.GET.get('fecha_hasta')
            if fecha_hasta:
                qs = qs.filter(fecha__lte=fecha_hasta)
        elif paciente_user:
            qs = base_qs.filter(paciente=paciente_user)
            if sede_actual and not request.GET.get('todas_sedes'):
                qs = qs.filter(filtro_sede_citas)
            modo = 'paciente'
            stats_paciente = qs.aggregate(
                total=Count('id'),
                atendidas=Count('id', filter=Q(estado=CitaMedica.Estados.ATENDIDA)),
                canceladas=Count('id', filter=Q(estado=CitaMedica.Estados.CANCELADA)),
                inasistencias=Count('id', filter=Q(estado=CitaMedica.Estados.NO_ASISTIO)),
                reprogramadas=Count('id', filter=Q(estado=CitaMedica.Estados.REPROGRAMADA)),
            )
        else:
            messages.warning(request, "Debe seleccionar un paciente en ventanilla para consultar su historial clínico.")
            return redirect('agenda_hub')

    citas_ordenadas = qs.order_by('-fecha', '-hora_inicio')

    # Paginación
    try:
        per_page = int(request.GET.get('per_page', 10))
        if per_page not in [5, 10, 25, 50]:
            per_page = 10
    except (ValueError, TypeError):
        per_page = 10

    paginator = Paginator(citas_ordenadas, per_page)
    page_number = request.GET.get('page')
    try:
        citas = paginator.page(page_number)
    except PageNotAnInteger:
        citas = paginator.page(1)
    except EmptyPage:
        citas = paginator.page(paginator.num_pages)

    medicos = _medicos_activos_sede(None if request.GET.get('todas_sedes') else sede_actual)

    return render(request, 'clinica/citas/historial.html', {
        'citas': citas,
        'is_paciente': is_paciente,
        'is_admin_recep': is_admin_recep,
        'paciente_seleccionado': paciente_seleccionado,
        'modo': modo,
        'stats_paciente': stats_paciente,
        'medicos': medicos,
        'per_page': per_page
    })


@login_required
@requiere_roles(
    CustomUser.Roles.ADMIN,
    CustomUser.Roles.RECEPCIONISTA,
    CustomUser.Roles.MEDICO,
    CustomUser.Roles.PACIENTE,
)
@require_POST
def api_cita_cancelar(request, codigo_cita):
    """
    API JSON para cancelar una cita médica con motivo obligatorio.
    """
    try:
        body = json.loads(request.body.decode('utf-8'))
    except Exception:
        body = request.POST

    motivo = (body.get('motivo') or 'Cancelado por solicitud del usuario').strip()

    cita = get_object_or_404(CitaMedica, codigo_cita=codigo_cita)
    user = request.user
    is_admin_recep = user.is_superuser or user.role in [CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA]
    es_dueno = (user.role == CustomUser.Roles.PACIENTE and cita.paciente_id == user.id)
    es_medico_cita = (user.role == CustomUser.Roles.MEDICO and cita.medico_id == user.id)

    if not (is_admin_recep or es_dueno or es_medico_cita):
        return JsonResponse({'ok': False, 'mensaje': 'No tiene autorización para cancelar esta cita.'}, status=403)

    if cita.estado in [CitaMedica.Estados.ATENDIDA, CitaMedica.Estados.CANCELADA, CitaMedica.Estados.REPROGRAMADA]:
        return JsonResponse({'ok': False, 'mensaje': f'No es posible cancelar una cita que ya ha sido {cita.get_estado_display().lower()}.'}, status=400)

    cita.estado = CitaMedica.Estados.CANCELADA
    cita.motivo_cancelacion = motivo
    cita.save(update_fields=['estado', 'motivo_cancelacion'])

    registrar_log_auditoria(
        request,
        accion=LogAuditoria.Acciones.MODIFICACION,
        modulo='Citas Médicas - Cancelación',
        descripcion=f"Canceló Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita}). Motivo: {motivo}",
        metadatos={'codigo_cita': cita.codigo_cita, 'motivo': motivo}
    )
    notificar_cita_cancelada(cita, motivo=motivo)
    notificar_cita_en_sala_espera(cita, evento='cita_cancelada')

    return JsonResponse({'ok': True, 'mensaje': f'La Ficha Médica #{cita.numero_ficha:02d} ha sido cancelada.'})


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA)
@require_POST
def api_cita_confirmar_llegada(request, codigo_cita):
    """
    API JSON para confirmar la llegada del paciente en recepción.
    Por defecto transiciona PROGRAMADA -> EN_ESPERA_TRIAJE (derivación a Enfermería).
    Si se envía `pase_directo=True`, realiza pase directo excepcional a EN_ESPERA (auditado).
    """
    try:
        body = json.loads(request.body.decode('utf-8')) if request.body else {}
    except Exception:
        body = request.POST
    raw_directo = body.get('pase_directo', request.POST.get('pase_directo', False))
    pase_directo = str(raw_directo).strip().lower() in ('1', 'true', 'yes', 'si', 'sí')

    cita = get_object_or_404(CitaMedica, codigo_cita=codigo_cita)
    if cita.estado != CitaMedica.Estados.PROGRAMADA:
        return JsonResponse({'ok': False, 'mensaje': f'La ficha médica ya está en estado {cita.get_estado_display()}.'}, status=400)

    cita.estado = CitaMedica.Estados.EN_ESPERA if pase_directo else CitaMedica.Estados.EN_ESPERA_TRIAJE
    cita.fecha_confirmacion_llegada = timezone.now()
    cita.save(update_fields=['estado', 'fecha_confirmacion_llegada'])

    if pase_directo:
        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.MODIFICACION,
            modulo='Recepción - Control en Sala',
            descripcion=f"Pase directo excepcional (sin triaje) de Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita}) a Sala de Espera",
            metadatos={'codigo_cita': cita.codigo_cita, 'pase_directo': True, 'hora_llegada': cita.fecha_confirmacion_llegada.isoformat()}
        )
        notificar_paciente_en_sala(cita)
        mensaje_ok = f'¡Pase directo confirmado! Ficha #{cita.numero_ficha:02d} pasó a Sala de Espera de Consulta.'
    else:
        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.MODIFICACION,
            modulo='Recepción - Control en Sala',
            descripcion=f"Confirmó la llegada y derivó a Triaje la Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita})",
            metadatos={'codigo_cita': cita.codigo_cita, 'pase_directo': False, 'hora_llegada': cita.fecha_confirmacion_llegada.isoformat()}
        )
        notificar_paciente_en_triaje(cita)
        mensaje_ok = f'¡Llegada confirmada! Ficha #{cita.numero_ficha:02d} pasó a Espera de Triaje (Enfermería).'

    notificar_cita_en_sala_espera(cita, evento='llegada_confirmada')

    return JsonResponse({
        'ok': True,
        'mensaje': mensaje_ok,
        'codigo_cita': cita.codigo_cita,
        'nuevo_estado': cita.estado,
        'nuevo_estado_display': cita.get_estado_display(),
        'pase_directo': pase_directo,
    })


# ==============================================================================
# 8. SALA DE ESPERA DE HOY (TABLERO DE TURNOS TIPO BANCO / TV)
# ==============================================================================

def _nombre_paciente_sala(cita, puede_gestionar):
    """Retorna el nombre completo para personal operativo o versión abreviada para pacientes."""
    persona = getattr(cita.paciente, 'persona', None)
    if not persona:
        return cita.paciente.email if puede_gestionar else 'Paciente'
    if puede_gestionar:
        return persona.get_nombre_completo()
    primer_nombre = (persona.nombres or '').strip().split(' ')[0]
    inicial_ap = f" {persona.apellido_paterno[0].upper()}." if persona.apellido_paterno else ''
    return f"{primer_nombre}{inicial_ap}".strip() or 'Paciente'


_PRIORIDAD_RANK = {
    'URGENTE': 0,
    'PREFERENTE': 1,
    'NORMAL': 2,
}


def _obtener_triaje_seguro(cita):
    try:
        return cita.registro_triaje
    except (ObjectDoesNotExist, AttributeError):
        return None


def _serializar_ficha_sala(cita, puede_gestionar):
    """Serializa una cita del día para el tablero de Sala de Espera."""
    med_persona = getattr(cita.medico, 'persona', None)
    medico_nombre = med_persona.get_nombre_completo() if med_persona else cita.medico.email
    servicio = cita.especialidad.nombre if cita.especialidad else (cita.tipo_atencion or 'Consulta General')
    consultorio = cita.consultorio.nombre if cita.consultorio else 'Consultorio General'
    piso = f"Piso {cita.consultorio.piso}" if cita.consultorio else ''
    triaje = _obtener_triaje_seguro(cita)
    return {
        'codigo_cita': cita.codigo_cita,
        'numero_ficha': cita.numero_ficha,
        'ficha_label': f"#{cita.numero_ficha:02d}",
        'estado': cita.estado,
        'estado_display': cita.get_estado_display(),
        'hora_inicio': cita.hora_inicio.strftime('%H:%M'),
        'hora_fin': cita.hora_fin.strftime('%H:%M'),
        'servicio': servicio,
        'consultorio': consultorio,
        'piso': piso,
        'medico': formatear_nombre_doctor(medico_nombre),
        'paciente': _nombre_paciente_sala(cita, puede_gestionar),
        'hora_actualizacion': timezone.localtime(cita.fecha_actualizacion).strftime('%H:%M'),
        'url_atender': reverse('atender_consulta', kwargs={'codigo_cita': cita.codigo_cita}),
        'tiene_triaje': bool(triaje),
        'prioridad': triaje.nivel_prioridad if triaje else None,
        'prioridad_display': triaje.get_nivel_prioridad_display() if triaje else None,
        'puntaje_difuso': float(triaje.puntaje_difuso) if (triaje and triaje.puntaje_difuso is not None and puede_gestionar) else None,
        'alerta_diastolica': bool(triaje.alerta_diastolica) if (triaje and puede_gestionar) else False,
        'prioridad_manual': bool(triaje.prioridad_manual) if (triaje and puede_gestionar) else False,
        'es_menor_edad': bool(triaje.es_menor_edad) if (triaje and puede_gestionar) else False,
    }


def _orden_prioridad_en_espera(cita):
    triaje = _obtener_triaje_seguro(cita)
    rank = _PRIORIDAD_RANK.get(triaje.nivel_prioridad, 3) if triaje else 3
    puntaje = float(triaje.puntaje_difuso) if (triaje and triaje.puntaje_difuso is not None) else -1.0
    llegada = cita.fecha_confirmacion_llegada or cita.fecha_creacion
    return (rank, -puntaje, llegada, cita.hora_inicio, cita.numero_ficha)


def _construir_payload_sala_espera(request):
    """Construye los datos en tiempo real de la Sala de Espera de Hoy para la sede activa."""
    user = request.user
    rol = getattr(user, 'role', '')
    puede_gestionar = (
        rol in [
            CustomUser.Roles.ADMIN,
            CustomUser.Roles.RECEPCIONISTA,
            CustomUser.Roles.ENFERMERIA,
            CustomUser.Roles.MEDICO,
        ]
        or user.is_superuser
    )
    puede_gestionar_sala = (
        rol in [
            CustomUser.Roles.ADMIN,
            CustomUser.Roles.RECEPCIONISTA,
            CustomUser.Roles.MEDICO,
        ]
        or user.is_superuser
    )
    sede_actual = obtener_sede_activa(request)
    hoy = timezone.localdate()

    procesar_inasistencias_vencidas(sede=sede_actual)

    qs = CitaMedica.objects.select_related(
        'paciente__persona',
        'medico__persona',
        'consultorio',
        'especialidad',
        'registro_triaje',
    ).filter(
        fecha=hoy,
    ).exclude(
        estado__in=[CitaMedica.Estados.CANCELADA, CitaMedica.Estados.REPROGRAMADA]
    )

    if sede_actual:
        qs = qs.filter(_filtro_sede_citas(sede_actual))

    medico_id = (request.GET.get('medico_id') or '').strip()
    consultorio_id = (request.GET.get('consultorio_id') or '').strip()
    if medico_id.isdigit():
        qs = qs.filter(medico_id=int(medico_id))
    if consultorio_id.isdigit():
        qs = qs.filter(consultorio_id=int(consultorio_id))

    citas_hoy = list(qs)

    en_atencion = sorted(
        [c for c in citas_hoy if c.estado == CitaMedica.Estados.EN_ATENCION],
        key=lambda c: (c.fecha_actualizacion, c.hora_inicio, c.numero_ficha),
        reverse=True,
    )
    en_espera = sorted(
        [c for c in citas_hoy if c.estado == CitaMedica.Estados.EN_ESPERA],
        key=_orden_prioridad_en_espera,
    )
    en_triaje = sorted(
        [c for c in citas_hoy if c.estado == CitaMedica.Estados.EN_ESPERA_TRIAJE],
        key=lambda c: (c.fecha_confirmacion_llegada or c.fecha_creacion, c.hora_inicio, c.numero_ficha),
    )
    programadas = sorted(
        [c for c in citas_hoy if c.estado == CitaMedica.Estados.PROGRAMADA],
        key=lambda c: (c.hora_inicio, c.numero_ficha),
    )
    por_pasar = en_espera + en_triaje + programadas

    ya_pasaron = sorted(
        [c for c in citas_hoy if c.estado in [CitaMedica.Estados.ATENDIDA, CitaMedica.Estados.NO_ASISTIO]],
        key=lambda c: (c.fecha_actualizacion, c.hora_inicio, c.numero_ficha),
        reverse=True,
    )

    return {
        'sede_nombre': sede_actual.nombre if sede_actual else 'Centro Médico Escóbar',
        'fecha': hoy.strftime('%d/%m/%Y'),
        'hora_servidor': timezone.localtime(timezone.now()).strftime('%H:%M:%S'),
        'puede_gestionar': puede_gestionar,
        'puede_gestionar_sala': puede_gestionar_sala,
        'en_atencion': [_serializar_ficha_sala(c, puede_gestionar) for c in en_atencion],
        'en_triaje': [_serializar_ficha_sala(c, puede_gestionar) for c in en_triaje],
        'por_pasar': [_serializar_ficha_sala(c, puede_gestionar) for c in por_pasar],
        'ya_pasaron': [_serializar_ficha_sala(c, puede_gestionar) for c in ya_pasaron],
        'conteos': {
            'en_atencion': len(en_atencion),
            'en_espera': len(en_espera),
            'en_triaje': len(en_triaje),
            'programadas': len(programadas),
            'por_pasar': len(por_pasar),
            'atendidas': sum(1 for c in ya_pasaron if c.estado == CitaMedica.Estados.ATENDIDA),
            'no_asistio': sum(1 for c in ya_pasaron if c.estado == CitaMedica.Estados.NO_ASISTIO),
            'ya_pasaron': len(ya_pasaron),
            'total_hoy': len(citas_hoy),
        },
    }


@login_required
@requiere_roles(
    CustomUser.Roles.ADMIN,
    CustomUser.Roles.RECEPCIONISTA,
    CustomUser.Roles.ENFERMERIA,
    CustomUser.Roles.MEDICO,
)
def sala_espera_view(request):
    """
    Apartado dedicado de Sala de Espera de Hoy con tablero tipo pantalla de banco/hospital.
    Muestra el turno actual en atención, las próximas fichas por pasar y las fichas que ya pasaron.
    """
    sede_actual = obtener_sede_activa(request)
    hoy = timezone.localdate()
    procesar_inasistencias_vencidas(sede=sede_actual)
    payload = _construir_payload_sala_espera(request)

    medicos = _medicos_activos_sede(sede_actual)
    consultorios = Consultorio.objects.filter(activo=True, eliminado=False)
    if sede_actual:
        consultorios = consultorios.filter(centro_medico=sede_actual)
    consultorios = consultorios.order_by('piso', 'nombre')

    user = request.user
    rol = getattr(user, 'role', '')
    es_admin = (rol == CustomUser.Roles.ADMIN or user.is_superuser)
    es_medico = (rol == CustomUser.Roles.MEDICO)
    es_recepcion = (rol == CustomUser.Roles.RECEPCIONISTA)
    es_enfermeria = (rol == CustomUser.Roles.ENFERMERIA)
    puede_gestionar_sala = (
        rol in [
            CustomUser.Roles.ADMIN,
            CustomUser.Roles.RECEPCIONISTA,
            CustomUser.Roles.MEDICO,
        ]
        or user.is_superuser
    )

    return render(request, 'clinica/agenda/sala_espera.html', {
        'sede_actual': sede_actual,
        'hoy': hoy,
        'sala_data': payload,
        'sala_data_json': json.dumps(payload, ensure_ascii=False),
        'puede_gestionar': payload['puede_gestionar'],
        'puede_gestionar_sala': puede_gestionar_sala,
        'user_role': rol,
        'es_admin': es_admin,
        'es_medico': es_medico,
        'es_recepcion': es_recepcion,
        'es_enfermeria': es_enfermeria,
        'medicos': medicos,
        'consultorios': consultorios,
        'medico_filtro': (request.GET.get('medico_id') or '').strip(),
        'consultorio_filtro': (request.GET.get('consultorio_id') or '').strip(),
    })


@login_required
@requiere_roles(
    CustomUser.Roles.ADMIN,
    CustomUser.Roles.RECEPCIONISTA,
    CustomUser.Roles.ENFERMERIA,
    CustomUser.Roles.MEDICO,
)
def api_sala_espera_datos(request):
    """Retorna el estado en tiempo real de las fichas del día para refresco del tablero."""
    payload = _construir_payload_sala_espera(request)
    return JsonResponse({
        'ok': True,
        'mensaje': 'Tablero actualizado.',
        'data': payload,
    })


@login_required
@requiere_roles(
    CustomUser.Roles.ADMIN,
    CustomUser.Roles.RECEPCIONISTA,
    CustomUser.Roles.ENFERMERIA,
    CustomUser.Roles.MEDICO,
)
@require_POST
@transaction.atomic
def api_sala_espera_cambiar_estado(request, codigo_cita):
    """
    Actualiza el estado de una ficha en la Sala de Espera de Hoy con bloqueo de concurrencia.
    Permite confirmar llegada (EN_ESPERA), llamar a consultorio (EN_ATENCION), finalizar (ATENDIDA)
    o marcar inasistencia (NO_ASISTIO).
    """
    try:
        body = json.loads(request.body.decode('utf-8')) if request.body else {}
    except Exception:
        body = request.POST
    nuevo_estado = str(body.get('estado') or request.POST.get('estado') or '').strip().upper()

    transiciones = {
        CitaMedica.Estados.PROGRAMADA: {
            CitaMedica.Estados.EN_ESPERA_TRIAJE,
            CitaMedica.Estados.EN_ESPERA,
            CitaMedica.Estados.EN_ATENCION,
            CitaMedica.Estados.NO_ASISTIO,
        },
        CitaMedica.Estados.EN_ESPERA_TRIAJE: {
            CitaMedica.Estados.PROGRAMADA,
            CitaMedica.Estados.EN_ESPERA,
            CitaMedica.Estados.EN_ATENCION,
            CitaMedica.Estados.NO_ASISTIO,
        },
        CitaMedica.Estados.EN_ESPERA: {
            CitaMedica.Estados.PROGRAMADA,
            CitaMedica.Estados.EN_ESPERA_TRIAJE,
            CitaMedica.Estados.EN_ATENCION,
            CitaMedica.Estados.NO_ASISTIO,
        },
        CitaMedica.Estados.EN_ATENCION: {
            CitaMedica.Estados.ATENDIDA,
            CitaMedica.Estados.EN_ESPERA,
            CitaMedica.Estados.NO_ASISTIO,
        },
    }

    cita = get_object_or_404(
        CitaMedica.objects.select_for_update().select_related('consultorio', 'paciente__persona', 'medico__persona', 'registro_triaje'),
        codigo_cita=codigo_cita,
    )

    sede_actual = obtener_sede_activa(request)
    sede_cita_id = cita.centro_medico_id or (cita.consultorio.centro_medico_id if cita.consultorio else None)
    if sede_actual and sede_cita_id and sede_cita_id != sede_actual.id:
        return JsonResponse({'ok': False, 'mensaje': 'La ficha seleccionada pertenece a otra sede.'}, status=403)

    estado_anterior = cita.estado
    permitidos = transiciones.get(estado_anterior, set())
    if nuevo_estado not in permitidos:
        return JsonResponse(
            {'ok': False, 'mensaje': f'No se puede pasar la ficha #{cita.numero_ficha:02d} de {cita.get_estado_display()} a {nuevo_estado}.'},
            status=400,
        )

    tiene_triaje = _obtener_triaje_seguro(cita) is not None
    es_pase_directo = (
        estado_anterior in (CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE)
        and nuevo_estado == CitaMedica.Estados.EN_ESPERA
        and not tiene_triaje
    )

    ahora = timezone.now()
    cita.estado = nuevo_estado
    campos = ['estado', 'fecha_actualizacion']
    if nuevo_estado in (CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA, CitaMedica.Estados.EN_ATENCION) and not cita.fecha_confirmacion_llegada:
        cita.fecha_confirmacion_llegada = ahora
        campos.append('fecha_confirmacion_llegada')
    cita.save(update_fields=campos)

    mensajes_estado = {
        CitaMedica.Estados.PROGRAMADA: f'Ficha #{cita.numero_ficha:02d} devuelta a estado Programada.',
        CitaMedica.Estados.EN_ESPERA_TRIAJE: f'Ficha #{cita.numero_ficha:02d} derivada a Espera de Triaje (Enfermería).',
        CitaMedica.Estados.EN_ESPERA: (
            f'Pase directo excepcional: Ficha #{cita.numero_ficha:02d} pasó a Sala de Espera sin triaje.'
            if es_pase_directo else f'Ficha #{cita.numero_ficha:02d} confirmada en Sala de Espera.'
        ),
        CitaMedica.Estados.EN_ATENCION: f'Llamando a Ficha #{cita.numero_ficha:02d} a consultorio.',
        CitaMedica.Estados.ATENDIDA: f'Atención de Ficha #{cita.numero_ficha:02d} finalizada.',
        CitaMedica.Estados.NO_ASISTIO: f'Ficha #{cita.numero_ficha:02d} marcada como No Asistió.',
    }

    metadatos_log = {'codigo_cita': cita.codigo_cita, 'estado_anterior': estado_anterior, 'nuevo_estado': nuevo_estado}
    if es_pase_directo:
        metadatos_log['pase_directo'] = True

    registrar_log_auditoria(
        request,
        accion=LogAuditoria.Acciones.MODIFICACION,
        modulo='Sala de Espera',
        descripcion=(
            f"Pase directo excepcional (sin triaje) de Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita}) a Sala de Espera"
            if es_pase_directo
            else f"Actualizó Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita}) a estado {cita.get_estado_display()}"
        ),
        metadatos=metadatos_log,
    )
    if nuevo_estado == CitaMedica.Estados.EN_ESPERA_TRIAJE:
        notificar_paciente_en_triaje(cita)
    elif nuevo_estado == CitaMedica.Estados.EN_ESPERA:
        notificar_paciente_en_sala(cita)
    elif nuevo_estado == CitaMedica.Estados.EN_ATENCION:
        notificar_paciente_llamado(cita)

    notificar_cita_en_sala_espera(cita, evento='estado_actualizado')

    return JsonResponse({
        'ok': True,
        'mensaje': mensajes_estado.get(nuevo_estado, 'Estado actualizado.'),
        'data': _construir_payload_sala_espera(request),
    })


# ==============================================================================
# 9. DIRECTORIO DE PACIENTES (RECEPCIÓN Y ADMIN)
# ==============================================================================

@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA)
def directorio_pacientes(request):
    """Redirige la ruta legada al directorio unificado de pacientes."""
    from django.urls import reverse
    q = request.GET.get('q', '').strip()
    destino = reverse('gestion_pacientes')
    if q:
        from urllib.parse import urlencode
        return redirect(f"{destino}?{urlencode({'q': q})}")
    return redirect(destino)
