from django.urls import path
from . import views

urlpatterns = [
    # Rutas para gestión de sedes médicas
    path('clinica/sedes/', views.clinica_sedes, name='clinica_sedes'),
    path('clinica/sedes/toggle/<int:pk>/', views.clinica_sede_toggle_activo, name='clinica_sede_toggle_activo'),
    path('clinica/sedes/eliminar/<int:pk>/', views.clinica_sede_eliminar, name='clinica_sede_eliminar'),
    
    # Rutas para la agenda y consultorios
    path('clinica/agenda/', views.clinica_agenda, name='clinica_agenda'),
    path('clinica/consultorios/', views.clinica_consultorios, name='clinica_consultorios'),
    
    # Ruta para la configuración de reportes impresos
    path('clinica/reportes/configuracion/', views.editar_reporte_config, name='editar_reporte_config'),
]
