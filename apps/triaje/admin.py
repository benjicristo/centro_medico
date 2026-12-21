from django.contrib import admin
from .models import RegistroTriaje


@admin.register(RegistroTriaje)
class RegistroTriajeAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'cita', 'enfermero', 'nivel_prioridad', 'puntaje_difuso',
        'alerta_diastolica', 'es_menor_edad', 'prioridad_manual', 'fecha_registro',
    )
    list_filter = ('nivel_prioridad', 'alerta_diastolica', 'es_menor_edad', 'prioridad_manual')
    search_fields = ('cita__codigo_cita', 'cita__paciente__email', 'enfermero__email')
    readonly_fields = ('fecha_registro', 'fecha_actualizacion')
