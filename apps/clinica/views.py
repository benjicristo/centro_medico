import re
import json
from collections import defaultdict
from datetime import datetime, date, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.http import JsonResponse
from django.utils import timezone
from django.db import transaction
from django.db.models import Count, Q, Prefetch

from apps.usuarios.models import CustomUser
from apps.usuarios.decorators import requiere_roles
from apps.auditoria.services import registrar_log_auditoria
from apps.auditoria.models import LogAuditoria

from .models import (
    CentroMedico, PisoEstablecimiento, Consultorio, ReportHeaderConfig, TipoConsultorio,
    HorarioMedico, HorarioNoDisponible, TicketConfig, CitaMedica,
    Especialidad, MedicoEspecialidad
)
from .forms import (
    CentroMedicoForm, ConsultorioForm, ReportHeaderConfigForm, TipoConsultorioForm,
    HorarioMedicoForm, HorarioNoDisponibleForm, TicketConfigForm, EspecialidadForm
)
from .helpers import obtener_sede_activa, es_superadmin_global, obtener_sede_asignada_usuario


def _validar_y_normalizar_pisos(pisos_raw, centro_existente=None):
    """
    Valida el JSON del editor 2D de pisos y salas.
    Retorna (pisos_normalizados, error_msg).
    """
    if not pisos_raw:
        return None, None
    try:
        datos = json.loads(pisos_raw)
    except (ValueError, TypeError):
        return None, "El formato de la estructura de pisos es inválido."

    if not isinstance(datos, list) or not datos:
        return None, "Debe configurar al menos un nivel en el establecimiento."

    vistos = set()
    normalizados = []
    for item in datos:
        if not isinstance(item, dict):
            continue
        try:
            num = int(item.get('numero_piso', 0))
            salas = int(item.get('cantidad_salas', 0) or 0)
        except (ValueError, TypeError):
            return None, "Los valores de piso y cantidad de salas deben ser numéricos."
        if num < 0 or num > 50:
            return None, "El número de piso debe estar entre 0 (Planta Baja) y 50."
        if num in vistos:
            continue
        vistos.add(num)
        habilitado = bool(item.get('habilitado', False))
        if not habilitado:
            salas = 0
        elif salas < 1 or salas > 200:
            nombre_p = 'Planta Baja' if num == 0 else f'Piso {num}'
            return None, f"{nombre_p} está habilitado y debe tener entre 1 y 200 salas."
        normalizados.append({
            'numero_piso': num,
            'nombre': 'Planta Baja' if num == 0 else f'Piso {num}',
            'habilitado': habilitado,
            'cantidad_salas': salas,
        })

    habilitados = [p for p in normalizados if p['habilitado']]
    if not habilitados:
        return None, "Debe habilitar al menos un piso o planta baja para el establecimiento."

    if centro_existente and centro_existente.pk:
        cons_por_piso = dict(
            Consultorio.objects.filter(centro_medico=centro_existente, eliminado=False)
            .values('piso')
            .annotate(total=Count('id'))
            .values_list('piso', 'total')
        )
        mapa_nuevos = {p['numero_piso']: p for p in normalizados}
        for piso_num, cant_activos in cons_por_piso.items():
            if cant_activos <= 0:
                continue
            nombre_p = 'Planta Baja' if piso_num == 0 else f'Piso {piso_num}'
            cfg = mapa_nuevos.get(piso_num)
            if not cfg or not cfg['habilitado']:
                return None, f"No puede deshabilitar {nombre_p} porque tiene {cant_activos} consultorio(s) activo(s)."
            if cfg['cantidad_salas'] < cant_activos:
                return None, f"{nombre_p} tiene {cant_activos} consultorio(s) registrado(s); no puede reducir su capacidad a {cfg['cantidad_salas']}."

    normalizados.sort(key=lambda x: x['numero_piso'])
    return normalizados, None


def _guardar_estructura_pisos(centro, pisos_normalizados):
    """Guarda los niveles normalizados en PisoEstablecimiento y sincroniza totales en CentroMedico."""
    if not pisos_normalizados:
        if not centro.pisos_config.exists():
            n_pisos = max(int(centro.numero_pisos or 1), 1)
            total = max(int(centro.total_salas or 1), 1)
            base, resto = divmod(total, n_pisos)
            for idx in range(n_pisos):
                PisoEstablecimiento.objects.create(
                    centro_medico=centro,
                    numero_piso=idx,
                    nombre='Planta Baja' if idx == 0 else f'Piso {idx}',
                    habilitado=True,
                    cantidad_salas=base + (1 if idx < resto else 0),
                )
        return

    numeros_activos = []
    for p in pisos_normalizados:
        numeros_activos.append(p['numero_piso'])
        PisoEstablecimiento.objects.update_or_create(
            centro_medico=centro,
            numero_piso=p['numero_piso'],
            defaults={
                'nombre': p['nombre'],
                'habilitado': p['habilitado'],
                'cantidad_salas': p['cantidad_salas'],
            },
        )
    centro.pisos_config.exclude(numero_piso__in=numeros_activos).delete()
    centro.sincronizar_totales_desde_pisos(save=True)


