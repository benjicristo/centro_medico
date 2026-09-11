import json
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, JsonResponse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.contrib import messages
from django.utils import timezone

from .models import Persona, CustomUser, ContactoEmergencia
from .forms import PersonalClinicaForm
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

    if request.method == 'POST':
        email = request.POST.get('username')
        password = request.POST.get('password')
        
        user = authenticate(request, username=email, password=password)
        if user is not None:
            if user.is_active:
                login(request, user)
                registrar_log_auditoria(
                    request=request,
                    accion=LogAuditoria.Acciones.LOGIN,
                    modulo='Autenticación',
                    descripcion=f"Inicio de sesión exitoso de {user.email}",
                    user=user
                )
                return redirect('dashboard')
            else:
                messages.error(request, 'Cuenta desactivada. Contacte al administrador.')
        else:
            messages.error(request, 'Correo o contraseña incorrectos.')

    return render(request, 'usuarios/login.html')


def logout_usuario(request):
    """
    Finaliza la sesión del usuario actual de manera segura.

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
def cambiar_sede(request, sede_id):
    """
    Cambia el contexto de trabajo del usuario estableciendo la sede médica activa en la sesión.

    Parámetros:
        request (HttpRequest): Petición HTTP con sesión de usuario.
        sede_id (int): Identificador primario del Centro Médico a seleccionar.

    Retorna:
        HttpResponse: Redirección a la página previa (HTTP_REFERER) o al dashboard.
    """
    from apps.clinica.models import CentroMedico
    if CentroMedico.objects.filter(id=sede_id, activo=True).exists():
        request.session['active_sede_id'] = sede_id
        messages.success(request, "Se ha cambiado de centro médico correctamente.")
    else:
        messages.error(request, "El centro médico seleccionado no está disponible.")
    
    next_url = request.GET.get('next') or request.META.get('HTTP_REFERER') or 'dashboard'
    return redirect(next_url)


@login_required
@user_passes_test(es_administrador)
def gestion_usuarios(request):
    """
    Lista y filtra la nómina de personal médico y administrativo filtrado por sede de trabajo.

    Filtros soportados vía GET '?sede=':
    - 'activa': Filtra por la sede seleccionada en la sesión del usuario.
    - 'sin_asignar': Filtra personal sin clínica asignada.
    - '<id>': Filtra por el ID específico de una sede.
    - 'todas': Muestra el listado global completo.

    Parámetros:
        request (HttpRequest): Petición de usuario administrador.

    Retorna:
        HttpResponse: Render del template 'usuarios/gestion.html' con métricas y lista de personas.
    """
    from apps.clinica.models import CentroMedico
    clinica_actual = obtener_sede_activa(request)
    filtro = request.GET.get('sede', 'activa')

    queryset = Persona.objects.select_related('user', 'centro_medico')

    if filtro == 'activa' and clinica_actual:
        personas = queryset.filter(centro_medico=clinica_actual)
    elif filtro == 'sin_asignar':
        personas = queryset.filter(centro_medico__isnull=True)
    elif filtro.isdigit():
        personas = queryset.filter(centro_medico_id=int(filtro))
    else:
        personas = queryset.all()

    total_activa = queryset.filter(centro_medico=clinica_actual).count() if clinica_actual else 0
    total_sin_asignar = queryset.filter(centro_medico__isnull=True).count()
    total_todas = queryset.count()

    return render(request, 'usuarios/gestion.html', {
        'personas': personas,
        'filtro_actual': filtro,
        'clinica_actual': clinica_actual,
        'total_activa': total_activa,
        'total_sin_asignar': total_sin_asignar,
        'total_todas': total_todas,
    })


@login_required
@user_passes_test(es_administrador)
def registrar_personal(request):
    """
    Registra una nueva cuenta de personal clínico o edita la información de un perfil existente.

    Flujo de ejecución:
    1. Si se provee `?edit=<id>` en la URL, activa el modo edición y recupera los objetos Persona y CustomUser.
    2. En peticiones POST:
       - Valida los campos con `PersonalClinicaForm`.
       - En modo creación, instancia una cuenta `CustomUser` con la contraseña e email asignados.
       - En modo edición, actualiza email, rol y contraseña opcional.
       - Guarda los datos de `Persona` y vincula el documento de identidad (`CI`).
       - Procesa la información de contacto de emergencia de forma relacional.
    3. En peticiones GET:
       - Prepara los datos iniciales con la sede activa seleccionada en la sesión.

    Parámetros:
        request (HttpRequest): Petición HTTP que transporta el formulario de personal.

    Retorna:
        HttpResponse: Render del formulario o redirección a la nómina de usuarios (`gestion_usuarios`).
    """
    edit_mode = False
    persona_obj = None
    user_obj = None

    edit_id = request.GET.get('edit')
    if edit_id:
        persona_obj = get_object_or_404(Persona, pk=edit_id)
        user_obj = persona_obj.user
        edit_mode = True

    if request.method == 'POST':
        form = PersonalClinicaForm(request.POST, request.FILES, instance=persona_obj)
        if form.is_valid():
            email = form.cleaned_data['email']
            password = form.cleaned_data.get('password')
            role = form.cleaned_data['role']
            if edit_mode:
                user_obj.email = email
                user_obj.role = role
                if password:
                    user_obj.set_password(password)
                user_obj.save()
            else:
                user_obj = CustomUser.objects.create_user(
                    email=email,
                    password=password,
                    role=role,
                    is_active=True
                )

            persona = form.save(commit=False)
            persona.user = user_obj
            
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

            msg_log = f"Personal '{persona.get_nombre_completo()}' ({user_obj.get_role_display()}) {'modificado' if edit_mode else 'registrado'} con éxito."
            messages.success(request, msg_log)
            return redirect('gestion_usuarios')
        else:
            messages.error(request, 'Por favor revise los errores del formulario.')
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

    return render(request, 'usuarios/registrar_personal.html', {
        'form': form,
        'edit_mode': edit_mode,
        'persona_obj': persona_obj
    })


@login_required
@user_passes_test(es_administrador)
def detalle_usuario(request, pk):
    """
    Visualiza la ficha de información detallada de un usuario junto con su historial de auditoría.

    Parámetros:
        request (HttpRequest): Petición del administrador.
        pk (int): Identificador primario de la Persona.

    Retorna:
        HttpResponse: Render del template 'usuarios/detalle.html' con los últimos 10 logs del usuario.
    """
    persona = get_object_or_404(Persona.objects.select_related('user', 'centro_medico'), pk=pk)
    logs_auditoria = LogAuditoria.objects.filter(usuario=persona.user).order_by('-fecha_registro')[:10]
    
    return render(request, 'usuarios/detalle.html', {
        'persona': persona,
        'logs_auditoria': logs_auditoria
    })


@login_required
@user_passes_test(es_administrador)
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

    queryset = CustomUser.objects.select_related('persona__centro_medico').order_by('-date_joined')

    if filtro == 'activa' and clinica_actual:
        usuarios = queryset.filter(persona__centro_medico=clinica_actual)
    elif filtro == 'sin_asignar':
        usuarios = queryset.filter(persona__centro_medico__isnull=True)
    elif filtro.isdigit():
        usuarios = queryset.filter(persona__centro_medico_id=int(filtro))
    else:
        usuarios = queryset.all()

    total_activa = queryset.filter(persona__centro_medico=clinica_actual).count() if clinica_actual else 0
    total_sin_asignar = queryset.filter(persona__centro_medico__isnull=True).count()
    total_todas = queryset.count()

    roles_choices = CustomUser.Roles.choices
    sedes = CentroMedico.objects.filter(activo=True)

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
@user_passes_test(es_administrador)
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
@user_passes_test(es_administrador)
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
@user_passes_test(es_administrador)
def toggle_usuario_activo(request, pk):
    """
    Alterna el estado de activación de una cuenta de usuario (Activa / Inactiva).

    Manejo de seguridad: Impide que el administrador desactive su propia cuenta activa.

    Parámetros:
        request (HttpRequest): Petición POST.
        pk (int): Identificador primario del CustomUser.

    Retorna:
        HttpResponse: Redirección a la página previa o a `roles_permisos`.
    """
    if request.method == 'POST':
        usr = get_object_or_404(CustomUser, pk=pk)
        if usr == request.user and usr.is_active:
            messages.error(request, 'No puedes pausar tu propia cuenta activa.')
            return redirect(request.META.get('HTTP_REFERER', 'roles_permisos'))

        usr.is_active = not usr.is_active
        usr.save()
        estado = "activada" if usr.is_active else "desactivada"
        messages.success(request, f"La cuenta de usuario '{usr.email}' ha sido {estado}.")
    
    return redirect(request.META.get('HTTP_REFERER', 'roles_permisos'))


@login_required
def configuracion_diseno(request):
    """
    Renderiza la vista de personalización de temas visuales (paleta de colores, modo oscuro/claro).

    Parámetros:
        request (HttpRequest): Petición de usuario autenticado con permisos de ADMIN.

    Retorna:
        HttpResponse: Render del template 'configuracion/diseno.html'.
    """
    if getattr(request.user, 'role', None) != 'ADMIN':
        messages.error(request, 'No tiene permisos para acceder a la configuración de diseño.')
        return redirect('dashboard')
        
    return render(request, 'configuracion/diseno.html')


@login_required
def configuracion_mantenimiento(request):
    """
    Renderiza el panel de mantenimiento del sistema (purga de caché y optimizaciones web).

    Parámetros:
        request (HttpRequest): Petición de usuario autenticado con rol ADMIN.

    Retorna:
        HttpResponse: Render del template 'configuracion/mantenimiento.html'.
    """
    if getattr(request.user, 'role', None) != 'ADMIN':
        messages.error(request, 'No tiene permisos para acceder a la configuración de mantenimiento.')
        return redirect('dashboard')
        
    return render(request, 'configuracion/mantenimiento.html')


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
    theme = request.COOKIES.get('cm-theme', 'teal')
    theme_colors = {
        'teal': '#0f766e', 'blue': '#1d4ed8', 'rose': '#e11d48',
        'purple': '#7c3aed', 'green': '#16a34a', 'orange': '#ea580c', 'yellow': '#ca8a04'
    }
    theme_color = theme_colors.get(theme, '#0f766e')
    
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
        "background_color": "#09090b",
        "theme_color": theme_color,
        "orientation": "any",
        "icons": [
            {"src": "/static/img/icono.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/static/img/icono.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}
        ]
    }
    return HttpResponse(json.dumps(manifest_data, ensure_ascii=False), content_type='application/json')


def pwa_sw(request):
    """
    Servicio de worker (sw.js) para habilitar soporte offline y caché progresivo en PWA.

    Parámetros:
        request (HttpRequest): Petición del navegador al Service Worker.

    Retorna:
        HttpResponse: Código JavaScript con el encabezado `application/javascript`.
    """
    sw_content = """const CACHE_NAME = 'cm-cache-v5';
