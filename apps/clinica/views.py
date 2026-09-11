from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone

from .models import CentroMedico, Consultorio, ReportHeaderConfig
from .forms import CentroMedicoForm, ReportHeaderConfigForm
from .helpers import obtener_sede_activa


# Función para la gestión de sedes del centro médico
@login_required
def clinica_sedes(request):
    """
    Gestiona la creación, edición y visualización del listado de sedes del Centro Médico.

    Flujo de ejecución:
    1. Si la petición incluye `?edit=<id>`, activa el modo edición para modificar la sede correspondiente.
    2. En peticiones POST:
       - Procesa el formulario `CentroMedicoForm` incluyendo el logo institucional y geolocalización.
       - Si la sede se marca como principal, desmarca automáticamente la sede principal anterior.
       - Muestra un mensaje de confirmación y redirige a la gestión de sedes.
    3. Separa la sede principal de las subsedes para su correcta jerarquización visual.

    Parámetros:
        request (HttpRequest): Petición HTTP con datos del formulario o parámetros GET.

    Retorna:
        HttpResponse: Render del template 'clinica/sedes.html'.
    """
    edit_mode = False
    instance = None
    
    edit_id = request.GET.get('edit')
    if edit_id:
        try:
            instance = CentroMedico.objects.get(pk=edit_id)
            edit_mode = True
        except CentroMedico.DoesNotExist:
            messages.error(request, "El Centro Médico que intenta editar no existe.")
            return redirect('clinica_sedes')
            
    if request.method == 'POST':
        form = CentroMedicoForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            centro = form.save(commit=False)
            if centro.es_principal:
                CentroMedico.objects.filter(es_principal=True).update(es_principal=False)
            centro.save()
            
            estado_txt = "modificado" if edit_mode else "registrado"
            messages.success(request, f"Centro Médico '{centro.nombre}' {estado_txt} con éxito.")
            return redirect('clinica_sedes')
        else:
            messages.error(request, "Por favor corrija los errores del formulario.")
    else:
        form = CentroMedicoForm(instance=instance)
        
    principal = CentroMedico.objects.filter(es_principal=True).first() or CentroMedico.objects.first()
    sub_sedes = CentroMedico.objects.filter(es_principal=False)
    if principal:
        sub_sedes = sub_sedes.exclude(pk=principal.pk)
            
    return render(request, 'clinica/sedes.html', {
        'form': form,
        'principal': principal,
        'sub_sedes': sub_sedes,
        'edit_mode': edit_mode,
    })


@login_required
def clinica_sede_toggle_activo(request, pk):
    """
    Alterna el estado operativo (Activo/Inactivo) de una sede del centro médico.

    Si la sede desactivada era la principal, la desmarca como principal para prevenir inconsistencias.

    Parámetros:
        request (HttpRequest): Petición POST.
        pk (int): Identificador primario de la sede a alternar.

    Retorna:
        HttpResponse: Redirección a la vista 'clinica_sedes'.
    """
    if request.method == 'POST':
        try:
            centro = CentroMedico.objects.get(pk=pk)
            centro.activo = not centro.activo
            if not centro.activo and centro.es_principal:
                centro.es_principal = False
            centro.save()
            estado_txt = "activado" if centro.activo else "desactivado"
            messages.success(request, f"El Centro Médico '{centro.nombre}' ha sido {estado_txt} con éxito.")
        except CentroMedico.DoesNotExist:
            messages.error(request, "El Centro Médico no existe.")
    return redirect('clinica_sedes')


@login_required
def clinica_sede_eliminar(request, pk):
    """
    Ejecuta el borrado lógico o permanente de una sede del centro médico.

    Regla de negocio:
    - Si la sede se encuentra activa, la desactiva primeramente (borrado suave / Soft Delete).
    - Si la sede ya estaba desactivada, la elimina físicamente de la base de datos.

    Parámetros:
        request (HttpRequest): Petición POST.
        pk (int): Identificador primario de la sede.

    Retorna:
        HttpResponse: Redirección a la vista 'clinica_sedes'.
    """
    if request.method == 'POST':
        try:
            centro = CentroMedico.objects.get(pk=pk)
            if centro.activo:
                centro.activo = False
                if centro.es_principal:
                    centro.es_principal = False
                centro.save()
                messages.success(request, f"El Centro Médico '{centro.nombre}' ha sido desactivado con éxito.")
            else:
                nombre = centro.nombre
                centro.delete()
                messages.success(request, f"El Centro Médico '{nombre}' ha sido eliminado con éxito.")
        except CentroMedico.DoesNotExist:
            messages.error(request, "El Centro Médico no existe.")
    return redirect('clinica_sedes')


@login_required
def clinica_agenda(request):
    """
    Muestra la interfaz del calendario y agenda médica para la programación de citas.

    Parámetros:
        request (HttpRequest): Petición HTTP autenticada.

    Retorna:
        HttpResponse: Render del template 'clinica/agenda.html'.
    """
    return render(request, 'clinica/agenda.html')


@login_required
def clinica_consultorios(request):
    """
    Lista los consultorios médicos asociados a la sede activa seleccionada en la sesión.

    Parámetros:
        request (HttpRequest): Petición HTTP autenticada.

    Retorna:
        HttpResponse: Render del template 'clinica/consultorios.html' con la lista filtrada de consultorios.
    """
    clinica_actual = obtener_sede_activa(request)
    consultorios = Consultorio.objects.filter(centro_medico=clinica_actual) if clinica_actual else Consultorio.objects.none()
    return render(request, 'clinica/consultorios.html', {
        'consultorios': consultorios,
        'clinica_actual': clinica_actual
    })


@login_required
def editar_reporte_config(request):
    """
    Configura el membrete institucional (encabezado) utilizado en todos los reportes impresos e informes PDF.

    Flujo de ejecución:
    1. Verifica que el usuario tenga privilegios de administrador ('ADMIN').
    2. Recupera la instancia única de `ReportHeaderConfig` (Patrón Singleton con `get_solo()`).
    3. Si la configuración está vacía, autocompleta los campos iniciales tomando los datos de la sede activa.
    4. Procesa y guarda los cambios de nit, teléfono, dirección, logo y frases institucionales.

    Parámetros:
        request (HttpRequest): Petición HTTP del formulario de configuración de reportes.

    Retorna:
        HttpResponse: Render del template 'clinica/reporte_config.html'.
    """
    if getattr(request.user, 'role', None) != 'ADMIN':
        messages.error(request, 'No tiene permisos para acceder a la configuración de reportes.')
        return redirect('dashboard')
        
    config = ReportHeaderConfig.get_solo()
    
    if not config.centro_medico:
        sede = obtener_sede_activa(request)
        if sede:
            config.centro_medico = sede
            config.save()
            
    if request.method == 'POST':
        form = ReportHeaderConfigForm(request.POST, request.FILES, instance=config)
        if form.is_valid():
            form.save()
            messages.success(request, 'El encabezado de los reportes se ha configurado correctamente.')
            return redirect('editar_reporte_config')
    else:
        form = ReportHeaderConfigForm(instance=config)
        
    today_str = timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')
        
    return render(request, 'clinica/reporte_config.html', {
        'form': form,
        'config': config,
        'today_str': today_str
    })

