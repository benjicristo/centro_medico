from django.contrib import admin
from .models import CentroMedico, Consultorio, ReportHeaderConfig

@admin.register(CentroMedico)
class CentroMedicoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'nit', 'telefono', 'email', 'es_principal', 'activo')
    list_filter = ('es_principal', 'activo')
    search_fields = ('nombre', 'nit', 'telefono', 'email')
    ordering = ('nombre',)

@admin.register(Consultorio)
class ConsultorioAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'centro_medico', 'piso', 'tipo', 'activo')
    list_filter = ('centro_medico', 'tipo', 'activo', 'piso')
    search_fields = ('nombre', 'centro_medico__nombre')
    ordering = ('centro_medico', 'piso', 'nombre')

@admin.register(ReportHeaderConfig)
class ReportHeaderConfigAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'subtitulo', 'mostrar_logo', 'mostrar_sede', 'mostrar_fecha')

