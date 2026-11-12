from functools import wraps
from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect

def requiere_roles(*roles_permitidos):
    """
    Decorador centralizado para control de acceso basado en roles.
    
    Características:
    - Exige que el usuario esté autenticado (redirige a LOGIN_URL si no lo está).
    - Otorga acceso irrestricto a superusuarios (is_superuser=True).
    - Valida que el rol del usuario figure en 'roles_permitidos'.
    - Si el usuario carece de permisos:
      * En peticiones asíncronas (AJAX/Fetch): Retorna JsonResponse con HTTP 403 y formato estándar {"ok": False, "mensaje": ...}.
      * En peticiones estándar: Registra mensaje de error y redirige al panel principal ('dashboard').
    """
    roles_set = set(roles_permitidos)

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                # Si la petición es asíncrona, responder con 401 Unauthorized
                is_ajax = (
                    request.headers.get('x-requested-with') == 'XMLHttpRequest' or
                    'application/json' in request.headers.get('Accept', '') or
                    request.content_type == 'application/json'
                )
                if is_ajax:
                    return JsonResponse({'ok': False, 'mensaje': 'Debe iniciar sesión para continuar.'}, status=401)
                
                login_url = getattr(settings, 'LOGIN_URL', '/usuarios/login/')
                return redirect(f"{login_url}?next={request.path}")

            # Superusuarios siempre tienen acceso total
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)

            user_role = getattr(request.user, 'role', None)
            if user_role in roles_set:
                return view_func(request, *args, **kwargs)

            # Acceso denegado
            is_ajax = (
                request.headers.get('x-requested-with') == 'XMLHttpRequest' or
                'application/json' in request.headers.get('Accept', '') or
                request.content_type == 'application/json'
            )
            if is_ajax:
                return JsonResponse({'ok': False, 'mensaje': 'No tiene permisos suficientes para realizar esta acción.'}, status=403)

            messages.error(request, 'No tiene permisos para acceder a esta sección del sistema.')
            return redirect('dashboard')

        return _wrapped_view
    return decorator
