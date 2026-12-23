from django.conf import settings
import json
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.http import HttpResponse, JsonResponse
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST, require_http_methods
from django.contrib import messages
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.db import transaction
from django.db.models import Count, Q

from .models import (
    Persona,
    CustomUser,
    ContactoEmergencia,
    PreferenciaUsuario,
    NotificacionUsuario,
    generar_email_provisional_paciente,
)
from .notifications import sincronizar_recordatorios_citas
from .forms import PersonalClinicaForm
from .decorators import requiere_roles
from .email_service import (
    email_verification_token_generator,
    enviar_correo_verificacion,
    es_correo_real_verificable,
)
from apps.clinica.helpers import obtener_sede_activa
from apps.auditoria.services import registrar_log_auditoria
from apps.auditoria.models import LogAuditoria

def es_administrador(user):
    """
    Verifica si el usuario posee privilegios administrativos dentro del sistema.

    Parámetros:
        user (CustomUser): Instancia del usuario autenticado a evaluar.

    Retorna:
        bool: True si el usuario está autenticado y es superusuario o posee el rol 'ADMIN'.
    """
    return user.is_authenticated and (user.is_superuser or getattr(user, 'role', '') == 'ADMIN')


def home(request):
    """
    Renderiza la página pública principal (landing page / portal web) del centro médico.

    Plantilla aislada en: `templates/web/index.html` (Separada del sistema interno).

    Parámetros:
        request (HttpRequest): Objeto con los datos de la petición HTTP.

    Retorna:
        HttpResponse: Render del template 'web/index.html'.
    """
    return render(request, 'web/index.html')


@never_cache
@csrf_protect
def login_usuario(request):
    """
    Gestiona el proceso de autenticación de usuarios en la plataforma.

    Flujo de ejecución:
    1. Si el usuario ya está autenticado, lo redirige directamente al dashboard.
    2. Procesa peticiones POST validando las credenciales (correo y contraseña).
    3. Si las credenciales son válidas y la cuenta está activa:
       - Inicia la sesión HTTP con `login(request, user)`.
       - Registra la huella digital en el módulo de auditoría (`LOGIN`).
       - Redirige al panel principal ('dashboard').
    4. Maneja errores informando si la cuenta está desactivada o si las credenciales son erróneas.

    Parámetros:
        request (HttpRequest): Petición HTTP que contiene datos del formulario de ingreso.

    Retorna:
        HttpResponse: Redirección al dashboard o renderizado del formulario con mensajes de error.
    """
    if request.user.is_authenticated:
        return redirect('dashboard')

    next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()

    if request.method == 'POST':
        email = request.POST.get('username')
        password = request.POST.get('password')
        
        user = authenticate(request, username=email, password=password)
        if user is not None:
            if getattr(user, 'eliminado', False):
                messages.error(request, 'La cuenta solicitada no existe o no se encuentra disponible.')
            elif user.is_active:
                login(request, user)
                registrar_log_auditoria(
                    request=request,
                    accion=LogAuditoria.Acciones.LOGIN,
                    modulo='Autenticación',
                    descripcion=f"Inicio de sesión exitoso de {user.email}",
                    metadatos={'email': user.email, 'rol': user.get_role_display()},
                    user=user
                )
                if next_url and url_has_allowed_host_and_scheme(
                    next_url,
                    allowed_hosts={request.get_host()},
                    require_https=request.is_secure(),
                ):
                    return redirect(next_url)
                return redirect('dashboard')
            else:
                messages.error(request, 'Cuenta desactivada. Contacte al administrador.')
        else:
            messages.error(request, 'Correo o contraseña incorrectos.')

    cuentas_rapidas = []
    if settings.DEBUG:
        from .demo_accounts import asegurar_usuarios_demo
        cuentas_rapidas = asegurar_usuarios_demo()

    return render(request, 'usuarios/login.html', {
        'cuentas_rapidas': cuentas_rapidas,
        'next_url': next_url,
    })


@require_POST
def logout_usuario(request):
    """
    Finaliza la sesión del usuario actual de manera segura (solo vía POST).

    Flujo de ejecución:
    1. Si el usuario está autenticado, registra el evento de salida en el log de auditoría (`LOGOUT`).
    2. Cierra la sesión activa con `logout(request)`.
    3. Redirige a la pantalla de inicio de sesión.

    Parámetros:
        request (HttpRequest): Petición HTTP activa.

    Retorna:
        HttpResponse: Redirección a la vista 'login_usuario'.
    """
    if request.user.is_authenticated:
        registrar_log_auditoria(
            request=request,
            accion=LogAuditoria.Acciones.LOGOUT,
            modulo='Autenticación',
            descripcion=f"Cierre de sesión de {request.user.email}",
            metadatos={'email': request.user.email, 'rol': request.user.get_role_display()},
            user=request.user
        )
    logout(request)
    return redirect('login_usuario')


@login_required
def dashboard(request):
    """
    Muestra el panel principal de control (Dashboard) según el rol y permisos del usuario.

    Parámetros:
        request (HttpRequest): Petición HTTP autenticada.

    Retorna:
        HttpResponse: Render del template 'usuarios/dashboard.html'.
    """
    return render(request, 'usuarios/dashboard.html')


@login_required
def mi_perfil(request):
    """
    Muestra el perfil del usuario autenticado reutilizando la vista oficial de ficha (`detalle_usuario`).
    """
    persona = Persona.objects.filter(user=request.user).first()
    if persona is None:
        messages.info(request, "Tu cuenta no tiene una ficha personal asociada todavía.")
        return redirect('dashboard')
    return detalle_usuario(request, pk=persona.pk)


@login_required
@require_POST
def mi_perfil_actualizar(request):
    """
    Permite a cualquier usuario autenticado (Admin, Médico, Enfermería, Recepción o Paciente)
    actualizar sus propios datos de contacto, domicilio, foto, contacto de emergencia y contraseña,
    sin alterar su rol, sede ni documento de filiación.
    """
    persona = Persona.objects.select_related('user', 'contacto_emergencia').filter(user=request.user).first()
    if persona is None:
        messages.error(request, "Tu cuenta no tiene una ficha personal asociada para editar.")
        return redirect('ajustes_hub')

    tel_1 = (request.POST.get('telefono_principal') or '').strip()[:30]
    tel_2 = (request.POST.get('telefono_secundario') or '').strip()[:30]
    depto = (request.POST.get('departamento_residencia') or '').strip()[:50]
    direccion = (request.POST.get('direccion_residencia') or '').strip()

    ce_nombres = (request.POST.get('ce_nombres') or '').strip()[:100]
    ce_parentesco = (request.POST.get('ce_parentesco') or '').strip()[:50]
    ce_telefono = (request.POST.get('ce_telefono') or '').strip()[:30]

    pwd_actual = request.POST.get('password_actual') or ''
    pwd_nueva = request.POST.get('password_nueva') or ''
    pwd_confirmar = request.POST.get('password_confirmar') or ''

    foto = request.FILES.get('foto_perfil')
    if foto:
        if foto.size > 5 * 1024 * 1024:
            messages.error(request, "La foto de perfil no debe superar los 5 MB.")
            return redirect('mi_perfil')
        if not (foto.content_type or '').startswith('image/'):
            messages.error(request, "El archivo seleccionado no es una imagen válida.")
            return redirect('mi_perfil')

    if pwd_nueva or pwd_confirmar or pwd_actual:
        if not pwd_actual or not request.user.check_password(pwd_actual):
            messages.error(request, "La contraseña actual es incorrecta.")
            return redirect('mi_perfil')
        if len(pwd_nueva) < 8:
            messages.error(request, "La nueva contraseña debe tener al menos 8 caracteres.")
            return redirect('mi_perfil')
        if pwd_nueva != pwd_confirmar:
            messages.error(request, "La confirmación de la nueva contraseña no coincide.")
            return redirect('mi_perfil')

    with transaction.atomic():
        persona.telefono_principal = tel_1 or None
        persona.telefono_secundario = tel_2 or None
        persona.departamento_residencia = depto or None
        persona.direccion_residencia = direccion or None
        if foto:
            persona.foto_perfil = foto
        persona.save()

        if ce_nombres:
            ce_obj = getattr(persona, 'contacto_emergencia', None)
            if ce_obj:
                ce_obj.nombres = ce_nombres
                ce_obj.parentesco = ce_parentesco or None
                ce_obj.telefono = ce_telefono or None
                ce_obj.save()
            else:
                ContactoEmergencia.objects.create(
                    persona=persona,
                    nombres=ce_nombres,
                    parentesco=ce_parentesco or None,
                    telefono=ce_telefono or None,
                )

        cambio_pwd = False
        if pwd_nueva:
            request.user.set_password(pwd_nueva)
            request.user.save(update_fields=['password'])
            update_session_auth_hash(request, request.user)
            cambio_pwd = True

    registrar_log_auditoria(
        request,
        accion=LogAuditoria.Acciones.MODIFICACION,
        modulo='Usuarios - Mi Perfil',
        descripcion=f"Actualizó sus propios datos de perfil{' y contraseña' if cambio_pwd else ''}",
        metadatos={'persona_id': persona.id, 'cambio_password': cambio_pwd},
    )
    messages.success(request, "Tus datos personales se actualizaron correctamente.")
    return redirect('mi_perfil')


