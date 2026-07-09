from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse
from .models import Persona, CustomUser
from .forms import PersonaForm
from apps.clinica.models import CentroMedico, Consultorio
from apps.clinica.forms import CentroMedicoForm

def home(request):
    """Página de bienvenida pública"""
    return render(request, 'index.html')

def login_usuario(request):
    """Acceso de usuarios al panel"""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        email = request.POST.get('username')
        password = request.POST.get('password')
        
        # El backend de autenticación usa email como USERNAME_FIELD
        user = authenticate(request, username=email, password=password)
        if user is not None:
            if user.is_active:
                login(request, user)
                return redirect('dashboard')
            else:
                messages.error(request, 'Cuenta desactivada. Contacte al administrador.')
        else:
            messages.error(request, 'Correo o contraseña incorrectos.')

    return render(request, 'usuarios/login.html')

def logout_usuario(request):
    """Cierre de sesión"""
    logout(request)
    return redirect('login_usuario')

@login_required
def dashboard(request):
    """Panel de inicio / Dashboard"""
    return render(request, 'usuarios/dashboard.html')

@login_required
def registrar_persona(request):
    """Registro o actualización del perfil de Persona del usuario"""
    try:
        persona = request.user.persona
    except Persona.DoesNotExist:
        persona = None

    if request.method == 'POST':
        form = PersonaForm(request.POST, instance=persona)
        if form.is_valid():
            nueva_persona = form.save(commit=False)
            nueva_persona.user = request.user
            nueva_persona.save()
            messages.success(request, 'Datos personales registrados con éxito.')
            return redirect('dashboard')
        else:
            messages.error(request, 'Por favor corrige los errores del formulario.')
    else:
        form = PersonaForm(instance=persona)

    return render(request, 'usuarios/registrar_persona.html', {'form': form, 'persona': persona})

@login_required
def gestion_usuarios(request):
    """Gestión de Cuentas (Demo de DataTable con traducción y exportación)"""
    usuarios = CustomUser.objects.all()
    return render(request, 'usuarios/gestion.html', {'usuarios': usuarios})

@login_required
def roles_permisos(request):
    """Roles y Permisos (Demo adicional de maquetado)"""
    return render(request, 'usuarios/roles.html')

@login_required
def clinica_sedes(request):
    """Gestión de Centros Médicos (Lista, Registro y Edición con logo WebP, mapa Leaflet y desafío)"""
    edit_mode = False
    instance = None
    
    # Comprobar si estamos editando
    edit_id = request.GET.get('edit')
    if edit_id:
        try:
            instance = CentroMedico.objects.get(pk=edit_id)
            edit_mode = True
        except CentroMedico.DoesNotExist:
            messages.error(request, "El Centro Médico que intenta editar no existe.")
            return redirect('clinica_sedes')
            
    if request.method == 'POST':
        form = CentroMedicoForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            # Si se marca como principal, desmarcar a las demás
            centro = form.save(commit=False)
            if centro.es_principal:
                CentroMedico.objects.filter(es_principal=True).update(es_principal=False)
            centro.save()
            
            if edit_mode:
                messages.success(request, f"Centro Médico '{centro.nombre}' modificado con éxito.")
            else:
                messages.success(request, f"Centro Médico '{centro.nombre}' registrado con éxito.")
            return redirect('clinica_sedes')
        else:
            messages.error(request, "Por favor corrija los errores del formulario.")
    else:
        form = CentroMedicoForm(instance=instance)
        
    # Obtener sedes de forma jerárquica (solo activas)
    principal = CentroMedico.objects.filter(es_principal=True, activo=True).first()
    sub_sedes = CentroMedico.objects.filter(es_principal=False, activo=True)
    
    # Fallback: si no hay principal pero sí hay sedes activas, tomar la primera como principal
    if not principal:
        principal = CentroMedico.objects.filter(activo=True).first()
        if principal:
            sub_sedes = sub_sedes.exclude(pk=principal.pk)
            
    return render(request, 'clinica/sedes.html', {
        'form': form,
        'principal': principal,
        'sub_sedes': sub_sedes,
        'edit_mode': edit_mode,
    })

