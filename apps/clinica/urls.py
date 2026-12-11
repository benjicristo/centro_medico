from django.urls import path
from . import views
from . import citas_views

urlpatterns = [
    # Rutas para gestión de sedes médicas
    path('clinica/sedes/', views.clinica_sedes, name='clinica_sedes'),
    path('clinica/sedes/toggle/<int:pk>/', views.clinica_sede_toggle_activo, name='clinica_sede_toggle_activo'),
    path('clinica/sedes/eliminar/<int:pk>/', views.clinica_sede_eliminar, name='clinica_sede_eliminar'),
    path('clinica/sedes/restaurar/<int:pk>/', views.clinica_sede_restaurar, name='clinica_sede_restaurar'),
    
    # Rutas para gestión de horarios y turnos de médicos
    path('medicos/turnos/', views.medico_asignar_turnos, name='medico_asignar_turnos'),
    path('medicos/turnos/configurar/', views.medico_configurar_horarios, name='medico_configurar_horarios'),
    path('medicos/turnos/guardar-lote/', views.horarios_semanales_guardar_lote, name='horarios_semanales_guardar_lote'),
    path('medicos/turnos/agenda/eliminar/', views.horario_agenda_eliminar, name='horario_agenda_eliminar'),
    path('medicos/turnos/eventos-json/', views.medico_turnos_eventos_json, name='medico_turnos_eventos_json'),
    path('medicos/turnos/horarios/<int:medico_id>/', views.horarios_medico_listar_json, name='horarios_medico_listar_json'),
    path('medicos/turnos/horario/guardar/', views.horario_guardar, name='horario_guardar'),
    path('medicos/turnos/horario/eliminar/<int:pk>/', views.horario_eliminar, name='horario_eliminar'),
    path('medicos/turnos/no-disponible/guardar/', views.horario_no_disponible_guardar, name='horario_no_disponible_guardar'),
    path('medicos/turnos/no-disponible/eliminar/<int:pk>/', views.horario_no_disponible_eliminar, name='horario_no_disponible_eliminar'),

    # Rutas para Especialidades Médicas y Asignación de Médicos
    path('medicos/especialidades/', views.medico_especialidades, name='medico_especialidades'),
    path('medicos/especialidades/guardar/', views.especialidad_guardar, name='especialidad_guardar'),
    path('medicos/especialidades/<int:pk>/asignar-medicos/', views.especialidad_asignar_medicos, name='especialidad_asignar_medicos'),
    path('medicos/especialidades/<int:pk>/toggle-estado/', views.especialidad_toggle_estado, name='especialidad_toggle_estado'),
    path('medicos/especialidades/<int:pk>/eliminar/', views.especialidad_eliminar, name='especialidad_eliminar'),
    path('medicos/especialidades/<int:pk>/restaurar/', views.especialidad_restaurar, name='especialidad_restaurar'),

    # Rutas para consultorios
    path('clinica/consultorios/', views.clinica_consultorios, name='clinica_consultorios'),
    path('clinica/consultorios/toggle/<int:pk>/', views.clinica_consultorio_toggle_activo, name='clinica_consultorio_toggle_activo'),
    path('clinica/consultorios/mover/<int:pk>/', views.clinica_consultorio_mover, name='clinica_consultorio_mover'),
    path('clinica/consultorios/eliminar/<int:pk>/', views.clinica_consultorio_eliminar, name='clinica_consultorio_eliminar'),
    path('clinica/consultorios/restaurar/<int:pk>/', views.clinica_consultorio_restaurar, name='clinica_consultorio_restaurar'),
    path('clinica/tipos-consultorio/guardar/', views.clinica_tipo_consultorio_guardar, name='clinica_tipo_consultorio_guardar'),
    path('clinica/tipos-consultorio/eliminar/<int:pk>/', views.clinica_tipo_consultorio_eliminar, name='clinica_tipo_consultorio_eliminar'),
    path('clinica/tipos-consultorio/restaurar/<int:pk>/', views.clinica_tipo_consultorio_restaurar, name='clinica_tipo_consultorio_restaurar'),
    
    # Ruta para la configuración de reportes impresos
    path('clinica/reportes/configuracion/', views.editar_reporte_config, name='editar_reporte_config'),
    # Ruta para la configuración de tickets térmicos
    path('clinica/ticket/configuracion/', views.editar_ticket_config, name='editar_ticket_config'),

    # ================= MÓDULO AGENDA MÉDICA =================
    path('clinica/agenda/', citas_views.agenda_hub, name='agenda_hub'),
    path('clinica/agenda/sala-espera/', citas_views.sala_espera_view, name='sala_espera'),
    path('clinica/agenda/servicios/', citas_views.agenda_servicios, name='agenda_servicios'),
    path('clinica/agenda/reserva/', citas_views.agenda_reserva, name='agenda_reserva_default'),
    path('clinica/agenda/reserva/<str:servicio>/', citas_views.agenda_reserva, name='agenda_reserva'),
    path('clinica/agenda/programadas/', citas_views.citas_programadas, name='citas_programadas'),
    path('clinica/agenda/historial/', citas_views.citas_historial, name='citas_historial'),

    # Rutas heredadas / alias
    path('clinica/citas/emision/', citas_views.agenda_reserva, name='citas_emision'),
    path('clinica/citas/programadas/', citas_views.citas_programadas, name='citas_programadas_alias'),
    path('clinica/citas/historial/', citas_views.citas_historial, name='citas_historial_alias'),
    path('clinica/citas/ticket/<str:codigo_cita>/', citas_views.cita_ticket_view, name='cita_ticket_view'),
    path('clinica/citas/ticket/<str:codigo_cita>/png/', citas_views.cita_ticket_png_view, name='cita_ticket_png'),
    path('clinica/citas/verificar/<str:codigo_cita>/', citas_views.cita_verificar_qr_view, name='cita_verificar_qr_view'),
    path('clinica/pacientes/directorio/', citas_views.directorio_pacientes, name='directorio_pacientes'),

    # APIs Citas Médicas
    path('clinica/citas/api/buscar-pacientes/', citas_views.api_buscar_pacientes, name='api_buscar_pacientes'),
    path('clinica/citas/api/registrar-paciente/', citas_views.api_registrar_paciente_rapido, name='api_registrar_paciente_rapido'),
    path('clinica/citas/api/calendario-eventos/', citas_views.api_citas_calendario_eventos, name='api_citas_calendario_eventos'),
    path('clinica/citas/api/cupos-dia/', citas_views.api_citas_cupos_dia, name='api_citas_cupos_dia'),
    path('clinica/citas/api/emitir/', citas_views.api_citas_emitir, name='api_citas_emitir'),
    path('clinica/citas/api/cancelar/<str:codigo_cita>/', citas_views.api_cita_cancelar, name='api_cita_cancelar'),
    path('clinica/citas/api/confirmar-llegada/<str:codigo_cita>/', citas_views.api_cita_confirmar_llegada, name='api_cita_confirmar_llegada'),
    path('clinica/citas/api/sala-espera/datos/', citas_views.api_sala_espera_datos, name='api_sala_espera_datos'),
    path('clinica/citas/api/sala-espera/estado/<str:codigo_cita>/', citas_views.api_sala_espera_cambiar_estado, name='api_sala_espera_cambiar_estado'),
]
