from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.http import FileResponse
from apps.usuarios.decorators import requiere_roles
from apps.usuarios.models import CustomUser
from .models import RegistroBackup
from .services import generar_backup, restaurar_backup, ALCANCES_VALIDOS

@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def panel_respaldos(request):
    """
    Vista Principal: Gestión de Copias de Seguridad y Restauración de Datos.
    - Generar: Exporta datos en formato .json legible (solo el alcance FULL es restaurable).
    - Restaurar: Importa únicamente respaldos completos (FULL) en .json con transacción segura.
    """
    if request.method == 'POST':
        accion = request.POST.get('accion_type')
        if accion == 'generar':
            alcance = request.POST.get('alcance', 'FULL')
            if alcance not in ALCANCES_VALIDOS:
                messages.error(request, "El alcance de respaldo seleccionado no es válido.")
                return redirect('panel_respaldos')
            try:
                registro = generar_backup(alcance=alcance, formato='JSON_PRETTY', user=request.user, request=request)
                messages.success(request, f"Copia de seguridad '{registro.nombre_archivo}' generada con éxito ({registro.get_tamano_formateado()}).")
            except Exception as e:
                messages.error(request, f"Error al generar la copia de seguridad: {e}")
            return redirect('panel_respaldos')

        elif accion == 'restaurar':
            archivo = request.FILES.get('archivo_backup')
            if not archivo:
                messages.error(request, "Por favor seleccione un archivo .json válido para restaurar.")
                return redirect('panel_respaldos')
            if not archivo.name.lower().endswith('.json'):
                messages.error(request, "Solo se permiten archivos de respaldo en formato .json.")
                return redirect('panel_respaldos')
            try:
                total = restaurar_backup(archivo, request=request, user=request.user)
                messages.success(request, f"Restauración del respaldo completo finalizada. Se restauraron {total} registros en el sistema.")
            except Exception as e:
                messages.error(request, f"Error al restaurar los datos: {e}")
            return redirect('panel_respaldos')

    backups = RegistroBackup.objects.select_related('usuario').all()[:50]
    return render(request, 'respaldos/panel.html', {'backups': backups})

@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def descargar_backup(request, pk):
    """Descarga el archivo físico .JSON del respaldo seleccionado"""
    registro = get_object_or_404(RegistroBackup, pk=pk)
    if registro.archivo and registro.archivo.storage.exists(registro.archivo.name):
        response = FileResponse(registro.archivo.open('rb'), content_type='application/json')
        response['Content-Disposition'] = f'attachment; filename="{registro.nombre_archivo}"'
        return response
    else:
        messages.error(request, "El archivo de respaldo no se encuentra en el servidor.")
        return redirect('panel_respaldos')

@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
@require_POST
def eliminar_backup(request, pk):
    """Elimina el registro de la base de datos y el archivo físico del servidor"""
    registro = get_object_or_404(RegistroBackup, pk=pk)
    if registro.archivo:
        try:
            registro.archivo.delete(save=False)
        except Exception:
            pass
    nombre = registro.nombre_archivo
    registro.delete()
    messages.success(request, f"Copia de seguridad '{nombre}' eliminada con éxito.")
    return redirect('panel_respaldos')
