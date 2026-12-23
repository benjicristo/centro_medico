from django.urls import path
from django.views.generic.base import RedirectView
from . import views

urlpatterns = [
    # Favicon y recursos estáticos raíz
    path('favicon.ico', RedirectView.as_view(url='/static/img/icono.png', permanent=True)),

    # Rutas públicas y autenticación
    path('', views.home, name='home'),
    path('usuarios/login/', views.login_usuario, name='login_usuario'),
    path('usuarios/logout/', views.logout_usuario, name='logout_usuario'),
    path('usuarios/verificar-correo/<str:uidb64>/<str:token>/', views.verificar_correo_paciente, name='verificar_correo_paciente'),
    path('usuarios/reenviar-verificacion/', views.solicitar_reenvio_verificacion, name='solicitar_reenvio_verificacion'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('perfil/', views.mi_perfil, name='mi_perfil'),
    path('perfil/editar/', views.mi_perfil_editar, name='mi_perfil_editar'),
    path('perfil/actualizar/', views.mi_perfil_actualizar, name='mi_perfil_actualizar'),
    path('clinica/cambiar-sede/<int:sede_id>/', views.cambiar_sede, name='cambiar_sede'),
    
    # Rutas para gestión de usuarios y personal
    path('usuarios/gestion/', views.gestion_usuarios, name='gestion_usuarios'),
    path('usuarios/pacientes/', views.gestion_pacientes, name='gestion_pacientes'),
    path('usuarios/pacientes/registrar/', views.registrar_paciente, name='registrar_paciente'),
    path('usuarios/detalle/<int:pk>/', views.detalle_usuario, name='detalle_usuario'),
    path('usuarios/registrar-personal/', views.registrar_personal, name='registrar_personal'),
    path('usuarios/toggle/<int:pk>/', views.toggle_usuario_activo, name='toggle_usuario_activo'),
    
    # Rutas para roles y seguridad
    path('usuarios/roles/', views.roles_permisos, name='roles_permisos'),
    path('usuarios/cambiar-rol/<int:pk>/', views.cambiar_rol_usuario, name='cambiar_rol_usuario'),
    path('usuarios/reset-password/<int:pk>/', views.reset_password_usuario, name='reset_password_usuario'),
    
    # Ruta para ajustes personales (todos) y configuración administrativa (ADMIN)
    path('ajustes/', views.ajustes_hub, name='ajustes_hub'),
    path('configuracion/diseno/', views.configuracion_diseno, name='configuracion_diseno'),
    path('configuracion/mantenimiento/', views.configuracion_mantenimiento, name='configuracion_mantenimiento'),
    path('ajustes/notificaciones/', views.ajustes_notificaciones, name='ajustes_notificaciones'),
    path('ajustes/guias/', views.ajustes_guias, name='ajustes_guias'),
    path('ajustes/acerca/', views.ajustes_acerca, name='ajustes_acerca'),
    path('usuarios/api/tour-estado/', views.api_tour_estado, name='api_tour_estado'),
    path('usuarios/purga-cache/', views.purga_cache, name='purga_cache'),

    # Rutas PWA, Offline y Healthcheck
    path('offline/', views.offline_view, name='offline_view'),
    path('manifest.json', views.pwa_manifest, name='pwa_manifest'),
    path('sw.js', views.pwa_sw, name='pwa_sw'),
    path('health', views.health_check, name='health_check'),
    path('health/', views.health_check, name='health_check_slash'),
]