@login_required
def clinica_sede_eliminar(request, pk):
    """Desactivación lógica (eliminación lógica) de un Centro Médico"""
    if request.method == 'POST':
        try:
            centro = CentroMedico.objects.get(pk=pk)
            # Desactivación lógica silenciosa
            centro.activo = False
            # Si era la principal, desmarcar
            if centro.es_principal:
                centro.es_principal = False
            centro.save()
            messages.success(request, f"El Centro Médico '{centro.nombre}' ha sido eliminado exitosamente.")
        except CentroMedico.DoesNotExist:
            messages.error(request, "El Centro Médico no existe o ya fue eliminado.")
    return redirect('clinica_sedes')

@login_required
def clinica_agenda(request):
    """Agenda Médica (Vista de FullCalendar trasladada)"""
    return render(request, 'clinica/agenda.html')

@login_required
def clinica_consultorios(request):
    """Consultorios y Salas (Demo adicional de maquetado)"""
    return render(request, 'clinica/consultorios.html')

def offline_view(request):
    """Vista fallback offline del PWA"""
    return render(request, 'offline.html')

def pwa_manifest(request):
    """Retorna el manifest.json dinámico adaptado al nombre y tema activo de la clínica"""
    theme = request.COOKIES.get('cm-theme', 'teal')
    
    theme_colors = {
        'teal': '#0f766e',
        'blue': '#1d4ed8',
        'rose': '#e11d48',
        'purple': '#7c3aed',
        'green': '#16a34a',
        'orange': '#ea580c',
        'yellow': '#ca8a04'
    }
    theme_color = theme_colors.get(theme, '#0f766e')
    
    # Obtener el nombre de la clínica registrada dinámicamente
    try:
        clinica = CentroMedico.objects.filter(es_principal=True, activo=True).first()
        if not clinica:
            clinica = CentroMedico.objects.filter(activo=True).first()
        nombre = clinica.nombre if clinica else "Centro Médico"
    except Exception:
        nombre = "Centro Médico"
        
    short_name = nombre[:18] if len(nombre) > 18 else nombre
    
    import json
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
            {
                "src": "/static/img/icono.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any maskable"
            },
            {
                "src": "/static/img/icono.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any maskable"
            }
        ]
    }
    return HttpResponse(json.dumps(manifest_data, ensure_ascii=False), content_type='application/json')

def pwa_sw(request):
    """Retorna el service-worker.js cacheando recursos clave para soporte offline"""
    sw_content = """const CACHE_NAME = 'cm-cache-v3';
const urlsToCache = [
  '/offline/',
  '/static/css/base.css?v=1.1.1',
  '/static/css/themes.css?v=1.1.1',
  '/static/js/theme-engine.js?v=1.1.1',
  '/static/vendor/jquery/jquery.min.js',
  'https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js',
  '/static/vendor/fontawesome/css/all.min.css',
  '/static/img/logo.png',
  '/static/img/icono.png'
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => {
        console.log('Opened cache and caching static shell');
        return cache.addAll(urlsToCache);
      })
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(cacheNames => {
      return Promise.all(
        cacheNames.map(cacheName => {
          if (cacheName !== CACHE_NAME) {
            console.log('Deleting old cache:', cacheName);
            return caches.delete(cacheName);
          }
        })
      );
    })
  );
});

self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET' || event.request.url.includes('/admin/')) {
    return;
  }

  event.respondWith(
    caches.match(event.request)
      .then(response => {
        // Para páginas HTML: Network First con fallback a Cache y luego al Offline HTML
        if (event.request.headers.get('accept').includes('text/html')) {
          return fetch(event.request)
            .catch(() => {
              return caches.match(event.request)
                .then(cachedResponse => {
                  if (cachedResponse) {
                    return cachedResponse;
                  }
                  return caches.match('/offline/');
                });
            });
        }

        // Para recursos estáticos: Cache First con fallback a Red
        if (response) {
          return response;
        }

        return fetch(event.request).then(networkResponse => {
          if (!networkResponse || networkResponse.status !== 200) {
            return networkResponse;
          }
          const responseToCache = networkResponse.clone();
          caches.open(CACHE_NAME).then(cache => {
            cache.put(event.request, responseToCache);
          });
          return networkResponse;
        }).catch(() => {
          // Fallback silencioso
        });
      })
  );
});
"""
    return HttpResponse(sw_content, content_type='application/javascript')