const urlsToCache = [
  '/offline/',
  '/static/css/base.css?v=1.1.1',
  '/static/css/themes.css?v=1.1.1',
  '/static/js/theme-engine.js?v=1.1.1',
  '/static/vendor/jquery/jquery.min.js',
  '/static/vendor/bootstrap/js/bootstrap.bundle.min.js',
  '/static/vendor/sweetalert2/sweetalert2.min.css',
  '/static/vendor/sweetalert2/sweetalert2.all.min.js',
  '/static/vendor/fontawesome/css/all.min.css',
  '/static/img/logo.png',
  '/static/img/icono.png'
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(urlsToCache))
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
    })
  );
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET' || event.request.url.includes('/admin/') || event.request.url.includes('/usuarios/login/')) {
    return;
  }
  event.respondWith(
    caches.match(event.request).then(response => {
      if (event.request.headers.get('accept').includes('text/html')) {
        return fetch(event.request).catch(() => caches.match(event.request).then(c => c || caches.match('/offline/')));
      }
      return response || fetch(event.request);
    })
  );
});
"""
    return HttpResponse(sw_content, content_type='application/javascript')


@login_required
def purga_cache(request):
    """
    Endpoint JSON para la limpieza forzada de la memoria caché del backend y el navegador.

    Acciones ejecutadas:
    1. Limpia `cache.clear()` de Django en el servidor.
    2. Registra el evento en la bitácora de auditoría mediante MVT (`registrar_log_auditoria`).
    3. Retorna timestamp para que el cliente desregistre Service Workers y fuerce el recargue completo.

    Parámetros:
        request (HttpRequest): Petición POST/GET autenticada.

    Retorna:
        JsonResponse: Estado de la operación (`ok` / `error`) y timestamp.
    """
    try:
        from django.core.cache import cache
        cache.clear()
        
        if hasattr(request, 'user') and request.user.is_authenticated:
            registrar_log_auditoria(
                request=request,
                accion=LogAuditoria.Acciones.MODIFICACION,
                modulo='Mantenimiento y Caché',
                descripcion='Limpieza y purga manual de caché del sistema y navegador ejecutada.',
                user=request.user
            )
            
        return JsonResponse({
            'status': 'ok',
            'message': 'Caché del servidor purgada correctamente. Procediendo a forzar la actualización del navegador.',
            'timestamp': int(timezone.now().timestamp())
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