# Función para la gestión de sedes del centro médico
@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def clinica_sedes(request):
    """
    Gestiona la creación, edición y visualización del listado de sedes del Centro Médico.

    Flujo de ejecución:
    1. Si la petición incluye `?edit=<id>`, activa el modo edición para modificar la sede correspondiente.
    2. En peticiones POST:
       - Procesa el formulario `CentroMedicoForm` incluyendo el logo institucional y geolocalización.
       - Si la sede se marca como principal, desmarca automáticamente la sede principal anterior.
       - Muestra un mensaje de confirmación y redirige a la gestión de sedes.
    3. Separa la sede principal de las subsedes para su correcta jerarquización visual.

    Parámetros:
        request (HttpRequest): Petición HTTP con datos del formulario o parámetros GET.

    Retorna:
        HttpResponse: Render del template 'clinica/sedes.html'.
    """
    es_superadmin = es_superadmin_global(request.user)
    sede_asignada = None if es_superadmin else obtener_sede_asignada_usuario(request.user)

    edit_mode = False
    abrir_modal_form = False
    error_pisos = None
    instance = None
    
    edit_id = request.GET.get('edit')
    if not es_superadmin:
        # Un Administrador de Sede solo puede editar su propio establecimiento
        if not sede_asignada:
            messages.error(request, "Tu cuenta de administrador no tiene un establecimiento asignado.")
            return redirect('dashboard')
        if edit_id and str(edit_id) != str(sede_asignada.pk):
            messages.error(request, "No tienes permisos para modificar otro establecimiento.")
            return redirect('clinica_sedes')
        instance = sede_asignada
        edit_mode = bool(edit_id)
    elif edit_id:
        try:
            instance = CentroMedico.objects.get(pk=edit_id)
            edit_mode = True
        except CentroMedico.DoesNotExist:
            messages.error(request, "El Centro Médico que intenta editar no existe.")
            return redirect('clinica_sedes')
            
    if edit_mode:
        abrir_modal_form = True

    if request.method == 'POST':
        pisos_raw = (request.POST.get('pisos_config_json') or '').strip()
        pisos_normalizados, error_pisos = _validar_y_normalizar_pisos(pisos_raw, centro_existente=instance)

        post_data = request.POST.copy()
        if pisos_normalizados:
            habilitados = [p for p in pisos_normalizados if p['habilitado']]
            post_data['numero_pisos'] = str(len(habilitados))
            post_data['total_salas'] = str(max(sum(p['cantidad_salas'] for p in habilitados), 1))

        if not es_superadmin and instance:
            # Impedir que un Admin de sede secundaria altere es_principal o activo
            post_data['es_principal'] = 'on' if instance.es_principal else ''
            post_data['activo'] = 'on' if instance.activo else ''

        # Normalizar coma decimal en coordenadas antes de validar
        for coord_key in ('latitud', 'longitud'):
            if coord_key in post_data and post_data[coord_key]:
                post_data[coord_key] = post_data[coord_key].replace(',', '.').strip()

        form = CentroMedicoForm(post_data, request.FILES, instance=instance)
        if not error_pisos and form.is_valid():
            with transaction.atomic():
                if not es_superadmin and instance:
                    form.instance.es_principal = instance.es_principal
                    form.instance.activo = instance.activo
                elif form.cleaned_data.get('es_principal'):
                    CentroMedico.objects.filter(es_principal=True).exclude(pk=getattr(instance, 'pk', None)).update(es_principal=False)
                elif not CentroMedico.objects.filter(es_principal=True, eliminado=False).exclude(pk=getattr(instance, 'pk', None)).exists():
                    # Si es la primera sede del sistema, marcarla automáticamente como principal
                    form.instance.es_principal = True
                centro = form.save(commit=True)
                _guardar_estructura_pisos(centro, pisos_normalizados)
            
            estado_txt = "modificado" if edit_mode else "registrado"
            messages.success(request, f"Centro Médico '{centro.nombre}' {estado_txt} con éxito.")
            
            accion = LogAuditoria.Acciones.MODIFICACION if edit_mode else LogAuditoria.Acciones.CREACION
            desc = f"{'Modificó' if edit_mode else 'Registró'} la sede / centro médico '{centro.nombre}'"
            metadatos = {
                'id': centro.id,
                'nombre': centro.nombre,
                'direccion': centro.direccion,
                'telefono': centro.telefono,
                'numero_pisos': centro.numero_pisos,
                'total_salas': centro.total_salas,
                'fecha_creacion': centro.fecha_creacion.isoformat() if centro.fecha_creacion else None,
                'es_principal': centro.es_principal,
                'activo': centro.activo
            }
            registrar_log_auditoria(request, accion=accion, modulo='Clínica - Sedes', descripcion=desc, metadatos=metadatos)

            return redirect('clinica_sedes')
        else:
            # Mantener el modal abierto mostrando los errores directamente en el formulario
            abrir_modal_form = True
    else:
        form = CentroMedicoForm(instance=instance)
        
    estado = request.GET.get('estado', '') if es_superadmin else ''
    is_admin = (request.user.is_superuser or request.user.role == CustomUser.Roles.ADMIN)
    sede_activa = obtener_sede_activa(request)
    sede_actual_id = sede_activa.pk if sede_activa else None

    sedes_base_qs = CentroMedico.objects.filter(eliminado=False).prefetch_related('telefonos', 'pisos_config').annotate(
        consultorios_activos=Count('consultorios', filter=Q(consultorios__eliminado=False), distinct=True)
    )

    if not es_superadmin:
        sedes_eliminadas = []
        principal = sedes_base_qs.filter(pk=sede_asignada.pk).first() if sede_asignada else None
        sub_sedes = []
        total_activas = 1 if (principal and principal.activo) else 0
        total_inactivas = 0 if total_activas else 1
        total_eliminadas = 0
    elif estado == 'papelera' and is_admin:
        sedes_eliminadas = CentroMedico.objects.filter(eliminado=True).prefetch_related('telefonos', 'pisos_config').order_by('-fecha_eliminacion')
        principal = None
        sub_sedes = []
        total_activas = CentroMedico.objects.filter(activo=True, eliminado=False).count()
        total_inactivas = CentroMedico.objects.filter(activo=False, eliminado=False).count()
        total_eliminadas = CentroMedico.objects.filter(eliminado=True).count()
    else:
        sedes_eliminadas = []
        principal = (
            sedes_base_qs.filter(es_principal=True).first()
            or sedes_base_qs.first()
        )
        sub_sedes_qs = sedes_base_qs.filter(es_principal=False)
        if principal:
            sub_sedes_qs = sub_sedes_qs.exclude(pk=principal.pk)
        sub_sedes = list(sub_sedes_qs)
        total_activas = CentroMedico.objects.filter(activo=True, eliminado=False).count()
        total_inactivas = CentroMedico.objects.filter(activo=False, eliminado=False).count()
        total_eliminadas = CentroMedico.objects.filter(eliminado=True).count()

    sedes_visibles = ([principal] if principal else []) + list(sub_sedes)
    total_pisos_red = 0
    total_salas_red = 0
    total_consultorios_red = 0
    for s_obj in sedes_visibles:
        salas_impl = getattr(s_obj, 'consultorios_activos', None)
        if salas_impl is None:
            salas_impl = s_obj.consultorios.filter(eliminado=False).count()
        s_obj.salas_implementadas = salas_impl
        cap_total = max(int(s_obj.total_salas or 0), 0)
        s_obj.capacidad_pct = min(round((salas_impl / cap_total) * 100), 100) if cap_total > 0 else 0
        total_pisos_red += int(s_obj.numero_pisos or 0)
        total_salas_red += cap_total
        total_consultorios_red += salas_impl

    if request.method == 'POST' and request.POST.get('pisos_config_json'):
        try:
            pisos_iniciales = json.loads(request.POST.get('pisos_config_json'))
        except (ValueError, TypeError):
            pisos_iniciales = [{'numero_piso': 0, 'nombre': 'Planta Baja', 'habilitado': True, 'cantidad_salas': 4}]
        ocupacion_pisos = {}
    elif instance and instance.pk:
        pisos_iniciales = instance.obtener_pisos_estructura()
        ocupacion_pisos = dict(
            Consultorio.objects.filter(centro_medico=instance, eliminado=False)
            .values('piso')
            .annotate(total=Count('id'))
            .values_list('piso', 'total')
        )
    else:
        pisos_iniciales = [{'numero_piso': 0, 'nombre': 'Planta Baja', 'habilitado': True, 'cantidad_salas': 4}]
        ocupacion_pisos = {}

    es_sistema_vacio = es_superadmin and not CentroMedico.objects.filter(eliminado=False).exists()
            
    return render(request, 'clinica/sedes.html', {
        'form': form,
        'principal': principal,
        'sub_sedes': sub_sedes,
        'sedes_eliminadas': sedes_eliminadas,
        'estado_actual': estado,
        'total_activas': total_activas,
        'total_inactivas': total_inactivas,
        'total_eliminadas': total_eliminadas,
        'total_pisos_red': total_pisos_red,
        'total_salas_red': total_salas_red,
        'total_consultorios_red': total_consultorios_red,
        'sede_actual_id': sede_actual_id,
        'edit_mode': edit_mode,
        'abrir_modal_form': abrir_modal_form,
        'error_pisos': error_pisos,
        'is_admin': is_admin,
        'es_superadmin': es_superadmin,
        'es_sistema_vacio': es_sistema_vacio,
        'pisos_iniciales_json': json.dumps(pisos_iniciales, ensure_ascii=False),
        'ocupacion_pisos_json': json.dumps(ocupacion_pisos, ensure_ascii=False),
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_sede_toggle_activo(request, pk):
    """
    Alterna el estado operativo (Activo/Inactivo) de una sede del centro médico.
    Exclusivo para Superadministrador.
    """
    if not es_superadmin_global(request.user):
        messages.error(request, "Solo el Superadministrador puede activar o desactivar establecimientos.")
        return redirect('clinica_sedes')
    try:
        centro = CentroMedico.objects.get(pk=pk, eliminado=False)
        centro.activo = not centro.activo
        if not centro.activo and centro.es_principal:
            centro.es_principal = False
        centro.save()
        estado_txt = "activado" if centro.activo else "desactivado"
        messages.success(request, f"El Centro Médico '{centro.nombre}' ha sido {estado_txt} con éxito.")

        accion = LogAuditoria.Acciones.ACTIVACION if centro.activo else LogAuditoria.Acciones.DESACTIVACION
        desc = f"{'Activó' if centro.activo else 'Desactivó'} la sede / centro médico '{centro.nombre}'"
        metadatos = {
            'id': centro.id,
            'nombre': centro.nombre,
            'activo': centro.activo
        }
        registrar_log_auditoria(request, accion=accion, modulo='Clínica - Sedes', descripcion=desc, metadatos=metadatos)
    except CentroMedico.DoesNotExist:
        messages.error(request, "El Centro Médico no existe o está en la papelera.")
    return redirect('clinica_sedes')


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_sede_eliminar(request, pk):
    """
    Ejecuta el borrado lógico de una sede del centro médico (2 pasos: Deshabilitar -> Papelera).
    Exclusivo para Superadministrador.
    """
    if not es_superadmin_global(request.user):
        messages.error(request, "Solo el Superadministrador puede eliminar establecimientos.")
        return redirect('clinica_sedes')
    try:
        centro = CentroMedico.objects.get(pk=pk, eliminado=False)

        # 1. Validación de 2 pasos: primero debe estar desactivada
        if centro.activo:
            messages.warning(request, f"No se puede mover a papelera una sede activa. Debe desactivar '{centro.nombre}' primero.")
            return redirect('clinica_sedes')

        # 2. Validación de citas activas pendientes en sus consultorios
        from apps.clinica.models import CitaMedica
        hoy = timezone.localdate()
        citas_activas = CitaMedica.objects.filter(
            consultorio__centro_medico=centro,
            estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA],
            fecha__gte=hoy
        ).exists()
        if citas_activas:
            messages.error(
                request,
                f"No se puede mover a papelera la sede '{centro.nombre}' porque contiene consultorios con citas médicas activas pendientes o en sala de espera. Atiéndalas, cancólelas o reasígnelas antes de proceder."
            )
            return redirect('clinica_sedes')

        # 3. Borrado lógico
        nombre = centro.nombre
        centro_id = centro.id
        centro.eliminado = True
        centro.fecha_eliminacion = timezone.now()
        if centro.es_principal:
            centro.es_principal = False
        centro.save(update_fields=['eliminado', 'fecha_eliminacion', 'es_principal'])

        desc = f"Movió a la papelera (borrado lógico) la sede / centro médico '{nombre}'"
        metadatos = {'id': centro_id, 'nombre': nombre, 'eliminado': True}
        registrar_log_auditoria(request, accion=LogAuditoria.Acciones.ELIMINACION, modulo='Clínica - Sedes', descripcion=desc, metadatos=metadatos)
        messages.success(request, f"El Centro Médico '{nombre}' ha sido enviado a la papelera.")
    except CentroMedico.DoesNotExist:
        messages.error(request, "El Centro Médico no existe o ya fue eliminado.")
    return redirect('clinica_sedes')


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_sede_restaurar(request, pk):
    """
    Restaura una sede médica desde la papelera devolviéndola al estado inactivo/pausado.
    Exclusivo para Superadministrador.
    """
    if not es_superadmin_global(request.user):
        messages.error(request, "Solo el Superadministrador puede restaurar establecimientos.")
        return redirect('clinica_sedes')
    centro = get_object_or_404(CentroMedico, pk=pk, eliminado=True)
    centro.eliminado = False
    centro.fecha_eliminacion = None
    centro.activo = False  # Se restaura desactivada por precaución
    centro.save(update_fields=['eliminado', 'fecha_eliminacion', 'activo'])

    registrar_log_auditoria(
        request,
        accion=LogAuditoria.Acciones.ACTIVACION,
        modulo='Clínica - Sedes',
        descripcion=f"Restauró la sede '{centro.nombre}' desde la papelera en estado desactivado",
        metadatos={'id': centro.id, 'nombre': centro.nombre, 'eliminado': False}
    )
    messages.success(request, f"La sede '{centro.nombre}' ha sido restaurada con éxito en estado Inactivo.")
    return redirect('clinica_sedes')


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
def medico_asignar_turnos(request):
    """
    Gestiona la interfaz interactiva de asignación y visualización de turnos y agendas médicas.

    Control de acceso por rol:
    - MEDICO: Visualiza estrictamente su propia agenda y puede gestionar sus turnos.
    - ADMIN / Superusuario: Puede seleccionar cualquier médico registrado y gestionar sus turnos.
    """
    user = request.user
    is_admin = user.role == CustomUser.Roles.ADMIN or user.is_superuser
    is_medico = user.role == CustomUser.Roles.MEDICO

    clinica_actual = obtener_sede_activa(request)
    if not clinica_actual:
        messages.warning(request, "Debe registrar o seleccionar una sede médica antes de gestionar turnos.")
        return redirect('clinica_sedes')

    if is_medico:
        medico_sede = getattr(getattr(user, 'persona', None), 'centro_medico', None)
        if medico_sede and medico_sede.id != clinica_actual.id:
            selected_medico = None
            medicos = []
        else:
            selected_medico = user
            medicos = [user]
    else:
        # Administrador: filtrar estrictamente personal médico asignado a la sede activa
        medicos = CustomUser.objects.filter(
            role=CustomUser.Roles.MEDICO,
            is_active=True,
            persona__centro_medico=clinica_actual
        ).select_related('persona')

        medico_id = request.GET.get('medico_id')
        if medico_id:
            try:
                selected_medico = medicos.get(id=medico_id)
            except CustomUser.DoesNotExist:
                selected_medico = medicos.first() if medicos.exists() else None
        else:
            selected_medico = medicos.first() if medicos.exists() else None

    horario_form = HorarioMedicoForm(initial={'medico': selected_medico}) if selected_medico else None
    no_disponible_form = HorarioNoDisponibleForm(initial={'medico': selected_medico}) if selected_medico else None

    # Agendas configuradas del médico con sus colores normalizados para la leyenda dinámica
    agendas_medico = []
    if selected_medico:
        agendas_raw = HorarioMedico.objects.filter(medico=selected_medico, activo=True).select_related('consultorio')
        agendas_dict = {}
        for h in agendas_raw:
            nombre = h.tipo_atencion or 'Consulta General'
            if nombre not in agendas_dict:
                agendas_dict[nombre] = {
                    'tipo_atencion': nombre,
                    'color': h.color_efectivo,
                    'total_turnos': 0,
                    'consultorio': h.consultorio_display
                }
            agendas_dict[nombre]['total_turnos'] += 1
        agendas_medico = list(agendas_dict.values())

    context = {
        'clinica_actual': clinica_actual,
        'medicos': medicos,
        'selected_medico': selected_medico,
        'agendas_medico': agendas_medico,
        'horario_form': horario_form,
        'no_disponible_form': no_disponible_form,
        'is_admin': is_admin,
        'is_medico': is_medico,
    }
    return render(request, 'clinica/asignar_turnos.html', context)


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
def medico_configurar_horarios(request):
    """
    Gestiona la vista dedicada e interactiva para la creación, modificación y listado
    completo de los turnos semanales de atención médica sin restricciones de espacio de modal.
    """
    user = request.user
    is_admin = user.role == CustomUser.Roles.ADMIN or user.is_superuser
    is_medico = user.role == CustomUser.Roles.MEDICO

    clinica_actual = obtener_sede_activa(request)
    if not clinica_actual:
        messages.warning(request, "Debe registrar o seleccionar una sede médica antes de configurar horarios.")
        return redirect('clinica_sedes')

    if is_medico:
        medico_sede = getattr(getattr(user, 'persona', None), 'centro_medico', None)
        if medico_sede and medico_sede.id != clinica_actual.id:
            selected_medico = None
            medicos = []
        else:
            selected_medico = user
            medicos = [user]
    else:
        # Administrador: filtrar estrictamente personal médico asignado a la sede activa
        medicos = CustomUser.objects.filter(
            role=CustomUser.Roles.MEDICO,
            is_active=True,
            persona__centro_medico=clinica_actual
        ).select_related('persona')

        medico_id = request.GET.get('medico_id')
        if medico_id:
            try:
                selected_medico = medicos.get(id=medico_id)
            except CustomUser.DoesNotExist:
                selected_medico = medicos.first() if medicos.exists() else None
        else:
            selected_medico = medicos.first() if medicos.exists() else None

    horario_form = HorarioMedicoForm(initial={'medico': selected_medico}) if selected_medico else None
    turnos = HorarioMedico.objects.filter(
        medico=selected_medico,
        activo=True
    ).select_related('consultorio').order_by('dia_semana', 'hora_inicio') if selected_medico else []

    total_cupos_semanales = sum(t.total_cupos for t in turnos)

    # Consultorios o salas habilitadas para atención médica o diagnóstico en la sede activa
    consultorios = Consultorio.objects.filter(
        activo=True,
        eliminado=False,
        centro_medico=clinica_actual,
        uso_sala__in=[Consultorio.Usos.CONSULTA, Consultorio.Usos.APOYO],
    ).select_related('tipo', 'centro_medico').order_by('piso', 'nombre')

    # Agrupar los turnos del médico por cada agenda (tipo_atencion)
    agendas_dict = {}
    for t in turnos:
        ag_name = (t.tipo_atencion or 'Consulta General').strip()
        if ag_name not in agendas_dict:
            c_clean = t.nota_limpia
            agendas_dict[ag_name] = {
                'tipo_atencion': ag_name,
                'duracion_consulta': t.duracion_consulta,
                'receso_minutos': getattr(t, 'receso_minutos', 0) or 0,
                'color': t.color_efectivo,
                'consultorio_id': t.consultorio_id,
                'consultorio_nombre': t.consultorio_display,
                'nota': c_clean,
                'turnos': []
            }
        agendas_dict[ag_name]['turnos'].append(t)

    lista_agendas = []
    for ag_name, ag_info in agendas_dict.items():
        lista_agendas.append({
            'tipo_atencion': ag_name,
            'duracion_consulta': ag_info['duracion_consulta'],
            'color': ag_info['color'],
            'consultorio_id': ag_info['consultorio_id'],
            'consultorio_nombre': ag_info['consultorio_nombre'],
            'nota': ag_info['nota'],
            'total_turnos': len(ag_info['turnos']),
            'total_cupos': sum(t.total_cupos for t in ag_info['turnos']),
        })

    # Determinar si se solicita crear una NUEVA agenda o editar una existente
    nueva_param = request.GET.get('nueva') in ('1', 'true', 'True')
    agenda_param = (request.GET.get('agenda') or '').strip()

    paleta_sugerida = ['#0b8043', '#d50000', '#f6bf26', '#039be5', '#8e24aa', '#e67c73', '#3f51b5', '#0097a7']

    if nueva_param or not lista_agendas:
        es_nueva = True
        current_agenda_nombre = ''
        turnos_activos = []
        colores_en_uso = [a['color'].lower() for a in lista_agendas]
        color_default = next((c for c in paleta_sugerida if c.lower() not in colores_en_uso), '#039be5')
        config_general = {
            'tipo_atencion': '',
            'duracion_consulta': 20,
            'receso_minutos': 0,
            'consultorio_id': None,
            'nota': '',
            'color': color_default,
            'original_tipo_atencion': '',
        }
    else:
        target_agenda = agenda_param if (agenda_param and agenda_param in agendas_dict) else lista_agendas[0]['tipo_atencion']
        es_nueva = False
        current_agenda_nombre = target_agenda
        ag_info = agendas_dict[target_agenda]
        turnos_activos = ag_info['turnos']
        config_general = {
            'tipo_atencion': target_agenda,
            'duracion_consulta': ag_info['duracion_consulta'],
            'receso_minutos': ag_info['receso_minutos'],
            'consultorio_id': ag_info['consultorio_id'],
            'nota': ag_info['nota'],
            'color': ag_info['color'],
            'original_tipo_atencion': target_agenda,
        }

    # Preparar datos estructurados para el configurador semanal interactivo estilo Google Calendar
    dias_cortos = ['LUN', 'MAR', 'MIÉ', 'JUE', 'VIE', 'SÁB', 'DOM']
    dias_nombres = dict(HorarioMedico.DIAS_SEMANA)
    agenda_semanal_data = []

    for dia_idx in range(7):
        turnos_dia = [t for t in turnos_activos if t.dia_semana == dia_idx] if not es_nueva else []
        intervalos = [
            {
                'id': t.id,
                'hora_inicio': t.hora_inicio.strftime('%H:%M'),
                'hora_fin': t.hora_fin.strftime('%H:%M'),
            }
            for t in turnos_dia
        ]
        agenda_semanal_data.append({
            'dia_semana': dia_idx,
            'nombre': dias_nombres.get(dia_idx, ''),
            'corto': dias_cortos[dia_idx],
            'activo': len(intervalos) > 0 and not es_nueva,
            'intervalos': intervalos,
        })

    # Otras agendas asignadas al médico (para mostrar como ocupado en la vista previa del calendario y prevenir colisiones)
    otros_turnos = [t for t in turnos if t.tipo_atencion != current_agenda_nombre] if current_agenda_nombre else list(turnos)
    otras_agendas_data = []
    for t in otros_turnos:
        c_clean = t.nota_limpia
        otras_agendas_data.append({
            'id': t.id,
            'dia_semana': t.dia_semana,
            'hora_inicio': t.hora_inicio.strftime('%H:%M'),
            'hora_fin': t.hora_fin.strftime('%H:%M'),
            'tipo_atencion': t.tipo_atencion,
            'color': t.color_efectivo,
            'consultorio': t.consultorio_display,
            'nota': c_clean,
            'duracion': t.duracion_consulta,
            'total_cupos': t.total_cupos,
        })

    context = {
        'medicos': medicos,
        'selected_medico': selected_medico,
        'horario_form': horario_form,
        'turnos': turnos,
        'consultorios': consultorios,
        'clinica_actual': clinica_actual,
        'total_cupos_semanales': total_cupos_semanales,
        'agenda_semanal_data': agenda_semanal_data,
        'agenda_semanal_json': json.dumps(agenda_semanal_data),
        'config_general': config_general,
        'config_general_json': json.dumps(config_general),
        'lista_agendas': lista_agendas,
        'current_agenda_nombre': current_agenda_nombre,
        'turnos_activos': turnos_activos,
        'turnos_activos_count': len(turnos_activos),
        'es_nueva': es_nueva,
        'otras_agendas_data': otras_agendas_data,
        'otras_agendas_json': json.dumps(otras_agendas_data),
        'is_admin': is_admin,
        'is_medico': is_medico,
    }
    return render(request, 'clinica/configurar_horarios.html', context)



@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
def medico_turnos_eventos_json(request):
    """
    Provee el feed JSON de eventos para FullCalendar según el médico seleccionado y rango visible.
    Retorna bloques de disponibilidad regular (verde), bloqueos puntuales (gris) o indicador por asignar.
    """
    user = request.user
    is_admin = user.role == CustomUser.Roles.ADMIN or user.is_superuser
    is_medico = user.role == CustomUser.Roles.MEDICO

    if is_medico:
        medico_id = user.id
    else:
        medico_id = request.GET.get('medico_id')

    if not medico_id:
        return JsonResponse([], safe=False)

    clinica_actual = obtener_sede_activa(request)

    try:
        medico_query = CustomUser.objects.select_related('persona').filter(
            id=medico_id,
            role=CustomUser.Roles.MEDICO,
            is_active=True
        )
        if clinica_actual and not (is_medico and user.id == int(medico_id)):
            medico_query = medico_query.filter(persona__centro_medico=clinica_actual)
        medico = medico_query.get()
    except (CustomUser.DoesNotExist, ValueError):
        return JsonResponse([], safe=False)

    start_str = request.GET.get('start', '')
    end_str = request.GET.get('end', '')

    try:
        if 'T' in start_str:
            start_date = datetime.fromisoformat(start_str.split('T')[0]).date()
        elif start_str:
            start_date = datetime.strptime(start_str[:10], '%Y-%m-%d').date()
        else:
            start_date = timezone.localdate() - timedelta(days=7)

        if 'T' in end_str:
            end_date = datetime.fromisoformat(end_str.split('T')[0]).date()
        elif end_str:
            end_date = datetime.strptime(end_str[:10], '%Y-%m-%d').date()
        else:
            end_date = timezone.localdate() + timedelta(days=35)
    except Exception:
        start_date = timezone.localdate() - timedelta(days=7)
        end_date = timezone.localdate() + timedelta(days=35)

    events = []
    schedules = list(HorarioMedico.objects.filter(medico=medico, activo=True).select_related('consultorio'))

    if not schedules:
        curr = start_date
        while curr <= end_date:
            events.append({
                'id': f'por_asignar_{curr}',
                'title': 'Horario por asignar',
                'start': f'{curr}T00:00:00',
                'end': f'{curr}T23:59:59',
                'color': '#94a3b8',
                'display': 'background',
                'extendedProps': {
                    'type': 'por_asignar'
                }
            })
            curr += timedelta(days=1)
        return JsonResponse(events, safe=False)

    by_weekday = defaultdict(list)
    for s in schedules:
        by_weekday[s.dia_semana].append(s)

    curr = start_date
    while curr <= end_date:
        weekday = curr.weekday()
        day_schedules = by_weekday.get(weekday, [])
        for ds in day_schedules:
            cupos_str = f" (~{ds.total_cupos} cupos)" if ds.total_cupos > 0 else ""
            event_color = ds.color_efectivo
            clean_nota = ds.consultorio_display if ds.consultorio else ds.nota_limpia

            events.append({
                'id': f'horario_{ds.id}_{curr}',
                'title': f'{ds.tipo_atencion}{cupos_str}' + (f' - {clean_nota}' if clean_nota else ''),
                'start': f'{curr}T{ds.hora_inicio.strftime("%H:%M:%S")}',
                'end': f'{curr}T{ds.hora_fin.strftime("%H:%M:%S")}',
                'color': event_color,
                'display': 'auto',
                'extendedProps': {
                    'type': 'disponible',
                    'horario_id': ds.id,
                    'dia_semana': ds.dia_semana,
                    'hora_inicio': ds.hora_inicio.strftime('%H:%M'),
                    'hora_fin': ds.hora_fin.strftime('%H:%M'),
                    'duracion': ds.duracion_consulta,
                    'tipo_atencion': ds.tipo_atencion,
                    'total_cupos': ds.total_cupos,
                    'tiempo_total': ds.tiempo_total_formateado,
                    'nota': clean_nota,
                    'consultorio': ds.consultorio_display,
                    'color': event_color
                }
            })
        curr += timedelta(days=1)

    no_disponibles = HorarioNoDisponible.objects.filter(
        medico=medico,
        fecha__gte=start_date,
        fecha__lte=end_date
    )
    for nd in no_disponibles:
        is_all_day = (nd.hora_inicio is None and nd.hora_fin is None)
        if is_all_day:
            start_val = nd.fecha.strftime('%Y-%m-%d')
            end_val = nd.fecha.strftime('%Y-%m-%d')
            title_val = f"No disponible: {nd.motivo}"
        else:
            start_t = nd.hora_inicio.strftime('%H:%M:%S') if nd.hora_inicio else '00:00:00'
            end_t = nd.hora_fin.strftime('%H:%M:%S') if nd.hora_fin else '23:59:59'
            start_val = f'{nd.fecha}T{start_t}'
            end_val = f'{nd.fecha}T{end_t}'
            title_val = f"No disponible ({nd.hora_inicio.strftime('%H:%M')} - {nd.hora_fin.strftime('%H:%M')}): {nd.motivo}"

        events.append({
            'id': f'nodisponible_{nd.id}',
            'title': title_val,
            'start': start_val,
            'end': end_val,
            'allDay': is_all_day,
            'color': '#475569',
            'display': 'auto',
            'extendedProps': {
                'type': 'no_disponible',
                'no_disponible_id': nd.id,
                'motivo': nd.motivo,
                'fecha': nd.fecha.strftime('%Y-%m-%d'),
                'hora_inicio': nd.hora_inicio.strftime('%H:%M') if nd.hora_inicio else None,
                'hora_fin': nd.hora_fin.strftime('%H:%M') if nd.hora_fin else None
            }
        })

    return JsonResponse(events, safe=False)


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
def horarios_medico_listar_json(request, medico_id):
    """
    Retorna la lista de horarios semanales activos configurados para el médico indicado.
    Permite alimentar dinámicamente la grilla del modal de configuración.
    """
    user = request.user
    is_admin = user.role == CustomUser.Roles.ADMIN or user.is_superuser
    is_self = user.role == CustomUser.Roles.MEDICO and user.id == medico_id

    if not (is_admin or is_self):
        return JsonResponse({'ok': False, 'mensaje': 'Acceso denegado.'}, status=403)

    turnos = HorarioMedico.objects.filter(medico_id=medico_id, activo=True).order_by('dia_semana', 'hora_inicio')
    data = []
    dias_dict = dict(HorarioMedico.DIAS_SEMANA)

    for t in turnos:
        data.append({
            'id': t.id,
            'dia_semana': t.dia_semana,
            'dia_nombre': dias_dict.get(t.dia_semana, 'Día'),
            'hora_inicio': t.hora_inicio.strftime('%H:%M'),
            'hora_fin': t.hora_fin.strftime('%H:%M'),
            'duracion_consulta': t.duracion_consulta,
            'tipo_atencion': t.tipo_atencion,
            'nota': t.nota or '',
            'total_cupos': t.total_cupos,
            'tiempo_total': t.tiempo_total_formateado,
        })

    return JsonResponse({
        'ok': True,
        'turnos': data,
        'total_cupos_semanales': sum(t.total_cupos for t in turnos)
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
@require_POST
def horario_guardar(request):
    """
    Crea o actualiza un turno semanal de atención médica para el médico seleccionado.
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'mensaje': 'Método no permitido.'}, status=405)

    medico_id = request.POST.get('medico')
    if not medico_id:
        return JsonResponse({'ok': False, 'mensaje': 'El identificador del médico es obligatorio.'}, status=400)

    try:
        medico_id_int = int(medico_id)
    except ValueError:
        return JsonResponse({'ok': False, 'mensaje': 'Identificador de médico inválido.'}, status=400)

    is_self = request.user.role == CustomUser.Roles.MEDICO and medico_id_int == request.user.id
    is_admin = request.user.role == CustomUser.Roles.ADMIN or request.user.is_superuser

    if not (is_admin or is_self):
        return JsonResponse({'ok': False, 'mensaje': 'Acceso denegado. No posee permisos para configurar horarios.'}, status=403)

    horario_id = request.POST.get('horario_id')
    instance = None
    if horario_id:
        instance = get_object_or_404(HorarioMedico, id=horario_id)
        if not is_admin and instance.medico.id != request.user.id:
            return JsonResponse({'ok': False, 'mensaje': 'No puede modificar un horario ajeno.'}, status=403)

    form = HorarioMedicoForm(request.POST, instance=instance)
    if form.is_valid():
        horario = form.save()
        nombre_medico = horario.medico.persona.get_nombre_completo() if hasattr(horario.medico, 'persona') else horario.medico.email
        accion = LogAuditoria.Acciones.MODIFICACION if instance else LogAuditoria.Acciones.CREACION
        descripcion = f"{'Modificó' if instance else 'Creó'} horario para Dr. {nombre_medico} el {horario.get_dia_semana_display()} ({horario.hora_inicio.strftime('%H:%M')} - {horario.hora_fin.strftime('%H:%M')})"
        metadatos = {
            'id': horario.id,
            'medico': nombre_medico,
            'dia_semana': horario.get_dia_semana_display(),
            'hora_inicio': horario.hora_inicio.strftime('%H:%M'),
            'hora_fin': horario.hora_fin.strftime('%H:%M'),
            'tipo_atencion': horario.tipo_atencion,
            'consultorio': horario.consultorio.nombre if horario.consultorio else None,
            'duracion_consulta': horario.duracion_consulta,
            'color': horario.color,
            'activo': horario.activo
        }
        registrar_log_auditoria(request, accion=accion, modulo='Clínica - Horarios Médicos', descripcion=descripcion, metadatos=metadatos)

        return JsonResponse({
            'ok': True,
            'mensaje': 'Horario de atención guardado exitosamente.'
        })
    else:
        errores = []
        for campo, errs in form.errors.items():
            for e in errs:
                errores.append(f"{campo}: {e}" if campo != '__all__' else e)
        return JsonResponse({
            'ok': False,
            'mensaje': 'Errores de validación.',
            'errores': errores
        }, status=400)


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
@require_POST
def horario_eliminar(request, pk):
    """
    Desactiva lógicamente un turno semanal de atención médica (preserva integridad histórica con CitaMedica).
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'mensaje': 'Método no permitido.'}, status=405)

    horario = get_object_or_404(HorarioMedico, pk=pk)
    is_self = request.user.role == CustomUser.Roles.MEDICO and horario.medico.id == request.user.id
    is_admin = request.user.role == CustomUser.Roles.ADMIN or request.user.is_superuser

    if not (is_admin or is_self):
        return JsonResponse({'ok': False, 'mensaje': 'Acceso denegado. No posee permisos para eliminar este horario.'}, status=403)

    nombre_medico = horario.medico.persona.get_nombre_completo() if hasattr(horario.medico, 'persona') else horario.medico.email
    dia_str = horario.get_dia_semana_display()
    rango_str = f"{horario.hora_inicio.strftime('%H:%M')} - {horario.hora_fin.strftime('%H:%M')}"
    metadatos = {
        'id': horario.id,
        'medico': nombre_medico,
        'dia_semana': dia_str,
        'hora_inicio': horario.hora_inicio.strftime('%H:%M'),
        'hora_fin': horario.hora_fin.strftime('%H:%M'),
        'tipo_atencion': horario.tipo_atencion,
        'consultorio': horario.consultorio.nombre if horario.consultorio else None
    }
    horario.activo = False
    horario.save(update_fields=['activo'])

    descripcion = f"Desactivó horario de atención de Dr. {nombre_medico} el día {dia_str} ({rango_str})"
    registrar_log_auditoria(request, accion=LogAuditoria.Acciones.DESACTIVACION, modulo='Clínica - Horarios Médicos', descripcion=descripcion, metadatos=metadatos)

    return JsonResponse({'ok': True, 'mensaje': 'Turno de horario desactivado correctamente.'})


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
@require_POST
def horarios_semanales_guardar_lote(request):
    """
    Guarda o actualiza de forma atómica la disponibilidad semanal de atención del médico
    utilizando el flujo interactivo de 'Agenda de Citas' estilo Google Calendar.
    Permite configurar múltiples días y rangos en una sola acción transaccional.
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'mensaje': 'Método no permitido.'}, status=405)

    try:
        if request.content_type == 'application/json':
            body = json.loads(request.body.decode('utf-8'))
        else:
            body = json.loads(request.POST.get('data', '{}'))
    except Exception as e:
        return JsonResponse({'ok': False, 'mensaje': f'Formato de datos no válido: {str(e)}'}, status=400)

    medico_id = body.get('medico_id')
    if not medico_id:
        return JsonResponse({'ok': False, 'mensaje': 'El identificador del médico es obligatorio.'}, status=400)

    try:
        medico_id_int = int(medico_id)
    except (ValueError, TypeError):
        return JsonResponse({'ok': False, 'mensaje': 'Identificador de médico inválido.'}, status=400)

    user = request.user
    is_self = user.role == CustomUser.Roles.MEDICO and medico_id_int == user.id
    is_admin = user.role == CustomUser.Roles.ADMIN or user.is_superuser

    if not (is_admin or is_self):
        return JsonResponse({'ok': False, 'mensaje': 'Acceso denegado. No posee permisos para configurar horarios.'}, status=403)

    medico = get_object_or_404(CustomUser, id=medico_id_int, role=CustomUser.Roles.MEDICO, is_active=True)

    tipo_atencion = (body.get('tipo_atencion') or 'Consulta General').strip()
    if not tipo_atencion:
        return JsonResponse({'ok': False, 'mensaje': 'El tipo de atención o título es obligatorio.'}, status=400)

    original_tipo_atencion = (body.get('original_tipo_atencion') or '').strip()
    es_nueva = body.get('es_nueva', False)
    if not es_nueva and not original_tipo_atencion:
        original_tipo_atencion = tipo_atencion

    # Validar que no se duplique el nombre de la agenda con otra ya existente para este médico
    duplicado = HorarioMedico.objects.filter(medico=medico, tipo_atencion__iexact=tipo_atencion)
    if original_tipo_atencion:
        duplicado = duplicado.exclude(tipo_atencion__iexact=original_tipo_atencion)
    if duplicado.exists():
        return JsonResponse({
            'ok': False,
            'mensaje': f'El médico ya cuenta con una agenda llamada "{tipo_atencion}". Elija un nombre diferente (ej. Emergencias, Turno Noche, etc.).'
        }, status=400)

    try:
        duracion_consulta = int(body.get('duracion_consulta', 20))
        if duracion_consulta < 5 or duracion_consulta > 240:
            return JsonResponse({'ok': False, 'mensaje': 'La duración de la consulta debe estar entre 5 y 240 minutos.'}, status=400)
    except (ValueError, TypeError):
        return JsonResponse({'ok': False, 'mensaje': 'Duración de consulta inválida.'}, status=400)

    try:
        receso_minutos = int(body.get('receso_minutos', 0) or 0)
        if receso_minutos < 0 or receso_minutos > 60:
            return JsonResponse({'ok': False, 'mensaje': 'El receso entre consultas debe estar entre 0 y 60 minutos.'}, status=400)
    except (ValueError, TypeError):
        return JsonResponse({'ok': False, 'mensaje': 'Receso entre consultas inválido.'}, status=400)

    consultorio_id = body.get('consultorio_id')
    consultorio = None
    if consultorio_id:
        try:
            consultorio = Consultorio.objects.filter(id=int(consultorio_id), activo=True).first()
        except (ValueError, TypeError):
            consultorio = None

    nota = (body.get('nota') or '').strip()
    color = (body.get('color') or '').strip()
    if not color or not color.startswith('#'):
        color = '#0b8043'

    dias = body.get('dias', [])

    dias_dict = dict(HorarioMedico.DIAS_SEMANA)
    turnos_a_crear = []

    # Obtener las demás agendas activas de este médico para validar que no colisionen
    otros_horarios = HorarioMedico.objects.filter(medico=medico, activo=True)
    if original_tipo_atencion:
        otros_horarios = otros_horarios.exclude(tipo_atencion=original_tipo_atencion)

    for dia_item in dias:
        dia_semana = dia_item.get('dia_semana')
        if dia_semana is None or dia_semana not in dias_dict:
            continue

        activo = dia_item.get('activo', False)
        if not activo:
            continue

        intervalos = dia_item.get('intervalos', [])
        intervalos_procesados = []

        for interv in intervalos:
            h_ini_str = (interv.get('hora_inicio') or '').strip()
            h_fin_str = (interv.get('hora_fin') or '').strip()
            if not h_ini_str or not h_fin_str:
                continue

            try:
                t_ini = datetime.strptime(h_ini_str, '%H:%M').time()
                t_fin = datetime.strptime(h_fin_str, '%H:%M').time()
            except ValueError:
                return JsonResponse({
                    'ok': False,
                    'mensaje': f'Formato de hora inválido en {dias_dict[dia_semana]} ({h_ini_str} - {h_fin_str}). Utilice HH:MM.'
                }, status=400)

            if t_ini >= t_fin:
                return JsonResponse({
                    'ok': False,
                    'mensaje': f'En {dias_dict[dia_semana]}: la hora de inicio ({h_ini_str}) debe ser menor que la hora de fin ({h_fin_str}).'
                }, status=400)

            # Verificar solapamiento dentro del mismo día entre los intervalos configurados
            for prev_ini, prev_fin in intervalos_procesados:
                max_ini = max(t_ini, prev_ini)
                min_fin = min(t_fin, prev_fin)
                if max_ini < min_fin:
                    return JsonResponse({
                        'ok': False,
                        'mensaje': f'Conflicto en {dias_dict[dia_semana]}: los intervalos {h_ini_str}-{h_fin_str} y {prev_ini.strftime("%H:%M")}-{prev_fin.strftime("%H:%M")} se solapan.'
                    }, status=400)

            # Verificar colisión contra las demás agendas existentes del médico
            conflicto_otra = otros_horarios.filter(
                dia_semana=dia_semana,
                hora_inicio__lt=t_fin,
                hora_fin__gt=t_ini
            ).first()
            if conflicto_otra:
                dia_nom = dias_dict.get(dia_semana, 'este día')
                return JsonResponse({
                    'ok': False,
                    'mensaje': (
                        f'Conflicto de horario: El {dia_nom} de {h_ini_str} a {h_fin_str} '
                        f'choca con la agenda "{conflicto_otra.tipo_atencion}" '
                        f'({conflicto_otra.hora_inicio.strftime("%H:%M")} - {conflicto_otra.hora_fin.strftime("%H:%M")}). '
                        f'Modifique el horario para evitar solapamientos.'
                    )
                }, status=400)

            intervalos_procesados.append((t_ini, t_fin))
            turnos_a_crear.append(HorarioMedico(
                medico=medico,
                consultorio=consultorio,
                dia_semana=dia_semana,
                hora_inicio=t_ini,
                hora_fin=t_fin,
                duracion_consulta=duracion_consulta,
                receso_minutos=receso_minutos,
                tipo_atencion=tipo_atencion,
                color=color,
                nota=nota,
                activo=True
            ))

    # Ejecución atómica y segura con bloqueo de fila del médico para evitar solapamientos concurrentes
    with transaction.atomic():
        medico = CustomUser.objects.select_for_update().get(id=medico_id_int, role=CustomUser.Roles.MEDICO, is_active=True)

        # Re-validar duplicados y solapamientos dentro de la transacción bloqueada
        duplicado_tx = HorarioMedico.objects.filter(medico=medico, tipo_atencion__iexact=tipo_atencion)
        if original_tipo_atencion:
            duplicado_tx = duplicado_tx.exclude(tipo_atencion__iexact=original_tipo_atencion)
        if duplicado_tx.exists():
            return JsonResponse({
                'ok': False,
                'mensaje': f'El médico ya cuenta con una agenda llamada "{tipo_atencion}". Elija un nombre diferente (ej. Emergencias, Turno Noche, etc.).'
            }, status=400)

        otros_tx = HorarioMedico.objects.filter(medico=medico, activo=True)
        if original_tipo_atencion:
            otros_tx = otros_tx.exclude(tipo_atencion=original_tipo_atencion)
        for t_nuevo in turnos_a_crear:
            conflicto_tx = otros_tx.filter(
                dia_semana=t_nuevo.dia_semana,
                hora_inicio__lt=t_nuevo.hora_fin,
                hora_fin__gt=t_nuevo.hora_inicio
            ).first()
            if conflicto_tx:
                dia_nom = dias_dict.get(t_nuevo.dia_semana, 'este día')
                return JsonResponse({
                    'ok': False,
                    'mensaje': (
                        f'Conflicto de horario: El {dia_nom} de {t_nuevo.hora_inicio.strftime("%H:%M")} a {t_nuevo.hora_fin.strftime("%H:%M")} '
                        f'choca con la agenda "{conflicto_tx.tipo_atencion}" '
                        f'({conflicto_tx.hora_inicio.strftime("%H:%M")} - {conflicto_tx.hora_fin.strftime("%H:%M")}). '
                        f'Modifique el horario para evitar solapamientos.'
                    )
                }, status=400)

        # Actualización inteligente en sitio para preservar IDs y llaves foráneas de CitaMedica
        if original_tipo_atencion:
            horarios_existentes = list(
                HorarioMedico.objects.select_for_update().filter(medico=medico, tipo_atencion=original_tipo_atencion)
            )
            mapa_existentes = {(h.dia_semana, h.hora_inicio): h for h in horarios_existentes}

            turnos_a_actualizar = []
            turnos_a_crear_nuevos = []
            turnos_ids_conservados = set()

            for t_nuevo in turnos_a_crear:
                clave = (t_nuevo.dia_semana, t_nuevo.hora_inicio)
                if clave in mapa_existentes:
                    h_existente = mapa_existentes[clave]
                    h_existente.hora_fin = t_nuevo.hora_fin
                    h_existente.consultorio = t_nuevo.consultorio
                    h_existente.duracion_consulta = t_nuevo.duracion_consulta
                    h_existente.tipo_atencion = t_nuevo.tipo_atencion
                    h_existente.color = t_nuevo.color
                    h_existente.nota = t_nuevo.nota
                    h_existente.activo = True
                    turnos_a_actualizar.append(h_existente)
                    turnos_ids_conservados.add(h_existente.id)
                else:
                    turnos_a_crear_nuevos.append(t_nuevo)

            descartados = [h for h in horarios_existentes if h.id not in turnos_ids_conservados]
            descartados_ids = [h.id for h in descartados]

            # Validar citas futuras ANTES de ejecutar cualquier .save() o .delete() para evitar commits parciales
            if descartados_ids:
                citas_en_descartados = CitaMedica.objects.filter(
                    horario_medico_id__in=descartados_ids,
                    fecha__gte=timezone.localdate(),
                    estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA]
                ).count()
                if citas_en_descartados > 0:
                    return JsonResponse({
                        'ok': False,
                        'mensaje': f'No se puede modificar la agenda porque {citas_en_descartados} turno(s) que intenta eliminar tienen citas médicas programadas futuras asociadas. Reasigne esas citas antes de modificar la agenda.'
                    }, status=400)

            for h_existente in turnos_a_actualizar:
                h_existente.save()

            if descartados_ids:
                con_historial = set(
                    CitaMedica.objects.filter(horario_medico_id__in=descartados_ids)
                    .values_list('horario_medico_id', flat=True)
                )
                sin_historial = [hid for hid in descartados_ids if hid not in con_historial]
                if con_historial:
                    HorarioMedico.objects.filter(id__in=con_historial).update(activo=False)
                if sin_historial:
                    HorarioMedico.objects.filter(id__in=sin_historial).delete()

            if turnos_a_crear_nuevos:
                HorarioMedico.objects.bulk_create(turnos_a_crear_nuevos)
        else:
            if turnos_a_crear:
                HorarioMedico.objects.bulk_create(turnos_a_crear)

        nombre_medico = medico.persona.get_nombre_completo() if hasattr(medico, 'persona') else medico.email
        descripcion = f"Configuró agenda '{tipo_atencion}' para Dr. {nombre_medico} ({len(turnos_a_crear)} turnos creados)."
        metadatos = {
            'medico': nombre_medico,
            'agenda': tipo_atencion,
            'agenda_anterior': original_tipo_atencion or None,
            'total_turnos': len(turnos_a_crear),
            'duracion_consulta': duracion_consulta,
            'consultorio': consultorio.nombre if consultorio else None,
            'color': color,
            'dias_configurados': sorted(list(set([t.get_dia_semana_display() for t in turnos_a_crear])))
        }
        registrar_log_auditoria(request, accion=LogAuditoria.Acciones.MODIFICACION if original_tipo_atencion else LogAuditoria.Acciones.CREACION, modulo='Clínica - Horarios Médicos', descripcion=descripcion, metadatos=metadatos)

    total_cupos = sum(t.total_cupos for t in turnos_a_crear)

    return JsonResponse({
        'ok': True,
        'mensaje': f'Agenda de citas "{tipo_atencion}" guardada exitosamente.',
        'tipo_atencion': tipo_atencion,
        'total_turnos': len(turnos_a_crear),
        'total_cupos_semanales': total_cupos
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
@require_POST
def horario_agenda_eliminar(request):
    """
    Elimina una agenda específica (todos los turnos con determinado tipo_atencion) de un médico,
    dejando intactas las demás agendas configuradas.
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'mensaje': 'Método no permitido.'}, status=405)

    try:
        if request.content_type == 'application/json':
            body = json.loads(request.body.decode('utf-8'))
        else:
            body = json.loads(request.POST.get('data', '{}'))
    except Exception as e:
        return JsonResponse({'ok': False, 'mensaje': f'Formato de datos inválido: {str(e)}'}, status=400)

    medico_id = body.get('medico_id')
    tipo_atencion = (body.get('tipo_atencion') or '').strip()

    if not medico_id or not tipo_atencion:
        return JsonResponse({'ok': False, 'mensaje': 'El identificador del médico y la agenda a eliminar son obligatorios.'}, status=400)

    try:
        medico_id_int = int(medico_id)
    except (ValueError, TypeError):
        return JsonResponse({'ok': False, 'mensaje': 'Identificador de médico inválido.'}, status=400)

    user = request.user
    is_self = user.role == CustomUser.Roles.MEDICO and medico_id_int == user.id
    is_admin = user.role == CustomUser.Roles.ADMIN or user.is_superuser

    if not (is_admin or is_self):
        return JsonResponse({'ok': False, 'mensaje': 'Acceso denegado.'}, status=403)

    medico = get_object_or_404(CustomUser, id=medico_id_int, role=CustomUser.Roles.MEDICO, is_active=True)

    turnos_ids = list(HorarioMedico.objects.filter(medico=medico, tipo_atencion=tipo_atencion).values_list('id', flat=True))
    citas_futuras = CitaMedica.objects.filter(
        horario_medico_id__in=turnos_ids,
        fecha__gte=timezone.localdate(),
        estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA]
    ).count()
    if citas_futuras > 0:
        return JsonResponse({
            'ok': False,
            'mensaje': f'No se puede eliminar la agenda "{tipo_atencion}" porque existen {citas_futuras} cita(s) médica(s) programada(s) asociadas a estos horarios. Reasigne o cancele las citas antes de eliminar la agenda.'
        }, status=400)

    with transaction.atomic():
        con_historial = set(
            CitaMedica.objects.filter(horario_medico_id__in=turnos_ids)
            .values_list('horario_medico_id', flat=True)
        )
        sin_historial = [tid for tid in turnos_ids if tid not in con_historial]
        desactivados = HorarioMedico.objects.filter(id__in=con_historial).update(activo=False) if con_historial else 0
        borrados, _ = HorarioMedico.objects.filter(id__in=sin_historial).delete() if sin_historial else (0, {})
        eliminados = desactivados + borrados
        nombre_medico = medico.persona.get_nombre_completo() if hasattr(medico, 'persona') else medico.email
        descripcion = f"Eliminó la agenda '{tipo_atencion}' de Dr. {nombre_medico} ({eliminados} turnos eliminados)."
        metadatos = {
            'medico': nombre_medico,
            'agenda_eliminada': tipo_atencion,
            'turnos_eliminados': eliminados
        }
        registrar_log_auditoria(request, accion=LogAuditoria.Acciones.ELIMINACION, modulo='Clínica - Horarios Médicos', descripcion=descripcion, metadatos=metadatos)

    return JsonResponse({'ok': True, 'mensaje': f'Agenda "{tipo_atencion}" eliminada exitosamente.', 'eliminados': eliminados})


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
@require_POST
def horario_no_disponible_guardar(request):
    """
    Registra un bloqueo o ausencia temporal para el médico en una fecha específica.
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'mensaje': 'Método no permitido.'}, status=405)

    medico_id = request.POST.get('medico')
    if not medico_id:
        return JsonResponse({'ok': False, 'mensaje': 'El identificador del médico es obligatorio.'}, status=400)

    try:
        medico_id_int = int(medico_id)
    except ValueError:
        return JsonResponse({'ok': False, 'mensaje': 'Identificador de médico inválido.'}, status=400)

    is_self = request.user.role == CustomUser.Roles.MEDICO and medico_id_int == request.user.id
    is_admin = request.user.role == CustomUser.Roles.ADMIN or request.user.is_superuser

    if not (is_admin or is_self):
        return JsonResponse({'ok': False, 'mensaje': 'Acceso denegado. No tiene permisos para registrar ausencias.'}, status=403)

    form = HorarioNoDisponibleForm(request.POST)
    if form.is_valid():
        nd = form.save()
        nombre_medico = nd.medico.persona.get_nombre_completo() if hasattr(nd.medico, 'persona') else nd.medico.email
        rango = f" ({nd.hora_inicio.strftime('%H:%M')} - {nd.hora_fin.strftime('%H:%M')})" if nd.hora_inicio else " (Día completo)"
        descripcion = f"Registró ausencia para Dr. {nombre_medico} el {nd.fecha.strftime('%d/%m/%Y')}{rango}. Motivo: {nd.motivo}"
        metadatos = {
            'id': nd.id,
            'medico': nombre_medico,
            'fecha': nd.fecha.strftime('%Y-%m-%d'),
            'hora_inicio': nd.hora_inicio.strftime('%H:%M') if nd.hora_inicio else None,
            'hora_fin': nd.hora_fin.strftime('%H:%M') if nd.hora_fin else None,
            'motivo': nd.motivo
        }
        registrar_log_auditoria(request, accion=LogAuditoria.Acciones.CREACION, modulo='Clínica - Horarios Médicos', descripcion=descripcion, metadatos=metadatos)

        return JsonResponse({
            'ok': True,
            'mensaje': 'Horario no disponible registrado exitosamente.'
        })
    else:
        errores = []
        for campo, errs in form.errors.items():
            for e in errs:
                errores.append(f"{campo}: {e}" if campo != '__all__' else e)
        return JsonResponse({
            'ok': False,
            'mensaje': 'Errores de validación.',
            'errores': errores
        }, status=400)


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO)
@require_POST
def horario_no_disponible_eliminar(request, pk):
    """
    Elimina un bloqueo de horario no disponible, rehabilitando la atención del médico.
    """
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'mensaje': 'Método no permitido.'}, status=405)

    nd = get_object_or_404(HorarioNoDisponible, pk=pk)
    is_self = request.user.role == CustomUser.Roles.MEDICO and nd.medico.id == request.user.id
    is_admin = request.user.role == CustomUser.Roles.ADMIN or request.user.is_superuser

    if not (is_admin or is_self):
        return JsonResponse({'ok': False, 'mensaje': 'Acceso denegado. No posee permisos para eliminar este bloqueo.'}, status=403)

    nombre_medico = nd.medico.persona.get_nombre_completo() if hasattr(nd.medico, 'persona') else nd.medico.email
    fecha_str = nd.fecha.strftime('%d/%m/%Y')
    motivo_str = nd.motivo
    nd_id = nd.id
    hora_ini = nd.hora_inicio.strftime('%H:%M') if nd.hora_inicio else None
    hora_fn = nd.hora_fin.strftime('%H:%M') if nd.hora_fin else None
    nd.delete()

    descripcion = f"Canceló bloqueo de horario de Dr. {nombre_medico} para la fecha {fecha_str} (Motivo anterior: {motivo_str})"
    metadatos = {
        'id': nd_id,
        'medico': nombre_medico,
        'fecha': fecha_str,
        'hora_inicio': hora_ini,
        'hora_fin': hora_fn,
        'motivo_anterior': motivo_str
    }
    registrar_log_auditoria(request, accion=LogAuditoria.Acciones.ELIMINACION, modulo='Clínica - Horarios Médicos', descripcion=descripcion, metadatos=metadatos)

    return JsonResponse({'ok': True, 'mensaje': 'Bloqueo eliminado y horario rehabilitado exitosamente.'})



def _asegurar_pisos_sede(centro_medico):
    """Garantiza filas PisoEstablecimiento para la sede si aún usa el esquema heredado."""
    if PisoEstablecimiento.objects.filter(centro_medico=centro_medico).exists():
        return
    estructura = centro_medico.obtener_pisos_estructura()
    for item in estructura:
        PisoEstablecimiento.objects.get_or_create(
            centro_medico=centro_medico,
            numero_piso=item['numero_piso'],
            defaults={
                'nombre': item['nombre'],
                'habilitado': item['habilitado'],
                'cantidad_salas': item['cantidad_salas'],
            },
        )


def _construir_slots_piso(salas_piso, num_piso, capacidad_piso):
    """
    Construye el mapa ordenado de posiciones (1..N) para un piso.
    Respeta la posición exacta elegida por el administrador y ubica registros
    legados sin posición en los primeros espacios libres disponibles.
    """
    slot_map = {}
    sin_posicion = []
    for sala in sorted(salas_piso, key=lambda s: (s.posicion or 9999, s.id)):
        pos = sala.posicion
        if pos and pos >= 1 and pos not in slot_map:
            slot_map[pos] = sala
        else:
            sin_posicion.append(sala)

    siguiente = 1
    for sala in sin_posicion:
        while siguiente in slot_map:
            siguiente += 1
        slot_map[siguiente] = sala

    max_slot = max([capacidad_piso or 0] + list(slot_map.keys()) or [0])
    prefijo = f"P{num_piso}" if num_piso > 0 else "PB"
    slots = []
    for pos in range(1, max_slot + 1):
        if pos in slot_map:
            slots.append({
                'tipo_slot': 'sala',
                'posicion': pos,
                'sala': slot_map[pos],
            })
        else:
            slots.append({
                'tipo_slot': 'vacio',
                'posicion': pos,
                'sugerido': f"Consultorio {prefijo}-{pos:02d}",
            })
    return slots, slot_map


def _resolver_posicion_en_piso(centro_medico, piso, preferida=None, excluir_pk=None):
    """Retorna la posición solicitada si está libre, o la primera posición libre del piso."""
    qs = Consultorio.objects.filter(centro_medico=centro_medico, eliminado=False, piso=piso)
    if excluir_pk:
        qs = qs.exclude(pk=excluir_pk)
    ocupadas = {c.posicion for c in qs if c.posicion and c.posicion >= 1}
    # Contar también salas sin posición asignada que ocupan los primeros espacios
    sin_pos_count = sum(1 for c in qs if not c.posicion or c.posicion < 1)
    idx = 1
    for _ in range(sin_pos_count):
        while idx in ocupadas:
            idx += 1
        ocupadas.add(idx)

    if preferida and preferida >= 1 and preferida not in ocupadas:
        return preferida
    pos = 1
    while pos in ocupadas:
        pos += 1
    return pos


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def clinica_consultorios(request):
    """
    Gestiona la visualización, creación y edición de consultorios y salas de atención.
    """
    clinica_actual = obtener_sede_activa(request)
    if not clinica_actual:
        messages.warning(request, "Debe registrar o seleccionar una sede médica antes de gestionar sus consultorios.")
        return redirect('clinica_sedes')

    edit_mode = False
    abrir_modal_form = False
    error_pisos = None
    instance = None
    edit_id = request.GET.get('edit') or request.POST.get('consultorio_id')
    if edit_id:
        try:
            instance = Consultorio.objects.get(pk=edit_id, centro_medico=clinica_actual)
            edit_mode = True
        except Consultorio.DoesNotExist:
            messages.error(request, "El consultorio o sala solicitada no existe o no pertenece a esta sede.")
            return redirect('clinica_consultorios')

    if request.method == 'POST':
        piso_anterior = instance.piso if instance else None
        pos_anterior = instance.posicion if instance else None
        form = ConsultorioForm(request.POST, instance=instance, centro_medico=clinica_actual)
        if form.is_valid():
            with transaction.atomic():
                consultorio = form.save(commit=False)
                consultorio.centro_medico = clinica_actual
                preferida = consultorio.posicion
                if edit_mode and piso_anterior == consultorio.piso and not preferida:
                    preferida = pos_anterior
                elif edit_mode and piso_anterior != consultorio.piso and preferida == pos_anterior:
                    preferida = None
                consultorio.posicion = _resolver_posicion_en_piso(
                    clinica_actual,
                    consultorio.piso,
                    preferida=preferida,
                    excluir_pk=consultorio.pk if edit_mode else None,
                )
                consultorio.save()
            accion_txt = "actualizado" if edit_mode else "registrado"
            messages.success(request, f"El espacio '{consultorio.nombre}' fue {accion_txt} con éxito.")

            # Registro de auditoría y trazabilidad
            accion = LogAuditoria.Acciones.MODIFICACION if edit_mode else LogAuditoria.Acciones.CREACION
            piso_str = 'Planta Baja (PB)' if consultorio.piso == 0 else f'Piso {consultorio.piso}'
            desc = f"{'Modificó' if edit_mode else 'Creó'} el consultorio / sala '{consultorio.nombre}' ({piso_str})"
            metadatos = {
                'id': consultorio.id,
                'nombre': consultorio.nombre,
                'piso': consultorio.piso,
                'uso_sala': consultorio.get_uso_sala_display(),
                'equipamiento': consultorio.equipamiento or '',
                'tipo': consultorio.tipo.nombre if consultorio.tipo else consultorio.get_uso_sala_display(),
                'activo': consultorio.activo,
                'sede': clinica_actual.nombre
            }
            registrar_log_auditoria(request, accion=accion, modulo='Clínica - Consultorios y Salas', descripcion=desc, metadatos=metadatos)

            return redirect('clinica_consultorios')
        else:
            abrir_modal_form = True
            for field, errs in form.errors.items():
                for err in errs:
                    messages.error(request, f"{err}")
    else:
        form = ConsultorioForm(instance=instance, centro_medico=clinica_actual)

    estado = request.GET.get('estado', '')
    is_admin = (request.user.is_superuser or request.user.role == CustomUser.Roles.ADMIN)

    # Base de salas para la sede activa
    all_cons = Consultorio.objects.filter(centro_medico=clinica_actual)
    if estado == 'papelera' and is_admin:
        base_qs = all_cons.filter(eliminado=True).select_related('tipo')
    else:
        base_qs = all_cons.filter(eliminado=False).select_related('tipo')

    # Tipos de consultorios/salas configurados por el administrador para esta sede
    tipos_disponibles = (
        TipoConsultorio.objects.filter(centro_medico=clinica_actual, eliminado=False)
        .annotate(salas_activas_count=Count('consultorios', filter=Q(consultorios__eliminado=False), distinct=True))
        .order_by('-activo', 'nombre')
    )
    tipos_eliminados = (
        TipoConsultorio.objects.filter(centro_medico=clinica_actual, eliminado=True)
        .order_by('-fecha_eliminacion')
    )
    tipo_form = TipoConsultorioForm(centro_medico=clinica_actual, auto_id='id_tipo_%s')

    # Métricas reales y directas según la infraestructura de la sede
    metricas = all_cons.aggregate(
        total_salas=Count('id', filter=Q(eliminado=False)),
        total_activas=Count('id', filter=Q(activo=True, eliminado=False)),
        total_eliminados=Count('id', filter=Q(eliminado=True))
    )
    total_salas = metricas['total_salas'] or 0
    total_activas = metricas['total_activas'] or 0
    total_inactivas = total_salas - total_activas
    total_eliminados = metricas['total_eliminados'] or 0
    total_papelera = total_eliminados + tipos_eliminados.count()
    capacidad_total = getattr(clinica_actual, 'total_salas', 10) or 10
    salas_restantes = max(0, capacidad_total - total_salas)

    # Pisos habilitados según la configuración 2D del establecimiento (PisoEstablecimiento)
    pisos_hab = list(
        PisoEstablecimiento.objects.filter(
            centro_medico=clinica_actual,
            habilitado=True,
        ).order_by('numero_piso')
    )
    conteo_por_piso = dict(
        all_cons.filter(eliminado=False).values('piso').annotate(total=Count('id')).values_list('piso', 'total')
    )

    if pisos_hab:
        max_pisos = len(pisos_hab)
        pisos_map = {p.numero_piso: p for p in pisos_hab}
        pisos_disponibles = [p.numero_piso for p in pisos_hab]
        for p_bd in conteo_por_piso.keys():
            if p_bd is not None and p_bd not in pisos_disponibles:
                pisos_disponibles.append(p_bd)
        pisos_disponibles.sort()
        pisos_detalle = [
            {
                'piso': p,
                'nombre': pisos_map[p].nombre if p in pisos_map else ('Planta Baja (PB)' if p == 0 else f'Piso {p}'),
                'count': conteo_por_piso.get(p, 0),
                'capacidad': pisos_map[p].cantidad_salas if p in pisos_map else None,
            }
            for p in pisos_disponibles
        ]
    else:
        estructura_fb = {item['numero_piso']: item for item in clinica_actual.obtener_pisos_estructura()}
        max_pisos = max(1, len(estructura_fb) or getattr(clinica_actual, 'numero_pisos', 1) or 1)
        pisos_disponibles = sorted(set(estructura_fb.keys()) | {p for p in conteo_por_piso.keys() if p is not None})
        if not pisos_disponibles:
            pisos_disponibles = list(range(0, max_pisos))
        pisos_detalle = [
            {
                'piso': p,
                'nombre': estructura_fb[p]['nombre'] if p in estructura_fb else ('Planta Baja (PB)' if p == 0 else f'Piso {p}'),
                'count': conteo_por_piso.get(p, 0),
                'capacidad': estructura_fb[p]['cantidad_salas'] if p in estructura_fb else None,
            }
            for p in pisos_disponibles
        ]

    # Filtros de búsqueda
    q = request.GET.get('q', '').strip()
    tipo_filtro = request.GET.get('tipo', '').strip()
    uso_filtro = request.GET.get('uso', '').strip()
    piso_filtro = request.GET.get('piso', '').strip()

    consultorios_qs = base_qs
    if q:
        consultorios_qs = consultorios_qs.filter(nombre__icontains=q)
    if tipo_filtro and tipo_filtro.isdigit():
        consultorios_qs = consultorios_qs.filter(tipo_id=int(tipo_filtro))
    if uso_filtro and uso_filtro in dict(Consultorio.Usos.choices):
        consultorios_qs = consultorios_qs.filter(uso_sala=uso_filtro)
    if piso_filtro and piso_filtro.isdigit():
        consultorios_qs = consultorios_qs.filter(piso=int(piso_filtro))

    consultorios = list(consultorios_qs.order_by('piso', 'nombre'))

    # Estructura arquitectónica 2D por niveles (de arriba hacia abajo) con posiciones espaciales fijas
    salas_por_piso = {}
    for c in consultorios:
        salas_por_piso.setdefault(c.piso, []).append(c)

    edificio_niveles = []
    default_piso = pisos_disponibles[0] if pisos_disponibles else 0
    encontrado_libre = False
    for pd in pisos_detalle:
        num_piso = pd['piso']
        cap_piso = pd['capacidad'] if pd['capacidad'] is not None else 0
        usadas_piso = pd['count']
        libres_piso = max(0, cap_piso - usadas_piso)
        if not encontrado_libre and libres_piso > 0:
            default_piso = num_piso
            encontrado_libre = True
        slots_nivel, _ = _construir_slots_piso(salas_por_piso.get(num_piso, []), num_piso, cap_piso)
        edificio_niveles.append({
            'piso': num_piso,
            'nombre': pd['nombre'],
            'capacidad': cap_piso,
            'count': usadas_piso,
            'libres': libres_piso,
            'slots': slots_nivel,
        })
    edificio_niveles.sort(key=lambda n: n['piso'], reverse=True)
    tiene_tipos_activos = tipos_disponibles.filter(activo=True).exists()
    pisos_info_map = {
        str(n['piso']): {
            'nombre': n['nombre'],
            'capacidad': n['capacidad'],
            'usadas': n['count'],
            'libres': n['libres'],
        }
        for n in edificio_niveles
    }

    return render(request, 'clinica/consultorios.html', {
        'clinica_actual': clinica_actual,
        'consultorios': consultorios,
        'form': form,
        'tipo_form': tipo_form,
        'instance': instance,
        'edit_mode': edit_mode,
        'abrir_modal_form': abrir_modal_form,
        'tipos_disponibles': tipos_disponibles,
        'tipos_eliminados': tipos_eliminados,
        'tiene_tipos_activos': tiene_tipos_activos,
        'total_salas': total_salas,
        'capacidad_total': capacidad_total,
        'salas_restantes': salas_restantes,
        'max_pisos': max_pisos,
        'total_activas': total_activas,
        'total_inactivas': total_inactivas,
        'total_eliminados': total_eliminados,
        'total_papelera': total_papelera,
        'estado_actual': estado,
        'is_admin': is_admin,
        'pisos_disponibles': pisos_disponibles,
        'pisos_detalle': pisos_detalle,
        'edificio_niveles': edificio_niveles,
        'pisos_info_json': json.dumps(pisos_info_map, ensure_ascii=False),
        'usos_choices': Consultorio.Usos.choices,
        'default_piso': default_piso,
        'q': q,
        'tipo_filtro': tipo_filtro,
        'uso_filtro': uso_filtro,
        'piso_filtro': piso_filtro,
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_tipo_consultorio_guardar(request):
    """
    Permite al administrador crear o actualizar un tipo de consultorio/sala para la sede activa.
    Soporta peticiones AJAX para inserción en caliente desde el formulario.
    """
    clinica_actual = obtener_sede_activa(request)
    if not clinica_actual:
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'ok': False, 'status': 'error', 'mensaje': 'No hay sede médica activa.', 'message': 'No hay sede médica activa.'}, status=400)
        messages.error(request, 'No hay sede médica activa.')
        return redirect('clinica_sedes')

    tipo_id = request.POST.get('tipo_id')
    instance = None
    is_edit = False
    if tipo_id:
        try:
            instance = TipoConsultorio.objects.get(pk=tipo_id, centro_medico=clinica_actual)
            is_edit = True
        except TipoConsultorio.DoesNotExist:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'ok': False, 'status': 'error', 'mensaje': 'El tipo de sala no existe.', 'message': 'El tipo de sala no existe.'}, status=404)
            messages.error(request, 'El tipo de sala no existe.')
            return redirect('clinica_consultorios')

    form = TipoConsultorioForm(request.POST, instance=instance, centro_medico=clinica_actual)
    if form.is_valid():
        tipo = form.save(commit=False)
        tipo.centro_medico = clinica_actual
        tipo.save()

        # Registro de auditoría
        accion = LogAuditoria.Acciones.MODIFICACION if is_edit else LogAuditoria.Acciones.CREACION
        desc = f"{'Modificó' if is_edit else 'Creó'} el tipo de consultorio / sala '{tipo.nombre}'"
        metadatos = {
            'id': tipo.id,
            'nombre': tipo.nombre,
            'descripcion': tipo.descripcion or '',
            'activo': tipo.activo,
            'sede': clinica_actual.nombre
        }
        registrar_log_auditoria(request, accion=accion, modulo='Clínica - Consultorios y Salas', descripcion=desc, metadatos=metadatos)

        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({
                'ok': True,
                'status': 'ok',
                'mensaje': f"Tipo de espacio '{tipo.nombre}' guardado exitosamente.",
                'message': f"Tipo de espacio '{tipo.nombre}' guardado exitosamente.",
                'id': tipo.id,
                'nombre': tipo.nombre,
                'descripcion': tipo.descripcion or '',
                'activo': tipo.activo
            })

        messages.success(request, f"Tipo de espacio '{tipo.nombre}' guardado exitosamente.")
        return redirect('clinica_consultorios')
    else:
        err_msg = "; ".join([f"{err}" for field, errs in form.errors.items() for err in errs])
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'ok': False, 'status': 'error', 'mensaje': err_msg, 'message': err_msg}, status=400)
        messages.error(request, err_msg)

    return redirect('clinica_consultorios')


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_tipo_consultorio_eliminar(request, pk):
    """
    Borrado lógico de un tipo de consultorio/sala creado por el administrador.
    Valida que esté desactivado y que no tenga consultorios no eliminados asignados.
    """
    clinica_actual = obtener_sede_activa(request)
    try:
        tipo = TipoConsultorio.objects.get(pk=pk, centro_medico=clinica_actual, eliminado=False)
        if tipo.activo:
            messages.warning(request, f"No se puede mover a papelera un tipo de sala activo. Debe desactivar '{tipo.nombre}' primero.")
            return redirect('clinica_consultorios')

        if tipo.consultorios.filter(eliminado=False).exists():
            count = tipo.consultorios.filter(eliminado=False).count()
            messages.error(request, f"No se puede mover a papelera el tipo '{tipo.nombre}' porque está asignado a {count} consultorio(s) o sala(s) activo(s) o no eliminados.")
            return redirect('clinica_consultorios')

        tipo.eliminado = True
        tipo.fecha_eliminacion = timezone.now()
        tipo.activo = False
        tipo.save(update_fields=['eliminado', 'fecha_eliminacion', 'activo'])

        desc = f"Movió a la papelera (borrado lógico) el tipo de consultorio / sala '{tipo.nombre}'"
        metadatos = {
            'id': tipo.id,
            'nombre': tipo.nombre,
            'sede': clinica_actual.nombre,
            'eliminado': True
        }
        registrar_log_auditoria(request, accion=LogAuditoria.Acciones.ELIMINACION, modulo='Clínica - Consultorios y Salas', descripcion=desc, metadatos=metadatos)

        messages.success(request, f"Tipo de sala '{tipo.nombre}' enviado a la papelera.")
    except TipoConsultorio.DoesNotExist:
        messages.error(request, "El tipo de sala solicitado no existe o ya fue eliminado.")
    return redirect('clinica_consultorios')


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_tipo_consultorio_restaurar(request, pk):
    """
    Restaura un tipo de consultorio desde la papelera en estado desactivado.
    """
    clinica_actual = obtener_sede_activa(request)
    tipo = get_object_or_404(TipoConsultorio, pk=pk, centro_medico=clinica_actual, eliminado=True)
    tipo.eliminado = False
    tipo.fecha_eliminacion = None
    tipo.activo = False
    tipo.save(update_fields=['eliminado', 'fecha_eliminacion', 'activo'])

    registrar_log_auditoria(
        request,
        accion=LogAuditoria.Acciones.ACTIVACION,
        modulo='Clínica - Consultorios y Salas',
        descripcion=f"Restauró el tipo de sala '{tipo.nombre}' desde la papelera en estado desactivado",
        metadatos={'id': tipo.id, 'nombre': tipo.nombre, 'eliminado': False}
    )
    messages.success(request, f"Tipo de sala '{tipo.nombre}' restaurado con éxito en estado Inactivo.")
    return redirect('clinica_consultorios')


def _normalizar_posiciones_piso_db(centro_medico, piso, cap_piso):
    """Persiste posiciones determinísticas para salas de un piso que aún no tengan posición fija."""
    salas = list(Consultorio.objects.select_for_update().filter(centro_medico=centro_medico, eliminado=False, piso=piso))
    _, slot_map = _construir_slots_piso(salas, piso, cap_piso)
    for pos, sala in slot_map.items():
        if sala.posicion != pos:
            sala.posicion = pos
            sala.save(update_fields=['posicion'])


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_consultorio_mover(request, pk):
    """
    Mueve un consultorio/sala a otro espacio o piso mediante Drag & Drop.
    Soporta intercambio directo con otra sala o ampliación (+1 espacio) en el piso destino si está lleno.
    """
    clinica_actual = obtener_sede_activa(request)
    if not clinica_actual:
        return JsonResponse({'ok': False, 'mensaje': 'No hay sede médica activa.', 'data': {}}, status=400)

    try:
        payload = json.loads(request.body.decode('utf-8')) if request.content_type == 'application/json' else request.POST
    except (ValueError, UnicodeDecodeError):
        payload = request.POST

    def _to_int(val):
        try:
            return int(val) if val not in (None, '') else None
        except (TypeError, ValueError):
            return None

    target_piso = _to_int(payload.get('target_piso'))
    target_posicion = _to_int(payload.get('target_posicion'))
    swap_id = _to_int(payload.get('swap_consultorio_id'))
    ampliar_piso = str(payload.get('ampliar_piso', '')).lower() in ('1', 'true', 'yes', 'on')

    with transaction.atomic():
        centro = CentroMedico.objects.select_for_update().get(pk=clinica_actual.pk)
        _asegurar_pisos_sede(centro)

        try:
            consultorio = Consultorio.objects.select_for_update().get(pk=pk, centro_medico=centro, eliminado=False)
        except Consultorio.DoesNotExist:
            return JsonResponse({'ok': False, 'mensaje': 'El espacio solicitado no existe en esta sede.', 'data': {}}, status=404)

        piso_origen = consultorio.piso
        pisos_cfg_map = {
            p.numero_piso: p
            for p in PisoEstablecimiento.objects.select_for_update().filter(centro_medico=centro, habilitado=True)
        }

        if swap_id:
            if swap_id == consultorio.pk:
                return JsonResponse({'ok': True, 'mensaje': 'Sin cambios.', 'data': {}})
            try:
                otro = Consultorio.objects.select_for_update().get(pk=swap_id, centro_medico=centro, eliminado=False)
            except Consultorio.DoesNotExist:
                return JsonResponse({'ok': False, 'mensaje': 'La sala destino no existe.', 'data': {}}, status=404)

            cap_orig = pisos_cfg_map[piso_origen].cantidad_salas if piso_origen in pisos_cfg_map else 0
            cap_dest = pisos_cfg_map[otro.piso].cantidad_salas if otro.piso in pisos_cfg_map else 0
            _normalizar_posiciones_piso_db(centro, piso_origen, cap_orig)
            if otro.piso != piso_origen:
                _normalizar_posiciones_piso_db(centro, otro.piso, cap_dest)
            consultorio.refresh_from_db()
            otro.refresh_from_db()

            piso_a, pos_a = consultorio.piso, consultorio.posicion
            piso_b, pos_b = otro.piso, otro.posicion
            consultorio.piso, consultorio.posicion = piso_b, pos_b
            otro.piso, otro.posicion = piso_a, pos_a
            consultorio.save(update_fields=['piso', 'posicion'])
            otro.save(update_fields=['piso', 'posicion'])

            registrar_log_auditoria(
                request,
                accion=LogAuditoria.Acciones.MODIFICACION,
                modulo='Clínica - Consultorios y Salas',
                descripcion=f"Intercambió ubicación entre '{consultorio.nombre}' y '{otro.nombre}'",
                metadatos={'id': consultorio.id, 'swap_id': otro.id, 'sede': centro.nombre},
            )
            return JsonResponse({
                'ok': True,
                'mensaje': f"Se intercambió '{consultorio.nombre}' con '{otro.nombre}'.",
                'data': {'piso': consultorio.piso, 'posicion': consultorio.posicion},
            })

        if target_piso is None:
            return JsonResponse({'ok': False, 'mensaje': 'Debe indicar un piso destino válido.', 'data': {}}, status=400)

        piso_cfg = pisos_cfg_map.get(target_piso)
        if not piso_cfg:
            nombre_p = 'Planta Baja' if target_piso == 0 else f'Piso {target_piso}'
            return JsonResponse({'ok': False, 'mensaje': f"{nombre_p} no está habilitado en esta sede.", 'data': {}}, status=400)

        _normalizar_posiciones_piso_db(centro, target_piso, piso_cfg.cantidad_salas)
        if piso_origen != target_piso:
            cap_orig = pisos_cfg_map[piso_origen].cantidad_salas if piso_origen in pisos_cfg_map else 0
            _normalizar_posiciones_piso_db(centro, piso_origen, cap_orig)
        consultorio.refresh_from_db()

        usadas_destino = (
            Consultorio.objects.filter(centro_medico=centro, eliminado=False, piso=target_piso)
            .exclude(pk=consultorio.pk)
            .count()
        )
        ampliado = False
        if target_piso != piso_origen and usadas_destino >= piso_cfg.cantidad_salas:
            if not ampliar_piso:
                return JsonResponse({
                    'ok': False,
                    'mensaje': f"{piso_cfg.nombre} ya tiene todos sus espacios ocupados ({usadas_destino}/{piso_cfg.cantidad_salas}).",
                    'data': {
                        'code': 'PISO_LLENO',
                        'piso': target_piso,
                        'piso_nombre': piso_cfg.nombre,
                        'usadas': usadas_destino,
                        'capacidad': piso_cfg.cantidad_salas,
                    },
                })
            piso_cfg.cantidad_salas = usadas_destino + 1
            piso_cfg.save(update_fields=['cantidad_salas'])
            centro.sincronizar_totales_desde_pisos(save=True)
            ampliado = True

        preferida = target_posicion if (target_posicion and 1 <= target_posicion <= piso_cfg.cantidad_salas) else None
        nueva_pos = _resolver_posicion_en_piso(centro, target_piso, preferida=preferida, excluir_pk=consultorio.pk)
        consultorio.piso = target_piso
        consultorio.posicion = nueva_pos
        consultorio.save(update_fields=['piso', 'posicion'])

        extra_desc = " (ampliando +1 espacio en la sede)" if ampliado else ""
        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.MODIFICACION,
            modulo='Clínica - Consultorios y Salas',
            descripcion=f"Movió '{consultorio.nombre}' a {piso_cfg.nombre} · Espacio #{nueva_pos}{extra_desc}",
            metadatos={
                'id': consultorio.id,
                'piso': target_piso,
                'posicion': nueva_pos,
                'ampliado': ampliado,
                'sede': centro.nombre,
            },
        )
        return JsonResponse({
            'ok': True,
            'mensaje': f"'{consultorio.nombre}' movido a {piso_cfg.nombre} (Espacio #{nueva_pos}){' y capacidad ampliada +1' if ampliado else ''}.",
            'data': {
                'piso': target_piso,
                'posicion': nueva_pos,
                'ampliado': ampliado,
                'nueva_capacidad': piso_cfg.cantidad_salas,
            },
        })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_consultorio_toggle_activo(request, pk):
    """
    Alterna el estado operativo (Activo/Inactivo) de un consultorio o sala.
    """
    clinica_actual = obtener_sede_activa(request)
    try:
        consultorio = Consultorio.objects.get(pk=pk, centro_medico=clinica_actual, eliminado=False)
        consultorio.activo = not consultorio.activo
        consultorio.save()
        estado_txt = "activado" if consultorio.activo else "desactivado"

        accion = LogAuditoria.Acciones.ACTIVACION if consultorio.activo else LogAuditoria.Acciones.DESACTIVACION
        desc = f"{'Activó' if consultorio.activo else 'Desactivó'} el consultorio / sala '{consultorio.nombre}' (Piso {consultorio.piso})"
        metadatos = {
            'id': consultorio.id,
            'nombre': consultorio.nombre,
            'piso': consultorio.piso,
            'tipo': consultorio.tipo.nombre if consultorio.tipo else 'Sin tipo',
            'activo': consultorio.activo,
            'sede': clinica_actual.nombre
        }
        registrar_log_auditoria(request, accion=accion, modulo='Clínica - Consultorios y Salas', descripcion=desc, metadatos=metadatos)

        messages.success(request, f"El espacio '{consultorio.nombre}' ha sido {estado_txt} con éxito.")
    except Consultorio.DoesNotExist:
        messages.error(request, "El consultorio solicitado no existe o está en la papelera.")
    return redirect('clinica_consultorios')


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_consultorio_eliminar(request, pk):
    """
    Ejecuta el borrado lógico de un consultorio o sala (2 pasos: Desactivar -> Papelera).
    """
    clinica_actual = obtener_sede_activa(request)
    try:
        consultorio = Consultorio.objects.get(pk=pk, centro_medico=clinica_actual, eliminado=False)

        # 1. Validación de 2 pasos: primero debe estar desactivado
        if consultorio.activo:
            messages.warning(request, f"No se puede mover a papelera un consultorio activo. Debe desactivar '{consultorio.nombre}' primero.")
            return redirect('clinica_consultorios')

        # 2. Validación de citas activas pendientes (no históricas)
        from apps.clinica.models import CitaMedica
        hoy = timezone.localdate()
        citas_activas = CitaMedica.objects.filter(
            consultorio=consultorio,
            estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA],
            fecha__gte=hoy
        ).exists()
        if citas_activas:
            messages.error(
                request,
                f"No se puede mover a papelera el consultorio '{consultorio.nombre}' porque cuenta con citas médicas activas pendientes o en sala de espera."
            )
            return redirect('clinica_consultorios')

        # 3. Borrado lógico
        nombre = consultorio.nombre
        cons_id = consultorio.id
        piso = consultorio.piso
        tipo_nombre = consultorio.tipo.nombre if consultorio.tipo else 'Sin tipo'

        consultorio.eliminado = True
        consultorio.fecha_eliminacion = timezone.now()
        consultorio.activo = False
        consultorio.save(update_fields=['eliminado', 'fecha_eliminacion', 'activo'])

        desc = f"Movió a la papelera (borrado lógico) el consultorio / sala '{nombre}' (Piso {piso})"
        metadatos = {
            'id': cons_id,
            'nombre': nombre,
            'piso': piso,
            'tipo': tipo_nombre,
            'sede': clinica_actual.nombre,
            'eliminado': True
        }
        registrar_log_auditoria(request, accion=LogAuditoria.Acciones.ELIMINACION, modulo='Clínica - Consultorios y Salas', descripcion=desc, metadatos=metadatos)

        messages.success(request, f"El consultorio o sala '{nombre}' ha sido enviado a la papelera.")
    except Consultorio.DoesNotExist:
        messages.error(request, "El consultorio solicitado no existe o ya fue eliminado.")
    return redirect('clinica_consultorios')


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def clinica_consultorio_restaurar(request, pk):
    """
    Restaura un consultorio desde la papelera devolviéndolo al estado inactivo/desactivado.
    """
    clinica_actual = obtener_sede_activa(request)
    consultorio = get_object_or_404(Consultorio, pk=pk, centro_medico=clinica_actual, eliminado=True)
    consultorio.eliminado = False
    consultorio.fecha_eliminacion = None
    consultorio.activo = False  # Se restaura desactivado por precaución
    consultorio.save(update_fields=['eliminado', 'fecha_eliminacion', 'activo'])

    registrar_log_auditoria(
        request,
        accion=LogAuditoria.Acciones.ACTIVACION,
        modulo='Clínica - Consultorios y Salas',
        descripcion=f"Restauró el consultorio '{consultorio.nombre}' desde la papelera en estado desactivado",
        metadatos={'id': consultorio.id, 'nombre': consultorio.nombre, 'eliminado': False}
    )
    messages.success(request, f"El consultorio '{consultorio.nombre}' ha sido restaurado con éxito en estado Inactivo.")
    return redirect('clinica_consultorios')




@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def editar_reporte_config(request):
    """
    Configura el membrete institucional (encabezado) utilizado en todos los reportes impresos e informes PDF.

    Flujo de ejecución:
    1. Verifica que el usuario tenga privilegios de administrador ('ADMIN').
    2. Recupera la instancia única de `ReportHeaderConfig` (Patrón Singleton con `get_solo()`).
    3. Si la configuración está vacía, autocompleta los campos iniciales tomando los datos de la sede activa.
    4. Procesa y guarda los cambios de nit, teléfono, dirección, logo y frases institucionales.

    Parámetros:
        request (HttpRequest): Petición HTTP del formulario de configuración de reportes.

    Retorna:
        HttpResponse: Render del template 'clinica/reporte_config.html'.
    """
    sede = obtener_sede_activa(request)
    config = ReportHeaderConfig.get_solo(sede=sede)

    if not config.centro_medico and sede:
        config.centro_medico = sede
        config.save()
            
    if request.method == 'POST':
        form = ReportHeaderConfigForm(request.POST, request.FILES, instance=config)
        if form.is_valid():
            form.save()
            registrar_log_auditoria(
                request,
                accion=LogAuditoria.Acciones.MODIFICACION,
                modulo='Clínica - Membrete de Reportes',
                descripcion='Actualizó la configuración institucional del membrete y encabezado de reportes médicos',
                metadatos={'sede': config.centro_medico.nombre if config.centro_medico else None, 'nit': config.centro_medico.nit if config.centro_medico else None}
            )
            messages.success(request, 'El encabezado de los reportes se ha configurado correctamente.')
            return redirect('editar_reporte_config')
    else:
        form = ReportHeaderConfigForm(instance=config)
        
    today_str = timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')
        
    return render(request, 'configuracion/reporte_config.html', {
        'form': form,
        'config': config,
        'today_str': today_str
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def editar_ticket_config(request):
    """
    Configura el diseño, encabezado, campos visibles y textos promocionales del Ticket Térmico POS (80mm/58mm).
    """
    sede = obtener_sede_activa(request)
    config = TicketConfig.get_solo(sede=sede)

    if not config.centro_medico and sede:
        config.centro_medico = sede
        config.save()
            
    if request.method == 'POST':
        form = TicketConfigForm(request.POST, instance=config)
        if form.is_valid():
            form.save()
            registrar_log_auditoria(
                request,
                accion=LogAuditoria.Acciones.MODIFICACION,
                modulo='Clínica - Configuración Ticket Térmico',
                descripcion='Actualizó los parámetros visuales y de impresión del ticket térmico de atención médica',
                metadatos={'ancho_papel': config.ancho_papel, 'mostrar_qr': config.mostrar_qr}
            )
            messages.success(request, 'La configuración del ticket térmico ha sido guardada correctamente.')
            return redirect('editar_ticket_config')
    else:
        form = TicketConfigForm(instance=config)
        
    today_str = timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')
        
    return render(request, 'configuracion/ticket_config.html', {
        'form': form,
        'config': config,
        'today_str': today_str
    })


# ==============================================================================
# GESTIÓN DE ESPECIALIDADES MÉDICAS Y ASIGNACIÓN A PROFESIONALES (MÉDICOS)
# ==============================================================================
@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.MEDICO, CustomUser.Roles.RECEPCIONISTA)
def medico_especialidades(request):
    """
    Vista principal del catálogo de especialidades médicas.
    Permite visualizar la lista completa, estadísticas de cobertura,
    crear nuevas especialidades y gestionar la asignación de médicos.
    """
    user = request.user
    is_admin = user.role == CustomUser.Roles.ADMIN or user.is_superuser
    is_medico = user.role == CustomUser.Roles.MEDICO
    is_recepcion = user.role == CustomUser.Roles.RECEPCIONISTA

    clinica_actual = obtener_sede_activa(request)
    estado = request.GET.get('estado', '')

    all_esp = Especialidad.objects.all()
    if clinica_actual:
        all_esp = all_esp.filter(Q(centro_medico=clinica_actual) | Q(centro_medico__isnull=True))

    # Filtro de médicos activos pertenecientes a esta sede o con horarios configurados en consultorios de esta sede
    if clinica_actual:
        filtro_medico_sede = Q(medicos__is_active=True, medicos__eliminado=False) & (
            Q(medicos__persona__centro_medico=clinica_actual) |
            Q(medicos__horarios_atencion__consultorio__centro_medico=clinica_actual, medicos__horarios_atencion__activo=True)
        )
        medicos_sede_prefetch = Prefetch(
            'medicos',
            queryset=CustomUser.objects.filter(
                role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False
            ).filter(
                Q(persona__centro_medico=clinica_actual) |
                Q(horarios_atencion__consultorio__centro_medico=clinica_actual, horarios_atencion__activo=True)
            ).distinct().select_related('persona'),
            to_attr='medicos_sede'
        )
    else:
        filtro_medico_sede = Q(medicos__is_active=True, medicos__eliminado=False)
        medicos_sede_prefetch = Prefetch(
            'medicos',
            queryset=CustomUser.objects.filter(
                role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False
            ).select_related('persona'),
            to_attr='medicos_sede'
        )

    # Filtrar según estado (papelera vs catálogo operativo)
    if estado == 'papelera' and is_admin:
        especialidades_qs = all_esp.filter(eliminado=True).annotate(
            _total_medicos_activos=Count('medicos', filter=filtro_medico_sede, distinct=True)
        ).prefetch_related(medicos_sede_prefetch).order_by('-fecha_eliminacion')
    else:
        especialidades_qs = all_esp.filter(eliminado=False).annotate(
            _total_medicos_activos=Count('medicos', filter=filtro_medico_sede, distinct=True)
        ).prefetch_related(medicos_sede_prefetch).order_by('nombre')

    # Inyectar `medicos_lista` para cada especialidad según la sede activa
    especialidades_lista = []
    for esp in especialidades_qs:
        esp.medicos_lista = getattr(esp, 'medicos_sede', list(esp.medicos.all()))
        especialidades_lista.append(esp)

    # Lista de todos los médicos activos de la clínica / sistema
    medicos_qs = CustomUser.objects.filter(
        role=CustomUser.Roles.MEDICO, is_active=True, eliminado=False
    ).select_related('persona').order_by('persona__nombres', 'persona__apellido_paterno')

    # Estadísticas consolidadas con ORM
    stats = all_esp.aggregate(
        total=Count('id', filter=Q(eliminado=False)),
        activas=Count('id', filter=Q(activo=True, eliminado=False)),
        inactivas=Count('id', filter=Q(activo=False, eliminado=False)),
        papelera=Count('id', filter=Q(eliminado=True))
    )
    total_especialidades = stats['total'] or 0
    activas_count = stats['activas'] or 0
    inactivas_count = stats['inactivas'] or 0
    papelera_count = stats['papelera'] or 0
    
    # Médicos únicos con al menos 1 especialidad asignada en la sede activa
    if clinica_actual:
        total_medicos_clinica = medicos_qs.filter(
            Q(persona__centro_medico=clinica_actual) |
            Q(horarios_atencion__consultorio__centro_medico=clinica_actual, horarios_atencion__activo=True)
        ).distinct().count()

        total_medicos_asignados = MedicoEspecialidad.objects.filter(
            activo=True, especialidad__activo=True, especialidad__eliminado=False, medico__eliminado=False
        ).filter(
            Q(medico__persona__centro_medico=clinica_actual) |
            Q(medico__horarios_atencion__consultorio__centro_medico=clinica_actual, medico__horarios_atencion__activo=True)
        ).values('medico_id').distinct().count()
    else:
        total_medicos_clinica = medicos_qs.count()
        total_medicos_asignados = MedicoEspecialidad.objects.filter(
            activo=True, especialidad__activo=True, especialidad__eliminado=False, medico__eliminado=False
        ).values('medico_id').distinct().count()

    form = EspecialidadForm()

    return render(request, 'clinica/medicos/especialidades.html', {
        'especialidades': especialidades_lista,
        'medicos_disponibles': medicos_qs,
        'total_especialidades': total_especialidades,
        'activas_count': activas_count,
        'inactivas_count': inactivas_count,
        'papelera_count': papelera_count,
        'estado_actual': estado,
        'total_medicos_asignados': total_medicos_asignados,
        'total_medicos_clinica': total_medicos_clinica,
        'clinica_actual': clinica_actual,
        'is_admin': is_admin,
        'form': form,
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def especialidad_guardar(request):
    """
    Endpoint AJAX para crear o actualizar una especialidad médica,
    incluyendo asignación inicial o modificación de médicos.
    """
    especialidad_id = request.POST.get('especialidad_id')
    instancia = None
    if especialidad_id:
        instancia = get_object_or_404(Especialidad, pk=especialidad_id)

    form = EspecialidadForm(request.POST, instance=instancia)
    if form.is_valid():
        with transaction.atomic():
            esp = form.save()

            # Procesar lista de médicos asignados (IDs de CustomUser)
            medicos_ids = request.POST.getlist('medicos_ids')
            if medicos_ids:
                medicos_validos = CustomUser.objects.filter(id__in=medicos_ids, role=CustomUser.Roles.MEDICO, is_active=True)
                esp.medicos.set(medicos_validos)
            else:
                esp.medicos.clear()

            accion_txt = 'Actualizó' if instancia else 'Creó'
            registrar_log_auditoria(
                request,
                accion=LogAuditoria.Acciones.MODIFICACION if instancia else LogAuditoria.Acciones.CREACION,
                modulo='Médicos - Especialidades',
                descripcion=f"{accion_txt} la especialidad médica '{esp.nombre}' con {esp.medicos.count()} médicos asignados.",
                metadatos={'especialidad_id': esp.id, 'nombre': esp.nombre, 'medicos_asignados': list(esp.medicos.values_list('id', flat=True))}
            )

        return JsonResponse({
            'ok': True,
            'mensaje': f"Especialidad '{esp.nombre}' guardada exitosamente con {esp.medicos.count()} médico(s) asignado(s).",
            'data': {
                'id': esp.id,
                'nombre': esp.nombre,
                'codigo': esp.codigo or '',
                'descripcion': esp.descripcion or '',
                'icono': esp.icono,
                'color': esp.color,
                'activo': esp.activo,
                'total_medicos': esp.medicos.count()
            }
        })
    else:
        # Construir mensaje de error amigable identificando con claridad el campo con error
        errores_lista = []
        for field, errs in form.errors.items():
            field_obj = form.fields.get(field)
            field_label = (getattr(field_obj, 'label', None) or field).replace('_', ' ').capitalize()
            errores_lista.append(f"{field_label}: {errs[0]}")
        mensaje_error = " | ".join(errores_lista) if errores_lista else 'Datos inválidos en el formulario.'
        return JsonResponse({'ok': False, 'mensaje': mensaje_error, 'errores': form.errors}, status=400)


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def especialidad_asignar_medicos(request, pk):
    """
    Endpoint AJAX dedicado a la asignación / desasignación rápida de médicos a una especialidad.
    """
    especialidad = get_object_or_404(Especialidad, pk=pk)

    try:
        data = json.loads(request.body) if request.body and request.content_type == 'application/json' else request.POST
        if hasattr(data, 'getlist'):
            medicos_ids = data.getlist('medicos_ids')
        elif isinstance(data, dict):
            medicos_ids = data.get('medicos_ids', [])
        else:
            medicos_ids = []
    except Exception:
        medicos_ids = request.POST.getlist('medicos_ids')

    with transaction.atomic():
        medicos_validos = list(CustomUser.objects.filter(id__in=medicos_ids, role=CustomUser.Roles.MEDICO, is_active=True))
        especialidad.medicos.set(medicos_validos)

        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.MODIFICACION,
            modulo='Médicos - Especialidades',
            descripcion=f"Actualizó la asignación de médicos en '{especialidad.nombre}' (Total: {len(medicos_validos)} asignados).",
            metadatos={'especialidad_id': especialidad.id, 'medicos_asignados': [m.id for m in medicos_validos]}
        )

    return JsonResponse({
        'ok': True,
        'mensaje': f"Se han asignado {len(medicos_validos)} médico(s) a la especialidad '{especialidad.nombre}'.",
        'total_medicos': len(medicos_validos),
        'especialidad_id': especialidad.id
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def especialidad_toggle_estado(request, pk):
    """
    Pausa o reactiva una especialidad médica vía AJAX.
    """
    especialidad = get_object_or_404(Especialidad, pk=pk, eliminado=False)
    especialidad.activo = not especialidad.activo
    especialidad.save(update_fields=['activo'])

    estado_txt = "activada" if especialidad.activo else "pausada"
    registrar_log_auditoria(
        request,
        accion=LogAuditoria.Acciones.MODIFICACION,
        modulo='Médicos - Especialidades',
        descripcion=f"Cambió el estado de la especialidad '{especialidad.nombre}' a {estado_txt.upper()}.",
        metadatos={'especialidad_id': especialidad.id, 'activo': especialidad.activo}
    )

    return JsonResponse({
        'ok': True,
        'activo': especialidad.activo,
        'mensaje': f"La especialidad '{especialidad.nombre}' ha sido {estado_txt} correctamente."
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def especialidad_eliminar(request, pk):
    """
    Mueve una especialidad a la papelera (borrado lógico en 2 pasos).
    Requiere que primero esté pausada y que no tenga citas futuras pendientes ni turnos activos.
    """
    especialidad = get_object_or_404(Especialidad, pk=pk, eliminado=False)

    # Protección de Consulta General como servicio base
    if especialidad.slug == 'consulta-general' or especialidad.nombre.strip().lower() == 'consulta general':
        return JsonResponse({
            'ok': False,
            'mensaje': "Consulta General es el servicio base institucional de la clínica y no puede ser eliminada."
        }, status=400)

    # Regla de 2 pasos: primero deshabilitar/pausar
    if especialidad.activo:
        return JsonResponse({
            'ok': False,
            'mensaje': "Debe pausar o desactivar la especialidad antes de poder moverla a la papelera."
        }, status=400)

    # Verificar citas activas pendientes (no históricas)
    hoy = timezone.localdate()
    citas_pendientes = CitaMedica.objects.filter(
        especialidad=especialidad,
        estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA],
        fecha__gte=hoy
    ).count()
    if citas_pendientes > 0:
        return JsonResponse({
            'ok': False,
            'mensaje': f"No se puede mover '{especialidad.nombre}' a la papelera porque tiene {citas_pendientes} cita(s) médica(s) activa(s) o pendiente(s). Cancele o reasigne esas citas primero."
        }, status=400)

    horarios_activos = HorarioMedico.objects.filter(especialidad=especialidad, activo=True).count()
    if horarios_activos > 0:
        return JsonResponse({
            'ok': False,
            'mensaje': f"No se puede mover '{especialidad.nombre}' a la papelera porque tiene {horarios_activos} horario(s) médico(s) activo(s). Desactive o reasigne los horarios primero."
        }, status=400)

    nombre = especialidad.nombre
    with transaction.atomic():
        especialidad.activo = False
        especialidad.eliminado = True
        especialidad.fecha_eliminacion = timezone.now()
        especialidad.save(update_fields=['activo', 'eliminado', 'fecha_eliminacion'])

        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.ELIMINACION,
            modulo='Médicos - Especialidades',
            descripcion=f"Movió la especialidad médica '{nombre}' a la papelera.",
            metadatos={'especialidad_id': especialidad.id, 'nombre': nombre}
        )

    return JsonResponse({
        'ok': True,
        'mensaje': f"La especialidad '{nombre}' fue movida a la papelera de reciclaje."
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def especialidad_restaurar(request, pk):
    """
    Restaura una especialidad desde la papelera de reciclaje a estado pausado/inactivo.
    """
    especialidad = get_object_or_404(Especialidad, pk=pk, eliminado=True)

    with transaction.atomic():
        especialidad.eliminado = False
        especialidad.fecha_eliminacion = None
        especialidad.activo = False  # Restaura en estado pausado para verificación del administrador
        especialidad.save(update_fields=['eliminado', 'fecha_eliminacion', 'activo'])

        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.ACTIVACION,
            modulo='Médicos - Especialidades',
            descripcion=f"Restauró la especialidad médica '{especialidad.nombre}' desde la papelera (queda pausada).",
            metadatos={'especialidad_id': especialidad.id, 'nombre': especialidad.nombre}
        )

    return JsonResponse({
        'ok': True,
        'mensaje': f"La especialidad '{especialidad.nombre}' ha sido restaurada con éxito. Recuerde activarla cuando esté lista para operar."
    })



