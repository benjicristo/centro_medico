from django.urls import path
from . import views

urlpatterns = [
    # Rutas públicas y autenticación
    path('', views.home, name='home'),
    path('usuarios/login/', views.login_usuario, name='login_usuario'),
    path('usuarios/logout/', views.logout_usuario, name='logout_usuario'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('clinica/cambiar-sede/<int:sede_id>/', views.cambiar_sede, name='cambiar_sede'),
    
    # Rutas para gestión de usuarios y personal
    path('usuarios/gestion/', views.gestion_usuarios, name='gestion_usuarios'),
    path('usuarios/detalle/<int:pk>/', views.detalle_usuario, name='detalle_usuario'),
    path('usuarios/registrar-personal/', views.registrar_personal, name='registrar_personal'),
    path('usuarios/toggle/<int:pk>/', views.toggle_usuario_activo, name='toggle_usuario_activo'),
    
    # Rutas para roles y seguridad
    path('usuarios/roles/', views.roles_permisos, name='roles_permisos'),
    path('usuarios/cambiar-rol/<int:pk>/', views.cambiar_rol_usuario, name='cambiar_rol_usuario'),
    path('usuarios/reset-password/<int:pk>/', views.reset_password_usuario, name='reset_password_usuario'),
    
    # Ruta para configuración de diseño visual, mantenimiento y purga
    path('configuracion/diseno/', views.configuracion_diseno, name='configuracion_diseno'),
    path('configuracion/mantenimiento/', views.configuracion_mantenimiento, name='configuracion_mantenimiento'),
    path('usuarios/purga-cache/', views.purga_cache, name='purga_cache'),

    # Rutas PWA y Offline
    path('offline/', views.offline_view, name='offline_view'),
    path('manifest.json', views.pwa_manifest, name='pwa_manifest'),
    path('sw.js', views.pwa_sw, name='pwa_sw'),
]