@login_required
def cambiar_sede(request, sede_id):
    """
    Cambia el contexto de trabajo del usuario estableciendo la sede médica activa en la sesión.

    Parámetros:
        request (HttpRequest): Petición HTTP con sesión de usuario.
        sede_id (int): Identificador primario del Centro Médico a seleccionar.

    Retorna:
        HttpResponse: Redirección segura a la página previa o al dashboard.
    """
    from apps.clinica.models import CentroMedico
    from apps.clinica.helpers import es_superadmin_global

    if not es_superadmin_global(request.user):
        messages.error(request, "No tienes permisos para cambiar de establecimiento. Tu cuenta está vinculada a tu sede asignada.")
        return redirect('dashboard')

    if CentroMedico.objects.filter(id=sede_id, activo=True, eliminado=False).exists():
        request.session['active_sede_id'] = sede_id
        # Limpiar contexto de paciente seleccionado en Agenda Médica para evitar mezclar datos entre sedes
        request.session.pop('agenda_paciente_id', None)
        messages.success(request, "Se ha cambiado de centro médico correctamente.")
    else:
        messages.error(request, "El centro médico seleccionado no está disponible.")

    explicit_next = request.GET.get('next')
    raw_next = explicit_next or request.META.get('HTTP_REFERER')
    if raw_next and url_has_allowed_host_and_scheme(
        url=raw_next,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = raw_next
        if not explicit_next and 'paciente_id=' in next_url:
            from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
            parts = urlsplit(next_url)
            filtered_qs = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != 'paciente_id']
            next_url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(filtered_qs), parts.fragment))
    else:
        next_url = 'dashboard'
    return redirect(next_url)


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def gestion_usuarios(request):
    """
    Lista y filtra la nómina separando claramente Personal de Salud (Médicos, Enfermería,
    Recepción) de Administradores, respetando el alcance Superadmin vs Admin de Sede.
    """
    from apps.clinica.helpers import es_superadmin_global
    clinica_actual = obtener_sede_activa(request)
    es_superadmin = es_superadmin_global(request.user)

    filtro = request.GET.get('sede', 'activa') if es_superadmin else 'activa'
    estado = request.GET.get('estado', '')
    categoria = (request.GET.get('categoria') or 'salud').strip().lower()
    if categoria not in ('salud', 'admins'):
        categoria = 'salud'

    queryset = Persona.objects.select_related('user', 'centro_medico').exclude(user__role=CustomUser.Roles.PACIENTE)
    if not es_superadmin and clinica_actual:
        queryset = queryset.filter(centro_medico=clinica_actual)

    # Filtrar según estado (papelera vs operativo)
    if estado == 'papelera' and (request.user.is_superuser or request.user.role == CustomUser.Roles.ADMIN):
        base_filtrada = queryset.filter(user__eliminado=True)
    else:
        base_filtrada = queryset.filter(user__eliminado=False)

    # Filtro de sede (solo Superadmin puede cambiar a sin_asignar/todas)
    def _filtrar_por_sede(qs_in):
        if filtro == 'activa' and clinica_actual:
            return qs_in.filter(centro_medico=clinica_actual)
        if es_superadmin and filtro == 'sin_asignar':
            return qs_in.filter(centro_medico__isnull=True)
        if es_superadmin and filtro.isdigit():
            return qs_in.filter(centro_medico_id=int(filtro))
        if not es_superadmin and clinica_actual:
            return qs_in.filter(centro_medico=clinica_actual)
        return qs_in.all()

    base_sede = _filtrar_por_sede(base_filtrada)

    q_admins = Q(user__role=CustomUser.Roles.ADMIN) | Q(user__is_superuser=True)
    q_salud = ~q_admins

    if estado == 'papelera':
        personas = base_sede
    elif categoria == 'admins':
        personas = base_sede.filter(q_admins)
    else:
        personas = base_sede.filter(q_salud)

    base_activos_sede = _filtrar_por_sede(queryset.filter(user__eliminado=False))
    total_salud = base_activos_sede.filter(q_salud).count()
    total_admins = base_activos_sede.filter(q_admins).count()

    base_cat_activos = queryset.filter(user__eliminado=False).filter(q_admins if categoria == 'admins' else q_salud)
    conteos = base_cat_activos.aggregate(
        total_activa=Count('id', filter=Q(centro_medico=clinica_actual)) if clinica_actual else Count('id', filter=Q(pk__isnull=True)),
        total_sin_asignar=Count('id', filter=Q(centro_medico__isnull=True)),
        total_todas=Count('id'),
    )
    total_activa = conteos['total_activa']
    total_sin_asignar = conteos['total_sin_asignar']
    total_todas = conteos['total_todas']
    # Papelera estrictamente aislada al filtro/sede actual (nunca mezclar datos de otra sede)
    total_eliminados = _filtrar_por_sede(queryset.filter(user__eliminado=True)).count()

    return render(request, 'usuarios/gestion.html', {
        'personas': personas,
        'filtro_actual': filtro,
        'estado_actual': estado,
        'categoria_actual': categoria,
        'es_superadmin': es_superadmin,
        'clinica_actual': clinica_actual,
        'total_salud': total_salud,
        'total_admins': total_admins,
        'total_activa': total_activa,
        'total_sin_asignar': total_sin_asignar,
        'total_todas': total_todas,
        'total_eliminados': total_eliminados,
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA)
def gestion_pacientes(request):
    """
    Lista y gestiona la nómina completa de pacientes registrados en el sistema,
    aislando estrictamente activos y papelera por establecimiento.
    """
    from apps.clinica.helpers import es_superadmin_global
    clinica_actual = obtener_sede_activa(request)
    es_superadmin = es_superadmin_global(request.user)
    filtro = request.GET.get('sede', 'activa') if es_superadmin else 'activa'
    estado = request.GET.get('estado', '')

    queryset = Persona.objects.select_related('user', 'centro_medico').filter(user__role=CustomUser.Roles.PACIENTE)
    if not es_superadmin and clinica_actual:
        queryset = queryset.filter(centro_medico=clinica_actual)

    # Filtrar según estado (papelera vs operativo)
    if estado == 'papelera' and (request.user.is_superuser or request.user.role == CustomUser.Roles.ADMIN):
        base_filtrada = queryset.filter(user__eliminado=True)
    else:
        base_filtrada = queryset.filter(user__eliminado=False)

    def _filtrar_pac_sede(qs_in):
        if filtro == 'activa' and clinica_actual:
            return qs_in.filter(centro_medico=clinica_actual)
        if es_superadmin and filtro == 'sin_asignar':
            return qs_in.filter(centro_medico__isnull=True)
        if es_superadmin and filtro.isdigit():
            return qs_in.filter(centro_medico_id=int(filtro))
        if not es_superadmin and clinica_actual:
            return qs_in.filter(centro_medico=clinica_actual)
        return qs_in.all()

    pacientes = _filtrar_pac_sede(base_filtrada)

    conteos = queryset.aggregate(
        total_activa=Count('id', filter=Q(centro_medico=clinica_actual, user__eliminado=False)) if clinica_actual else Count('id', filter=Q(pk__isnull=True)),
        total_sin_asignar=Count('id', filter=Q(centro_medico__isnull=True, user__eliminado=False)),
        total_todas=Count('id', filter=Q(user__eliminado=False)),
    )
    total_activa = conteos['total_activa']
    total_sin_asignar = conteos['total_sin_asignar']
    total_todas = conteos['total_todas']
    total_eliminados = _filtrar_pac_sede(queryset.filter(user__eliminado=True)).count()

    return render(request, 'usuarios/pacientes.html', {
        'pacientes': pacientes,
        'filtro_actual': filtro,
        'estado_actual': estado,
        'es_superadmin': es_superadmin,
        'clinica_actual': clinica_actual,
        'total_activa': total_activa,
        'total_sin_asignar': total_sin_asignar,
        'total_todas': total_todas,
        'total_eliminados': total_eliminados,
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA)
def registrar_paciente(request):
    """
    Formulario completo para registrar un nuevo paciente o editar uno existente.
    Exclusivo para Administrador y Recepcionista.
    """
    edit_mode = False
    persona_obj = None
    user_obj = None

    edit_id = request.POST.get('edit_id') or request.GET.get('edit')
    if edit_id:
        persona_obj = get_object_or_404(
            Persona.objects.select_related('user'),
            pk=edit_id,
            user__role=CustomUser.Roles.PACIENTE,
            user__eliminado=False,
        )
        user_obj = persona_obj.user
        edit_mode = True

    return _procesar_formulario_paciente(
        request,
        persona_obj=persona_obj,
        user_obj=user_obj,
        edit_mode=edit_mode,
        es_mi_perfil=False,
    )


def _procesar_formulario_paciente(request, persona_obj=None, user_obj=None, edit_mode=False, es_mi_perfil=False):
    """Lógica compartida para registrar/editar pacientes y autoedición de perfil de paciente."""
    from .forms import PacienteClinicaForm
    first_error_step = 1

    if request.method == 'POST':
        post_data = request.POST
        if es_mi_perfil and persona_obj:
            post_data = request.POST.copy()
            post_data['centro_medico'] = str(persona_obj.centro_medico_id or '')

        form = PacienteClinicaForm(post_data, request.FILES, instance=persona_obj)
        if form.is_valid():
            try:
                from .services import PacienteRegistroError, registrar_o_actualizar_paciente

                resultado = registrar_o_actualizar_paciente(
                    form.cleaned_data,
                    persona_obj=persona_obj,
                    foto_perfil=form.cleaned_data.get('foto_perfil') if 'foto_perfil' in request.FILES else None,
                    sede_activa=getattr(persona_obj, 'centro_medico', None) if es_mi_perfil else obtener_sede_activa(request),
                    request=request,
                    modulo_auditoria='Usuarios - Mi Perfil (Paciente)' if es_mi_perfil else 'Usuarios - Registro de Pacientes',
                    manage_emergencia=True,
                )
                user_obj = resultado['user']
                persona = resultado['persona']
                email_cambio = resultado['email_cambio']
                estaba_verificado = resultado['estaba_verificado']
                correo_enviado = resultado['correo_enviado']
                debe_enviar_verificacion = resultado['debe_enviar_verificacion']

                if es_mi_perfil and form.cleaned_data.get('password'):
                    update_session_auth_hash(request, user_obj)

                if edit_mode and email_cambio:
                    if debe_enviar_verificacion and correo_enviado:
                        prefijo = "Por seguridad, se retiró la verificación anterior y se envió" if estaba_verificado else "Se envió"
                        messages.success(
                            request,
                            f"{'Tu perfil fue actualizado' if es_mi_perfil else f'Paciente {persona.get_nombre_completo()} modificado'} con éxito. {prefijo} un nuevo enlace de confirmación a {user_obj.email}."
                        )
                    elif debe_enviar_verificacion:
                        prefijo = "Por seguridad, se retiró la verificación anterior y el" if estaba_verificado else "El"
                        messages.success(
                            request,
                            f"{'Tu perfil fue actualizado' if es_mi_perfil else f'Paciente {persona.get_nombre_completo()} modificado'} con éxito. {prefijo} nuevo correo quedó pendiente de verificación (no se pudo enviar el enlace en este momento)."
                        )
                    else:
                        messages.success(
                            request,
                            f"{'Tu perfil fue actualizado' if es_mi_perfil else f'Paciente {persona.get_nombre_completo()} modificado'} con éxito. El correo quedó marcado como no verificado."
                        )
                else:
                    msg_ok = "Tu perfil fue actualizado correctamente." if es_mi_perfil else f"Paciente '{persona.get_nombre_completo()}' {'modificado' if edit_mode else 'registrado'} con éxito."
                    messages.success(request, msg_ok)

                if es_mi_perfil:
                    return redirect('mi_perfil')

                next_url = request.GET.get('next') or request.POST.get('next')
                if next_url == 'agenda':
                    return redirect(f"{reverse('agenda_hub')}?paciente_id={user_obj.id}")

                return redirect('gestion_pacientes')
            except PacienteRegistroError as e:
                messages.error(request, e.mensaje)
            except Exception as e:
                messages.error(request, f"Error al procesar el registro del paciente: {str(e)}")
        else:
            step1_fields = {'nombres', 'apellido_paterno', 'apellido_materno', 'tipo_documento', 'numero_documento', 'expedido_pais', 'complemento_doc', 'fecha_nacimiento', 'genero', 'foto_perfil'}
            step2_fields = {'centro_medico', 'telefono_principal', 'telefono_secundario', 'departamento_residencia', 'direccion_residencia', 'latitud_residencia', 'longitud_residencia'}
            step3_fields = {'email', 'password', 'confirm_password'}
            step4_fields = {'emergencia_nombres', 'emergencia_apellido_paterno', 'emergencia_apellido_materno', 'emergencia_parentesco', 'emergencia_telefono'}
            first_field = next((campo for campo in form.errors if campo != '__all__'), None)
            if first_field in step1_fields:
                first_error_step = 1
            elif first_field in step2_fields:
                first_error_step = 2
            elif first_field in step3_fields:
                first_error_step = 3
            elif first_field in step4_fields:
                first_error_step = 4
            messages.error(request, 'Por favor revise los errores señalados en el formulario.')
    else:
        sede_activa = obtener_sede_activa(request)
        initial_data = {}
        if edit_mode and user_obj:
            initial_data['email'] = user_obj.email
            if persona_obj:
                if persona_obj.fecha_nacimiento:
                    initial_data['fecha_nacimiento'] = persona_obj.fecha_nacimiento.strftime('%Y-%m-%d')
                if persona_obj.centro_medico_id:
                    initial_data['centro_medico'] = persona_obj.centro_medico_id
                elif sede_activa:
                    initial_data['centro_medico'] = sede_activa.id
            if hasattr(persona_obj, 'contacto_emergencia') and persona_obj.contacto_emergencia:
                c = persona_obj.contacto_emergencia
                initial_data['emergencia_nombres'] = c.nombres
                initial_data['emergencia_apellido_paterno'] = c.apellido_paterno
                initial_data['emergencia_apellido_materno'] = c.apellido_materno
                initial_data['emergencia_parentesco'] = c.parentesco
                initial_data['emergencia_telefono'] = c.telefono
        else:
            if sede_activa:
                initial_data['centro_medico'] = sede_activa.id

        form = PacienteClinicaForm(instance=persona_obj, initial=initial_data)

    sede_activa = obtener_sede_activa(request)
    next_param = request.GET.get('next') or request.POST.get('next') or ''
    return render(request, 'usuarios/registrar_paciente.html', {
        'form': form,
        'edit_mode': edit_mode,
        'es_mi_perfil': es_mi_perfil,
        'persona_obj': persona_obj,
        'clinica_activa': getattr(persona_obj, 'centro_medico', None) or sede_activa,
        'next_param': next_param,
        'first_error_step': first_error_step if request.method == 'POST' and not form.is_valid() else 1,
    })



@login_required
def mi_perfil_editar(request):
    """
    Permite a cualquier usuario autenticado editar su propio perfil reutilizando
    su formulario oficial: `registrar_paciente` si es Paciente, o `registrar_personal`
    si pertenece al equipo clínico/administrativo.
    """
    persona = Persona.objects.select_related('user').filter(user=request.user).first()
    if persona is None:
        messages.info(request, "Tu cuenta no tiene una ficha personal asociada todavía.")
        return redirect('mi_perfil')
    if request.user.role == CustomUser.Roles.PACIENTE:
        return _procesar_formulario_paciente(
            request,
            persona_obj=persona,
            user_obj=request.user,
            edit_mode=True,
            es_mi_perfil=True,
        )
    return _procesar_formulario_personal(
        request,
        persona_obj=persona,
        user_obj=request.user,
        edit_mode=True,
        es_mi_perfil=True,
    )


def _procesar_formulario_personal(request, persona_obj=None, user_obj=None, edit_mode=False, es_mi_perfil=False):
    """Lógica compartida para registrar/editar personal y editar el propio perfil."""
    first_error_step = 1
    if request.method == 'POST':
        post_data = request.POST
        if es_mi_perfil and user_obj and persona_obj:
            post_data = request.POST.copy()
            post_data['role'] = user_obj.role
            post_data['centro_medico'] = str(persona_obj.centro_medico_id or '')

        form = PersonalClinicaForm(post_data, request.FILES, instance=persona_obj)
        if es_mi_perfil:
            form.fields['role'].choices = list(CustomUser.Roles.choices)

        if form.is_valid():
            try:
                email_cambio = False
                estaba_verificado = False
                with transaction.atomic():
                    email = (form.cleaned_data['email'] or '').strip().lower()
                    password = form.cleaned_data.get('password')
                    role = user_obj.role if (es_mi_perfil and user_obj) else form.cleaned_data['role']
                    if edit_mode:
                        email_anterior = (user_obj.email or '').lower().strip()
                        estaba_verificado = bool(user_obj.email_verificado)
                        email_cambio = (email != email_anterior)
                        user_obj.email = email
                        if email_cambio:
                            user_obj.email_verificado = False
                            user_obj.fecha_verificacion_email = None
                        user_obj.role = role
                        if password:
                            user_obj.set_password(password)
                        user_obj.save()
                        if es_mi_perfil and password:
                            update_session_auth_hash(request, user_obj)
                    else:
                        user_obj = CustomUser.objects.create_user(
                            email=email,
                            password=password,
                            role=role,
                            is_active=True
                        )

                    persona = form.save(commit=False)
                    persona.user = user_obj
                    if es_mi_perfil and persona_obj:
                        persona.centro_medico_id = persona_obj.centro_medico_id

                    if form.cleaned_data.get('firma_digital'):
                        persona.fecha_aceptacion_confidencialidad = timezone.now()

                    persona.save()

                    emerg_nombres = form.cleaned_data.get('emergencia_nombres')
                    if emerg_nombres:
                        ContactoEmergencia.objects.update_or_create(
                            persona=persona,
                            defaults={
                                'nombres': emerg_nombres,
                                'apellido_paterno': form.cleaned_data.get('emergencia_apellido_paterno', ''),
                                'apellido_materno': form.cleaned_data.get('emergencia_apellido_materno', ''),
                                'parentesco': form.cleaned_data.get('emergencia_parentesco', ''),
                                'telefono': form.cleaned_data.get('emergencia_telefono', '')
                            }
                        )
                    elif edit_mode and hasattr(persona, 'contacto_emergencia'):
                        persona.contacto_emergencia.delete()

                    if es_mi_perfil:
                        msg_log = "Tu perfil fue actualizado correctamente."
                    else:
                        msg_log = f"Personal '{persona.get_nombre_completo()}' ({user_obj.get_role_display()}) {'modificado' if edit_mode else 'registrado'} con éxito."
                    if edit_mode and email_cambio and estaba_verificado:
                        msg_log += " Por seguridad, se retiró la verificación del correo modificado y deberá verificarse nuevamente."
                    messages.success(request, msg_log)
                    return redirect('mi_perfil' if es_mi_perfil else 'gestion_usuarios')
            except Exception as e:
                messages.error(request, f"Error al procesar el registro del personal: {str(e)}")
        else:
            errores_detalle = []
            step1_fields = {'nombres', 'apellido_paterno', 'apellido_materno', 'tipo_documento', 'numero_documento', 'expedido_pais', 'complemento_doc', 'fecha_nacimiento', 'genero', 'foto_perfil'}
            step2_fields = {'telefono_principal', 'telefono_secundario', 'departamento_residencia', 'direccion_residencia', 'latitud_residencia', 'longitud_residencia'}
            step3_fields = {'centro_medico', 'role', 'email', 'password', 'confirm_password'}
            step4_fields = {'emergencia_nombres', 'emergencia_apellido_paterno', 'emergencia_apellido_materno', 'emergencia_parentesco', 'emergencia_telefono', 'firma_digital'}

            first_field = None
            for campo, lista_err in form.errors.items():
                if not first_field and campo != '__all__':
                    first_field = campo
                if campo == '__all__':
                    etiqueta = "General"
                elif campo in form.fields and form.fields[campo].label:
                    etiqueta = form.fields[campo].label
                else:
                    etiqueta = campo.replace('_', ' ').capitalize()
                for err in lista_err:
                    errores_detalle.append(f"• <b>{etiqueta}:</b> {err}")

            if first_field:
                if first_field in step1_fields:
                    first_error_step = 1
                elif first_field in step2_fields:
                    first_error_step = 2
                elif first_field in step3_fields:
                    first_error_step = 3
                elif first_field in step4_fields:
                    first_error_step = 4

            if errores_detalle:
                msg_error = "No se pudo guardar debido a los siguientes campos:<br><br>" + "<br>".join(errores_detalle)
            else:
                msg_error = "Por favor revise los errores del formulario."
            messages.error(request, msg_error)
    else:
        initial_data = {}
        if edit_mode and user_obj:
            initial_data = {
                'email': user_obj.email,
                'role': user_obj.role,
                'is_active': user_obj.is_active,
            }
            if hasattr(persona_obj, 'contacto_emergencia'):
                ce = persona_obj.contacto_emergencia
                initial_data.update({
                    'emergencia_nombres': ce.nombres,
                    'emergencia_apellido_paterno': ce.apellido_paterno,
                    'emergencia_apellido_materno': ce.apellido_materno,
                    'emergencia_parentesco': ce.parentesco,
                    'emergencia_telefono': ce.telefono,
                })
        else:
            clinica_actual = obtener_sede_activa(request)
            if clinica_actual:
                initial_data['centro_medico'] = clinica_actual.id

        form = PersonalClinicaForm(instance=persona_obj, initial=initial_data)
        if es_mi_perfil:
            form.fields['role'].choices = list(CustomUser.Roles.choices)

    return render(request, 'usuarios/registrar_personal.html', {
        'form': form,
        'edit_mode': edit_mode,
        'es_mi_perfil': es_mi_perfil,
        'persona_obj': persona_obj,
        'first_error_step': first_error_step if request.method == 'POST' and not form.is_valid() else 1
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def registrar_personal(request):
    """
    Registra una nueva cuenta de personal clínico o edita la información de un perfil existente.
    """
    edit_mode = False
    persona_obj = None
    user_obj = None

    edit_id = request.POST.get('edit_id') or request.GET.get('edit')
    if edit_id:
        persona_obj = get_object_or_404(
            Persona.objects.select_related('user'),
            pk=edit_id,
            user__eliminado=False,
        )
        user_obj = persona_obj.user
        edit_mode = True

    return _procesar_formulario_personal(
        request,
        persona_obj=persona_obj,
        user_obj=user_obj,
        edit_mode=edit_mode,
        es_mi_perfil=False,
    )


@login_required
def detalle_usuario(request, pk):
    """
    Visualiza la ficha de información detallada de un usuario junto con su historial de auditoría.

    Parámetros:
        request (HttpRequest): Petición del usuario.
        pk (int): Identificador primario de la Persona.

    Retorna:
        HttpResponse: Render del template 'usuarios/detalle.html' con los últimos 10 logs del usuario.
    """
    persona = get_object_or_404(
        Persona.objects.select_related('user', 'centro_medico', 'contacto_emergencia'),
        pk=pk
    )

    # Permitir acceso al Administrador, Superusuario o al propio usuario dueño del perfil
    if not (request.user.is_superuser or request.user.role == CustomUser.Roles.ADMIN or (hasattr(request.user, 'persona') and request.user.persona.pk == pk)):
        messages.error(request, 'No tiene permisos para ver este perfil.')
        return redirect('dashboard')

    logs_auditoria = LogAuditoria.objects.filter(usuario=persona.user).order_by('-fecha_registro')[:10]
    es_mi_perfil = (persona.user_id == request.user.id)
    es_admin = bool(request.user.is_superuser or request.user.role == CustomUser.Roles.ADMIN)
    es_recep = (request.user.role == CustomUser.Roles.RECEPCIONISTA)
    puede_editar_ficha = es_admin or (es_recep and persona.user.role == CustomUser.Roles.PACIENTE)

    return render(request, 'usuarios/detalle.html', {
        'persona': persona,
        'logs_auditoria': logs_auditoria,
        'es_mi_perfil': es_mi_perfil,
        'puede_editar_ficha': puede_editar_ficha,
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def roles_permisos(request):
    """
    Despliega la matriz de administración de roles, asignación de sedes y control de acceso.

    Permite al administrador reasignar rápida y visualmente el rol del usuario (ADMIN, MEDICO, RECEPCION),
    así como asociarlo a una sede médica específica.

    Parámetros:
        request (HttpRequest): Petición HTTP con filtros opcionales por sede.

    Retorna:
        HttpResponse: Render del template 'usuarios/roles.html'.
    """
    from apps.clinica.models import CentroMedico
    clinica_actual = obtener_sede_activa(request)
    filtro = request.GET.get('sede', 'activa')

    queryset = CustomUser.objects.filter(eliminado=False).select_related('persona__centro_medico').order_by('-date_joined')

    if filtro == 'activa' and clinica_actual:
        usuarios = queryset.filter(persona__centro_medico=clinica_actual)
    elif filtro == 'sin_asignar':
        usuarios = queryset.filter(persona__centro_medico__isnull=True)
    elif filtro.isdigit():
        usuarios = queryset.filter(persona__centro_medico_id=int(filtro))
    else:
        usuarios = queryset.all()

    conteos = queryset.aggregate(
        total_activa=Count('id', filter=Q(persona__centro_medico=clinica_actual)) if clinica_actual else Count('id', filter=Q(pk__isnull=True)),
        total_sin_asignar=Count('id', filter=Q(persona__centro_medico__isnull=True)),
        total_todas=Count('id')
    )
    total_activa = conteos['total_activa']
    total_sin_asignar = conteos['total_sin_asignar']
    total_todas = conteos['total_todas']

    roles_choices = CustomUser.Roles.choices
    sedes = CentroMedico.objects.filter(activo=True, eliminado=False)

    return render(request, 'usuarios/roles.html', {
        'usuarios': usuarios,
        'roles_choices': roles_choices,
        'sedes': sedes,
        'filtro_actual': filtro,
        'clinica_actual': clinica_actual,
        'total_activa': total_activa,
        'total_sin_asignar': total_sin_asignar,
        'total_todas': total_todas,
    })


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def cambiar_rol_usuario(request, pk):
    """
    Actualiza el rol del sistema y la sede médica asignada a la cuenta de un usuario.

    Parámetros:
        request (HttpRequest): Petición POST con los campos `role` y `centro_medico`.
        pk (int): Identificador primario del CustomUser.

    Retorna:
        HttpResponse: Redirección a la matriz de roles y permisos (`roles_permisos`).
    """
    from apps.clinica.models import CentroMedico
    if request.method == 'POST':
        usr = get_object_or_404(CustomUser, pk=pk)
        nuevo_rol = request.POST.get('role')
        centro_medico_id = request.POST.get('centro_medico')

        if nuevo_rol in dict(CustomUser.Roles.choices):
            usr.role = nuevo_rol
            usr.save()

            if hasattr(usr, 'persona') and usr.persona:
                if centro_medico_id:
                    usr.persona.centro_medico = CentroMedico.objects.filter(pk=centro_medico_id).first()
                else:
                    usr.persona.centro_medico = None
                usr.persona.save()

            messages.success(request, f"Perfil de seguridad para '{usr.email}' actualizado a '{usr.get_role_display()}'.")
        else:
            messages.error(request, 'El rol seleccionado no es válido.')
    return redirect('roles_permisos')


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def reset_password_usuario(request, pk):
    """
    Restablece la contraseña de acceso para una cuenta de usuario sin requerir la anterior.

    Parámetros:
        request (HttpRequest): Petición POST con el campo `new_password`.
        pk (int): Identificador primario del CustomUser.

    Retorna:
        HttpResponse: Redirección a la matriz de roles y permisos (`roles_permisos`).
    """
    if request.method == 'POST':
        usr = get_object_or_404(CustomUser, pk=pk)
        nueva_pass = request.POST.get('new_password', '').strip()
        if nueva_pass and len(nueva_pass) >= 6:
            usr.set_password(nueva_pass)
            usr.save()
            messages.success(request, f"Se restableció con éxito la contraseña para la cuenta '{usr.email}'.")
        else:
            messages.error(request, 'La contraseña debe tener al menos 6 caracteres.')
    return redirect('roles_permisos')


@login_required
@require_POST
@requiere_roles(CustomUser.Roles.ADMIN, CustomUser.Roles.RECEPCIONISTA)
def toggle_usuario_activo(request, pk):
    """
    Gestiona el estado de una cuenta de usuario: Pausar, Reactivar o Eliminar (exclusivo para pacientes).
    Permitido para Administradores y Recepcionistas (sobre cuentas de pacientes).
    Exclusivo vía peticiones HTTP POST para salvaguardar la integridad y evitar ataques CSRF / prefetch.
    """
    user = request.user
    usr = get_object_or_404(CustomUser, pk=pk)

    # Las recepcionistas solo tienen permitido gestionar pacientes
    if user.role == CustomUser.Roles.RECEPCIONISTA and usr.role != CustomUser.Roles.PACIENTE:
        messages.error(request, 'Solo el administrador puede pausar o reactivar cuentas de personal médico o administrativo.')
        return redirect(request.META.get('HTTP_REFERER', 'gestion_pacientes'))

    if usr == request.user and usr.is_active:
        messages.error(request, 'No puedes pausar tu propia cuenta activa.')
        return redirect(request.META.get('HTTP_REFERER', 'gestion_pacientes'))

    nombre_paciente = usr.persona.get_nombre_completo() if hasattr(usr, 'persona') and usr.persona else usr.email

    accion = request.POST.get('accion')
    if not accion:
        accion = 'pausar' if usr.is_active else 'activar'

    raw_referer = request.META.get('HTTP_REFERER')
    if raw_referer and url_has_allowed_host_and_scheme(
        url=raw_referer,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        referer = raw_referer
    else:
        referer = 'gestion_pacientes'

    if accion == 'eliminar':
        # 1. Validación de 2 pasos: primero debe estar pausado / desactivado
        if usr.is_active:
            messages.warning(request, f"No se puede mover a papelera una cuenta activa. Primero debe pausar la cuenta del usuario.")
            return redirect(referer)

        # 2. Validación de citas activas pendientes (no históricas)
        from apps.clinica.models import CitaMedica
        hoy = timezone.localdate()
        citas_pendientes = CitaMedica.objects.filter(
            Q(paciente=usr) | Q(medico=usr),
            estado__in=[CitaMedica.Estados.PROGRAMADA, CitaMedica.Estados.EN_ESPERA_TRIAJE, CitaMedica.Estados.EN_ESPERA],
            fecha__gte=hoy
        ).exists()
        if citas_pendientes:
            messages.error(
                request,
                f"No es posible mover a papelera a '{nombre_paciente}' debido a que cuenta con citas médicas activas pendientes o en sala de espera. Atiéndalas, cancólelas o reasígnelas antes de proceder."
            )
            return redirect(referer)

        # 3. Borrado Lógico en base de datos
        usr.eliminado = True
        usr.fecha_eliminacion = timezone.now()
        usr.is_active = False
        usr.save(update_fields=['eliminado', 'fecha_eliminacion', 'is_active'])

        modulo_str = 'Usuarios - Gestión de Pacientes' if usr.role == CustomUser.Roles.PACIENTE else 'Usuarios - Gestión de Personal'
        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.ELIMINACION,
            modulo=modulo_str,
            descripcion=f"Movió a la papelera (borrado lógico) la cuenta de '{nombre_paciente}' ({usr.get_role_display()})",
            metadatos={'usuario_id': pk, 'email': usr.email, 'eliminado': True}
        )
        messages.success(request, f"La cuenta de '{nombre_paciente}' ha sido enviada a la papelera.")

    elif accion == 'restaurar':
        # Exclusivo para rol ADMIN
        if not (user.is_superuser or user.role == CustomUser.Roles.ADMIN):
            messages.error(request, 'Solo un Administrador puede restaurar cuentas desde la papelera.')
            return redirect(referer)

        usr.eliminado = False
        usr.fecha_eliminacion = None
        usr.is_active = False  # Se restaura pausado por precaución
        usr.save(update_fields=['eliminado', 'fecha_eliminacion', 'is_active'])

        modulo_str = 'Usuarios - Gestión de Pacientes' if usr.role == CustomUser.Roles.PACIENTE else 'Usuarios - Gestión de Personal'
        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.ACTIVACION,
            modulo=modulo_str,
            descripcion=f"Restauró desde la papelera la cuenta de '{nombre_paciente}' ({usr.get_role_display()}) en estado pausado",
            metadatos={'usuario_id': pk, 'email': usr.email, 'eliminado': False}
        )
        messages.success(request, f"La cuenta de '{nombre_paciente}' ha sido restaurada con éxito en estado Pausado.")

    elif accion == 'activar':
        if usr.eliminado:
            messages.error(request, 'No se puede activar directamente una cuenta que está en la papelera. Restáurela primero.')
            return redirect(referer)

        usr.is_active = True
        usr.save(update_fields=['is_active'])
        modulo_str = 'Usuarios - Gestión de Pacientes' if usr.role == CustomUser.Roles.PACIENTE else 'Usuarios - Gestión de Personal'
        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.MODIFICACION,
            modulo=modulo_str,
            descripcion=f"Reactivó la cuenta de '{nombre_paciente}'",
            metadatos={'usuario_id': pk, 'estado': 'ACTIVO'}
        )
        messages.success(request, f"La cuenta de '{nombre_paciente}' ha sido reactivada con éxito.")

    elif accion == 'pausar':
        usr.is_active = False
        usr.save(update_fields=['is_active'])
        modulo_str = 'Usuarios - Gestión de Pacientes' if usr.role == CustomUser.Roles.PACIENTE else 'Usuarios - Gestión de Personal'
        registrar_log_auditoria(
            request,
            accion=LogAuditoria.Acciones.MODIFICACION,
            modulo=modulo_str,
            descripcion=f"Pausó el acceso de '{nombre_paciente}'",
            metadatos={'usuario_id': pk, 'estado': 'PAUSADO'}
        )
        messages.success(request, f"El acceso de '{nombre_paciente}' ha sido pausado. No podrá solicitar nuevas citas médicas.")

    return redirect(referer)


@login_required
def ajustes_hub(request):
    """Panel central de Ajustes Personales con tarjetas de acceso rápido."""
    return render(request, 'configuracion/ajustes_hub.html')


@login_required
def configuracion_diseno(request):
    """
    Renderiza la vista de personalización de temas visuales (paleta de colores, modo claro/claro, escala).
    Disponible para todos los usuarios autenticados (ajustes locales de interfaz).
    """
    return render(request, 'configuracion/diseno.html')


@login_required
def configuracion_mantenimiento(request):
    """
    Renderiza el panel de optimización y limpieza de caché local del navegador.
    La purga global de caché del servidor queda restringida únicamente a ADMIN.
    """
    user_obj = request.user
    rol = getattr(user_obj, 'role', '')
    es_admin = bool(user_obj.is_superuser or rol == CustomUser.Roles.ADMIN)

    return render(request, 'configuracion/mantenimiento.html', {
        'es_admin': es_admin,
    })


@login_required
def ajustes_notificaciones(request):
    """
    Bandeja personal de notificaciones del sistema (fichas médicas generadas, recordatorios
    de citas próximas y avisos) con gestión de lectura y preferencias de aviso.
    """
    preferencias = PreferenciaUsuario.obtener_para_usuario(request.user)

    if request.method == 'POST':
        payload = {}
        if request.content_type == 'application/json':
            try:
                payload = json.loads(request.body.decode('utf-8') or '{}')
            except (ValueError, TypeError):
                payload = {}

        accion = payload.get('accion') or request.POST.get('accion') or ''

        if accion == 'marcar_leida':
            notif_id = payload.get('notificacion_id') or request.POST.get('notificacion_id')
            notif = get_object_or_404(NotificacionUsuario, pk=notif_id, user=request.user)
            notif.marcar_leida()
            unread_count = NotificacionUsuario.objects.filter(user=request.user, leida=False).count()
            return JsonResponse({
                'ok': True,
                'mensaje': 'Notificación marcada como leída.',
                'data': {'notificacion_id': notif.id, 'unread_count': unread_count},
            })

        if accion == 'marcar_todas':
            NotificacionUsuario.objects.filter(user=request.user, leida=False).update(
                leida=True,
                fecha_lectura=timezone.now(),
            )
            return JsonResponse({
                'ok': True,
                'mensaje': 'Todas tus notificaciones fueron marcadas como leídas.',
                'data': {'unread_count': 0},
            })

        if accion == 'eliminar_leidas':
            eliminadas, _ = NotificacionUsuario.objects.filter(user=request.user, leida=True).delete()
            unread_count = NotificacionUsuario.objects.filter(user=request.user, leida=False).count()
            return JsonResponse({
                'ok': True,
                'mensaje': f'Se limpiaron {eliminadas} notificaciones ya leídas.',
                'data': {'eliminadas': eliminadas, 'unread_count': unread_count},
            })

        if request.content_type == 'application/json':
            preferencias.notificar_correo_citas = bool(payload.get('notificar_correo_citas', preferencias.notificar_correo_citas))
            preferencias.notificar_campanas = bool(payload.get('notificar_campanas', preferencias.notificar_campanas))
            preferencias.alertas_sonoras = bool(payload.get('alertas_sonoras', preferencias.alertas_sonoras))
            preferencias.resumen_diario = bool(payload.get('resumen_diario', preferencias.resumen_diario))
            preferencias.save()
            return JsonResponse({
                'ok': True,
                'mensaje': 'Preferencias de notificaciones actualizadas correctamente.',
                'data': {
                    'notificar_correo_citas': preferencias.notificar_correo_citas,
                    'notificar_campanas': preferencias.notificar_campanas,
                    'alertas_sonoras': preferencias.alertas_sonoras,
                    'resumen_diario': preferencias.resumen_diario,
                },
            })

        preferencias.notificar_correo_citas = bool(request.POST.get('notificar_correo_citas'))
        preferencias.notificar_campanas = bool(request.POST.get('notificar_campanas'))
        preferencias.alertas_sonoras = bool(request.POST.get('alertas_sonoras'))
        preferencias.resumen_diario = bool(request.POST.get('resumen_diario'))
        preferencias.save()
        messages.success(request, 'Preferencias de notificaciones guardadas.')
        return redirect('ajustes_notificaciones')

    sincronizar_recordatorios_citas(request.user)
    filtro = (request.GET.get('filtro') or 'todas').strip().lower()
    qs = NotificacionUsuario.objects.filter(user=request.user)
    unread_count = qs.filter(leida=False).count()
    total_count = qs.count()

    if filtro == 'no_leidas':
        qs = qs.filter(leida=False)

    notificaciones = list(qs[:40])

    return render(request, 'configuracion/notificaciones.html', {
        'notificaciones': notificaciones,
        'unread_count': unread_count,
        'total_count': total_count,
        'filtro_actual': filtro,
        'preferencias': preferencias,
        'es_paciente': getattr(request.user, 'role', '') == CustomUser.Roles.PACIENTE,
    })


@login_required
def ajustes_acerca(request):
    """
    Renderiza información institucional, estado PWA/conectividad y canales de soporte del sistema.
    Disponible para todos los usuarios autenticados.
    """
    from apps.clinica.models import CentroMedico

    clinica_actual = obtener_sede_activa(request)
    telefonos_sede = list(clinica_actual.telefonos.all()) if clinica_actual else []
    total_sedes_activas = CentroMedico.objects.filter(activo=True, eliminado=False).count()

    return render(request, 'configuracion/acerca.html', {
        'clinica_actual': clinica_actual,
        'telefonos_sede': telefonos_sede,
        'total_sedes_activas': total_sedes_activas,
        'version_sistema': '2.4.0',
    })


@login_required
def ajustes_guias(request):
    """
    Centro de Guía y Tutoriales Interactivos (Onboarding / Product Tour).
    Muestra el checklist real de puesta en marcha (solo ADMIN) y los recorridos
    interactivos disponibles filtrados según el rol del usuario.
    """
    from django.db.models import Q
    from apps.clinica.models import Consultorio, Especialidad, HorarioMedico

    user = request.user
    rol = getattr(user, 'role', '')
    es_admin = (rol == CustomUser.Roles.ADMIN or user.is_superuser)
    sede_actual = obtener_sede_activa(request)
    pref = PreferenciaUsuario.obtener_para_usuario(user)
    completados_map = pref.tours_completados if isinstance(pref.tours_completados, dict) else {}

    checklist_items = []
    checklist_completados = 0
    checklist_total = 0
    checklist_porcentaje = 0

    if es_admin:
        tiene_sede = sede_actual is not None
        tiene_consultorios = bool(
            sede_actual and Consultorio.objects.filter(centro_medico=sede_actual, activo=True, eliminado=False).exists()
        )
        tiene_esp_y_hor = bool(
            sede_actual
            and Especialidad.objects.filter(activo=True, eliminado=False).exists()
            and HorarioMedico.objects.filter(
                activo=True,
                consultorio__centro_medico=sede_actual,
            ).exists()
        )
        qs_personal = CustomUser.objects.filter(
            role__in=[CustomUser.Roles.MEDICO, CustomUser.Roles.ENFERMERIA],
            is_active=True,
            eliminado=False,
        )
        if sede_actual:
            qs_personal = qs_personal.filter(persona__centro_medico=sede_actual)
        tiene_personal = qs_personal.exists()

        checklist_items = [
            {
                'titulo': 'Establecimiento Principal',
                'descripcion': 'Registra nombre, ubicación en mapa, pisos y salas de tu sede.',
                'icono': 'fa-building-circle-check',
                'listo': tiene_sede,
                'url': reverse('clinica_sedes'),
                'tour_id': 'sedes',
            },
            {
                'titulo': 'Consultorios y Salas',
                'descripcion': 'Asigna consultorios y salas de atención en cada piso.',
                'icono': 'fa-door-open',
                'listo': tiene_consultorios,
                'url': reverse('clinica_consultorios'),
                'tour_id': 'consultorios',
            },
            {
                'titulo': 'Personal Clínico',
                'descripcion': 'Da de alta a médicos y personal de enfermería de la sede.',
                'icono': 'fa-user-gear',
                'listo': tiene_personal,
                'url': reverse('gestion_usuarios'),
                'tour_id': 'personal',
            },
            {
                'titulo': 'Especialidades y Horarios',
                'descripcion': 'Crea especialidades y configura los horarios de atención.',
                'icono': 'fa-calendar-days',
                'listo': tiene_esp_y_hor,
                'url': reverse('medico_especialidades'),
                'tour_id': 'plantel',
            },
        ]
        checklist_total = len(checklist_items)
        checklist_completados = sum(1 for item in checklist_items if item['listo'])
        checklist_porcentaje = int(round((checklist_completados / checklist_total) * 100)) if checklist_total else 0

    catalogo_base = [
        {
            'id': 'dashboard',
            'titulo': 'Panel Principal y Menú',
            'categoria': 'Inicio',
            'icono': 'fa-compass',
            'descripcion': 'Conoce la nueva organización del menú lateral, la sede activa y los accesos del topbar.',
            'url': reverse('dashboard'),
            'roles': {'ADMIN', 'RECEPCIONISTA', 'ENFERMERIA', 'MEDICO', 'PACIENTE'},
        },
        {
            'id': 'agenda',
            'titulo': 'Agenda y Emisión de Fichas',
            'categoria': 'Atención Diaria',
            'icono': 'fa-ticket',
            'descripcion': 'Aprende a emitir fichas médicas, filtrar horarios disponibles y consultar el historial.',
            'url': reverse('agenda_hub'),
            'roles': {'ADMIN', 'RECEPCIONISTA', 'PACIENTE'},
        },
        {
            'id': 'sala_espera',
            'titulo': 'Sala de Espera y Pantalla TV',
            'categoria': 'Atención Diaria',
            'icono': 'fa-tv',
            'descripcion': 'Coordina turnos en tiempo real entre Recepción, Enfermería, Consultorios y TV.',
            'url': reverse('sala_espera'),
            'roles': {'ADMIN', 'RECEPCIONISTA', 'ENFERMERIA', 'MEDICO'},
        },
        {
            'id': 'triaje',
            'titulo': 'Enfermería y Triaje Difuso',
            'categoria': 'Atención Diaria',
            'icono': 'fa-heart-pulse',
            'descripcion': 'Registra las 6 constantes vitales con semáforo Mamdani y deriva al médico.',
            'url': reverse('estacion_triaje'),
            'roles': {'ADMIN', 'ENFERMERIA'},
        },
        {
            'id': 'consulta',
            'titulo': 'Consulta Externa y Receta PDF',
            'categoria': 'Atención Diaria',
            'icono': 'fa-notes-medical',
            'descripcion': 'Gestiona la agenda en calendario, atiende fichas, revisa el historial y emite recetas.',
            'url': reverse('consola_consulta'),
            'roles': {'ADMIN', 'MEDICO'},
        },
        {
            'id': 'personal',
            'titulo': 'Personal y Pacientes',
            'categoria': 'Gestión Clínica',
            'icono': 'fa-users',
            'descripcion': 'Administra cuentas de personal de salud, pacientes y roles de acceso.',
            'url': reverse('gestion_usuarios') if es_admin else reverse('gestion_pacientes'),
            'roles': {'ADMIN', 'RECEPCIONISTA'},
        },
        {
            'id': 'plantel',
            'titulo': 'Plantel Médico',
            'categoria': 'Gestión Clínica',
            'icono': 'fa-user-doctor',
            'descripcion': 'Sigue el orden correcto: Especialidades → Horarios de Atención → Turnos Médicos.',
            'url': reverse('medico_especialidades'),
            'roles': {'ADMIN', 'MEDICO'},
        },
        {
            'id': 'sedes',
            'titulo': 'Sedes y Clínicas',
            'categoria': 'Estructura y Sistema',
            'icono': 'fa-building-circle-check',
            'descripcion': 'Registra tu sede principal, ubica el pin en el mapa y diseña los pisos en 2D.',
            'url': reverse('clinica_sedes'),
            'roles': {'ADMIN'},
        },
        {
            'id': 'consultorios',
            'titulo': 'Consultorios y Salas',
            'categoria': 'Estructura y Sistema',
            'icono': 'fa-door-open',
            'descripcion': 'Organiza cada consultorio en su piso, arrastra espacios y define su tipo de uso.',
            'url': reverse('clinica_consultorios'),
            'roles': {'ADMIN'},
        },
        {
            'id': 'configuracion',
            'titulo': 'Configuración del Sistema',
            'categoria': 'Estructura y Sistema',
            'icono': 'fa-sliders',
            'descripcion': 'Personaliza el membrete de reportes PDF, tickets térmicos, bitácora y respaldos.',
            'url': reverse('editar_reporte_config'),
            'roles': {'ADMIN'},
        },
    ]

    guias = []
    for item in catalogo_base:
        if es_admin or rol in item['roles']:
            guias.append({
                **item,
                'completado': bool(completados_map.get(item['id'])),
            })

    tours_vistos = sum(1 for g in guias if g['completado'])

    return render(request, 'configuracion/guias.html', {
        'es_admin': es_admin,
        'sede_actual': sede_actual,
        'mostrar_guias_auto': bool(pref.mostrar_guias_auto),
        'checklist_items': checklist_items,
        'checklist_completados': checklist_completados,
        'checklist_total': checklist_total,
        'checklist_porcentaje': checklist_porcentaje,
        'guias': guias,
        'tours_vistos': tours_vistos,
        'tours_total': len(guias),
    })


@login_required
@require_POST
def api_tour_estado(request):
    """
    Persiste el progreso de recorridos interactivos (Product Tour) por usuario en PreferenciaUsuario.
    Acciones soportadas: 'completar', 'toggle_auto', 'reiniciar'.
    """
    try:
        payload = json.loads(request.body.decode('utf-8')) if request.body else {}
    except Exception:
        payload = request.POST

    accion = str(payload.get('accion') or '').strip().lower()
    pref = PreferenciaUsuario.obtener_para_usuario(request.user)
    tours = dict(pref.tours_completados) if isinstance(pref.tours_completados, dict) else {}

    if accion == 'completar':
        tour_id = str(payload.get('tour_id') or '').strip()[:40]
        if not tour_id:
            return JsonResponse({'ok': False, 'mensaje': 'Falta el identificador de la guía.', 'data': {}}, status=400)
        tours[tour_id] = timezone.now().isoformat()
        pref.tours_completados = tours
        campos = ['tours_completados']
        if 'mostrar_guias_auto' in payload:
            pref.mostrar_guias_auto = bool(payload.get('mostrar_guias_auto'))
            campos.append('mostrar_guias_auto')
        pref.save(update_fields=campos)
        mensaje = 'Guía marcada como vista.'
    elif accion == 'toggle_auto':
        valor = payload.get('mostrar_guias_auto')
        if isinstance(valor, str):
            pref.mostrar_guias_auto = valor.strip().lower() in ('1', 'true', 'yes', 'si', 'on')
        else:
            pref.mostrar_guias_auto = bool(valor)
        pref.save(update_fields=['mostrar_guias_auto'])
        mensaje = (
            'Las guías automáticas se mostrarán en tu primera visita.'
            if pref.mostrar_guias_auto
            else 'Guías automáticas desactivadas. Puedes abrirlas con el botón ? cuando gustes.'
        )
    elif accion == 'reiniciar':
        pref.tours_completados = {}
        pref.mostrar_guias_auto = True
        pref.save(update_fields=['tours_completados', 'mostrar_guias_auto'])
        mensaje = 'Todos los recorridos fueron reiniciados.'
    else:
        return JsonResponse({'ok': False, 'mensaje': 'Acción no válida.', 'data': {}}, status=400)

    return JsonResponse({
        'ok': True,
        'mensaje': mensaje,
        'data': {
            'tours_completados': pref.tours_completados or {},
            'mostrar_guias_auto': bool(pref.mostrar_guias_auto),
        },
    })


def offline_view(request):
    """
    Página fallback presentada por la PWA cuando el dispositivo pierde la conectividad a Internet.

    Parámetros:
        request (HttpRequest): Petición del navegador.

    Retorna:
        HttpResponse: Render del template 'offline.html'.
    """
    return render(request, 'offline.html')


def pwa_manifest(request):
    """
    Genera dinámicamente el manifiesto web (manifest.json) para la aplicación PWA.

    Ajusta automáticamente el nombre de la aplicación según la sede activa
    y el color primario del tema seleccionado en la cookie `cm-theme`.

    Parámetros:
        request (HttpRequest): Petición HTTP del Service Worker o navegador.

    Retorna:
        HttpResponse: JSON estructurado con encabezado `application/json`.
    """
    from urllib.parse import unquote
    theme = request.COOKIES.get('cm-theme', 'teal')
    custom_color = request.COOKIES.get('cm-custom-color', '#2e7d32')

    theme_colors = {
        'teal': '#0f766e', 'blue': '#1d4ed8', 'rose': '#e11d48',
        'purple': '#7c3aed', 'green': '#16a34a', 'orange': '#ea580c',
        'yellow': '#ca8a04', 'slate': '#475569', 'indigo': '#4f46e5',
        'red': '#dc2626', 'cyan': '#0891b2', 'emerald': '#059669',
        'violet': '#6d28d9', 'brown': '#78350f', 'pink': '#db2777'
    }
    
    if theme == 'custom' and custom_color:
        theme_color = unquote(custom_color)
    else:
        theme_color = theme_colors.get(theme, '#0f766e')
    
    mode = request.COOKIES.get('cm-mode', 'light')
    bg_color = '#09090b' if mode == 'dark' else '#f8fafc'
    
    clinica = obtener_sede_activa(request)
    nombre = clinica.nombre if clinica else "Centro Médico"
    short_name = nombre[:18] if len(nombre) > 18 else nombre
    
    manifest_data = {
        "name": nombre,
        "short_name": short_name,
        "description": f"Sistema de Gestión Médica - {nombre}",
        "start_url": "/dashboard/",
        "scope": "/",
        "display": "standalone",
        "background_color": bg_color,
        "theme_color": theme_color,
        "orientation": "any",
        "icons": [
            {"src": "/static/img/icono.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/static/img/icono.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}
        ]
    }
    return HttpResponse(json.dumps(manifest_data, ensure_ascii=False), content_type='application/json')


@never_cache
def pwa_sw(request):
    """
    Servicio de worker (sw.js) para habilitar soporte offline y caché progresivo en PWA.

    Parámetros:
        request (HttpRequest): Petición del navegador al Service Worker.

    Retorna:
        HttpResponse: Código JavaScript con el encabezado `application/javascript`.
    """
    sw_content = """const CACHE_NAME = 'cm-cache-v10';
const OFFLINE_URL = '/offline/';
const urlsToCache = [
  OFFLINE_URL,
  '/static/css/base.css?v=4.4.0',
  '/static/css/themes.css?v=3.2.0',
  '/static/css/material-m3.css?v=1.3.0',
  '/static/js/theme-engine.js?v=1.7.0',
  '/static/vendor/tailwind/tailwind.min.js',
  '/static/vendor/jquery/jquery.min.js',
  '/static/vendor/bootstrap/js/bootstrap.bundle.min.js',
  '/static/vendor/sweetalert2/sweetalert2.min.css',
  '/static/vendor/sweetalert2/sweetalert2.all.min.js',
  '/static/vendor/fontawesome/css/all.min.css',
  '/static/img/logo.png',
  '/static/img/icono.png'
];

self.addEventListener('install', event => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE_NAME).then(async cache => {
      await cache.add(new Request(OFFLINE_URL, { cache: 'reload' }));
      await Promise.allSettled(urlsToCache.filter(u => u !== OFFLINE_URL).map(u => cache.add(u)));
    })
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(cacheNames => {
      return Promise.all(
        cacheNames.map(cacheName => {
          if (cacheName !== CACHE_NAME) return caches.delete(cacheName);
        })
      );
    }).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET' || event.request.url.includes('/admin/') || event.request.url.includes('/usuarios/login/')) {
    return;
  }
  const acceptHeader = event.request.headers.get('accept') || '';
  if (event.request.mode === 'navigate' || acceptHeader.includes('text/html')) {
    event.respondWith(
      fetch(event.request).catch(() => caches.match(OFFLINE_URL, { ignoreSearch: true }))
    );
    return;
  }
  event.respondWith(
    caches.match(event.request).then(response => {
      return response || fetch(event.request).catch(() => caches.match(event.request));
    })
  );
});
"""
    return HttpResponse(sw_content, content_type='application/javascript')


@never_cache
@require_http_methods(["GET", "HEAD"])
def health_check(request):
    """
    Endpoint público y ligero de verificación de estado del servidor (healthcheck).

    Responde HTTP 200 sin consultar la base de datos ni acceder a sesión para evitar
    carga innecesaria ante sondeos periódicos de monitores, túneles o navegadores.
    """
    return JsonResponse({'ok': True, 'status': 'ok'})


@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def purga_cache(request):
    """
    Endpoint JSON para la limpieza forzada de la memoria caché del backend y el navegador.
    Exclusivo para Administradores mediante petición POST.

    Acciones ejecutadas:
    1. Limpia `cache.clear()` de Django en el servidor.
    2. Retorna timestamp para que el cliente desregistre Service Workers y fuerce el recargue completo.

    Parámetros:
        request (HttpRequest): Petición POST autenticada.

    Retorna:
        JsonResponse: Estado de la operación (`ok` / `error`) y timestamp.
    """
    try:
        from django.core.cache import cache
        cache.clear()
            
        return JsonResponse({
            'status': 'ok',
            'message': 'Archivos temporales limpiados correctamente. Actualizando la vista...',
            'timestamp': int(timezone.now().timestamp())
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


def verificar_correo_paciente(request, uidb64, token):
    """
    Valida el token criptográfico enviado al correo del paciente para confirmar su dirección de email.
    """
    from django.utils.http import urlsafe_base64_decode

    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = CustomUser.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, CustomUser.DoesNotExist):
        user = None

    if user and not user.eliminado and email_verification_token_generator.check_token(user, token):
        user.email_verificado = True
        user.fecha_verificacion_email = timezone.now()
        user.save(update_fields=['email_verificado', 'fecha_verificacion_email'])
        
        nombre = user.persona.get_nombre_completo() if hasattr(user, 'persona') and user.persona else user.email
        return render(request, 'usuarios/verificacion_exitosa.html', {
            'usuario': user,
            'nombre': nombre
        })
    else:
        return render(request, 'usuarios/verificacion_fallida.html')


@login_required
def solicitar_reenvio_verificacion(request):
    """
    Permite al usuario autenticado reenviarse el correo de verificación.
    """
    user = request.user
    if user.email_verificado:
        messages.info(request, "Tu correo electrónico ya se encuentra verificado.")
        return redirect('dashboard')
    
    from .email_service import enviar_correo_verificacion
    ok, error = enviar_correo_verificacion(request, user)
    if ok:
        messages.success(request, f"Hemos enviado un enlace de verificación a tu correo ({user.email}). Por favor revisa tu bandeja de entrada.")
    else:
        messages.error(request, f"No se pudo enviar el correo: {error}")
    return redirect('dashboard')



