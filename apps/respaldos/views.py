from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.http import FileResponse
from .models import RegistroBackup
from .services import generar_backup, restaurar_backup
import os

def es_administrador(user):
    """Verifica si el usuario actual tiene permisos de Administrador"""
    return user.is_authenticated and (user.is_superuser or getattr(user, 'role', '') == 'ADMIN')

@login_required
@user_passes_test(es_administrador)
def panel_respaldos(request):
    """
    Vista Principal: Gestión de Copias de Seguridad y Restauración de Datos.
    - Generar: Exporta datos en formato .JSON legible.
    - Restaurar: Importa datos desde un archivo .JSON con transacción segura.
    """
    if request.method == 'POST':
        accion = request.POST.get('accion_type')
        if accion == 'generar':
            alcance = request.POST.get('alcance', 'FULL')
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
            try:
                total = restaurar_backup(archivo, request=request, user=request.user)
                messages.success(request, f"Restauración completada con éxito. Se importaron {total} registros en el sistema.")
            except Exception as e:
                messages.error(request, f"Error al restaurar los datos: {e}")
            return redirect('panel_respaldos')

    backups = RegistroBackup.objects.select_related('usuario').all()[:50]
    return render(request, 'respaldos/panel.html', {'backups': backups})

@login_required
@user_passes_test(es_administrador)
def descargar_backup(request, pk):
    """Descarga el archivo físico .JSON del respaldo seleccionado"""
    registro = get_object_or_404(RegistroBackup, pk=pk)
    if registro.archivo and os.path.exists(registro.archivo.path):
        response = FileResponse(open(registro.archivo.path, 'rb'), content_type='application/json')
        response['Content-Disposition'] = f'attachment; filename="{registro.nombre_archivo}"'
        return response
    else:
        messages.error(request, "El archivo de respaldo no se encuentra en el servidor.")
        return redirect('panel_respaldos')

@login_required
@user_passes_test(es_administrador)
def eliminar_backup(request, pk):
    """Elimina el registro de la base de datos y el archivo físico del servidor"""
    if request.method == 'POST':
        registro = get_object_or_404(RegistroBackup, pk=pk)
        if registro.archivo and os.path.exists(registro.archivo.path):
            try:
                os.remove(registro.archivo.path)
            except Exception:
                pass
        nombre = registro.nombre_archivo
        registro.delete()
        messages.success(request, f"Copia de seguridad '{nombre}' eliminada con éxito.")
    return redirect('panel_respaldos')
