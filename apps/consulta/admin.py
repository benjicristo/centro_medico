from django.contrib import admin
from .models import ConsultaMedica, RecetaDigital, DetalleReceta


class DetalleRecetaInline(admin.TabularInline):
    model = DetalleReceta
    extra = 0
    fields = ('orden', 'medicamento', 'concentracion', 'dosis', 'frecuencia', 'duracion', 'cantidad')


@admin.register(ConsultaMedica)
class ConsultaMedicaAdmin(admin.ModelAdmin):
    list_display = ('id', 'cita', 'medico', 'escala_dolor_eva', 'es_borrador', 'fecha_atencion')
    list_filter = ('es_borrador', 'fecha_atencion')
    search_fields = (
        'cita__codigo_cita',
        'cita__paciente__email',
        'cita__paciente__persona__nombres',
        'diagnostico',
        'motivo_consulta',
    )
    raw_id_fields = ('cita', 'medico')
    readonly_fields = ('fecha_atencion', 'fecha_actualizacion')


@admin.register(RecetaDigital)
class RecetaDigitalAdmin(admin.ModelAdmin):
    list_display = ('codigo_receta', 'consulta', 'fecha_emision')
    search_fields = ('codigo_receta', 'consulta__cita__codigo_cita', 'consulta__diagnostico')
    raw_id_fields = ('consulta',)
    readonly_fields = ('fecha_emision',)
    inlines = [DetalleRecetaInline]


@admin.register(DetalleReceta)
class DetalleRecetaAdmin(admin.ModelAdmin):
    list_display = ('receta', 'orden', 'medicamento', 'concentracion', 'dosis', 'frecuencia', 'cantidad')
    search_fields = ('medicamento', 'receta__codigo_receta')
    raw_id_fields = ('receta',)
