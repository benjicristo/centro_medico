from django.contrib import admin
from .models import (
    CentroMedico, CentroMedicoTelefono, Consultorio, ReportHeaderConfig, TipoConsultorio,
    HorarioMedico, HorarioNoDisponible, Especialidad, MedicoEspecialidad,
    TicketConfig, CitaMedica
)

class MedicoEspecialidadInline(admin.TabularInline):
    model = MedicoEspecialidad
    extra = 1
    autocomplete_fields = ['medico']

@admin.register(Especialidad)
class EspecialidadAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'codigo', 'slug', 'color', 'icono', 'total_medicos_count', 'activo')
    list_filter = ('activo', 'centro_medico')
    search_fields = ('nombre', 'codigo', 'descripcion')
    prepopulated_fields = {'slug': ('nombre',)}
    inlines = [MedicoEspecialidadInline]

    def total_medicos_count(self, obj):
        return obj.medicos.count()
    total_medicos_count.short_description = 'Médicos'

@admin.register(MedicoEspecialidad)
class MedicoEspecialidadAdmin(admin.ModelAdmin):
    list_display = ('medico', 'especialidad', 'numero_matricula', 'activo', 'fecha_asignacion')
    list_filter = ('especialidad', 'activo')
    search_fields = ('medico__email', 'medico__persona__nombres', 'especialidad__nombre')

class CentroMedicoTelefonoInline(admin.TabularInline):
    model = CentroMedicoTelefono
    extra = 1


@admin.register(CentroMedico)
class CentroMedicoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'nit', 'telefono', 'email', 'es_principal', 'activo')
    list_filter = ('es_principal', 'activo')
    search_fields = ('nombre', 'nit', 'telefonos__numero', 'email')
    ordering = ('nombre',)
    inlines = [CentroMedicoTelefonoInline]

@admin.register(TipoConsultorio)
class TipoConsultorioAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'centro_medico', 'descripcion', 'activo')
    list_filter = ('centro_medico', 'activo')
    search_fields = ('nombre', 'centro_medico__nombre')
    ordering = ('centro_medico', 'nombre')

@admin.register(Consultorio)
class ConsultorioAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'centro_medico', 'piso', 'tipo', 'activo')
    list_filter = ('centro_medico', 'tipo', 'activo', 'piso')
    search_fields = ('nombre', 'centro_medico__nombre')
    ordering = ('centro_medico', 'piso', 'nombre')

@admin.register(ReportHeaderConfig)
class ReportHeaderConfigAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'subtitulo', 'mostrar_logo', 'mostrar_sede', 'mostrar_fecha')


@admin.register(HorarioMedico)
class HorarioMedicoAdmin(admin.ModelAdmin):
    list_display = ('medico', 'dia_semana', 'hora_inicio', 'hora_fin', 'duracion_consulta', 'tipo_atencion', 'activo')
    list_filter = ('dia_semana', 'activo', 'tipo_atencion')
    search_fields = ('medico__email', 'medico__persona__nombres', 'medico__persona__apellido_paterno')
    ordering = ('medico', 'dia_semana', 'hora_inicio')


@admin.register(HorarioNoDisponible)
class HorarioNoDisponibleAdmin(admin.ModelAdmin):
    list_display = ('medico', 'fecha', 'hora_inicio', 'hora_fin', 'motivo')
    list_filter = ('fecha',)
    search_fields = ('medico__email', 'medico__persona__nombres', 'motivo')
    ordering = ('-fecha', 'hora_inicio')


