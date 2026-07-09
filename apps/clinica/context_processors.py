from .models import CentroMedico

def clinica_info(request):
    """
    Context processor global para proveer la información de la clínica principal
    o la primera activa a todas las plantillas del sistema.
    """
    try:
        clinica = CentroMedico.objects.filter(es_principal=True, activo=True).first()
        if not clinica:
            clinica = CentroMedico.objects.filter(activo=True).first()
    except Exception:
        clinica = None
    
    return {
        'clinica_actual': clinica
    }
