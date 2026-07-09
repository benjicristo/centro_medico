from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('usuarios/login/', views.login_usuario, name='login_usuario'),
    path('usuarios/logout/', views.logout_usuario, name='logout_usuario'),
    path('usuarios/registrar-persona/', views.registrar_persona, name='registrar_persona'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('usuarios/gestion/', views.gestion_usuarios, name='gestion_usuarios'),
    path('usuarios/roles/', views.roles_permisos, name='roles_permisos'),
    path('clinica/sedes/', views.clinica_sedes, name='clinica_sedes'),
    path('clinica/sedes/eliminar/<int:pk>/', views.clinica_sede_eliminar, name='clinica_sede_eliminar'),
    path('clinica/agenda/', views.clinica_agenda, name='clinica_agenda'),
    path('clinica/consultorios/', views.clinica_consultorios, name='clinica_consultorios'),
    
    # Rutas PWA y Offline
    path('offline/', views.offline_view, name='offline_view'),
    path('manifest.json', views.pwa_manifest, name='pwa_manifest'),
    path('sw.js', views.pwa_sw, name='pwa_sw'),
]
